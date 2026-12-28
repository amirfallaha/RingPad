"""Puts RingPad into the dongle of the 8BitDo Ultimate 2 Wireless (2dc8:6013), or the original back.

    flash_dongle.py --save-stock backups/dongle-stock.bin
        saves the original program of the dongle in a file (only reads)
    flash_dongle.py --save-full backups/dongle-full.bin
        saves everything, also the pairing data: keep this file private (only reads)
    flash_dongle.py --new build/ringpad-dongle.bin --stock backups/dongle-stock.bin
        says what it would do (only reads); with --execute it installs
    flash_dongle.py --back --stock backups/dongle-stock.bin --execute
        puts the original back

The controller must be off, so that the dongle is there as 2dc8:6013. No button is needed: the
dongle's own program has a command for its rescue mode.

A pulled plug does no harm at any moment. The dongle keeps the original in a second place (0x13000).
Before anything of the running program is touched, its own note "update not finished" (0x12000) is
set. With it the dongle's boot program puts the original back by itself at the next start, again and
again until it is complete.

Never written: the boot program (0x0-0x4FFF), the first sector of the program (0x5000), the spare
original (0x13000) and the pairing data (0x1E000, 0x1F000).
"""

import argparse
import hashlib
import pathlib
import struct
import sys
import time

import hid
import u2w_boot
import u2w_read_flash
from u2w_boot import BootPad, crc16_modbus

VID, IDLE, RESCUE, WHO, S = 0x2DC8, 0x6013, 0x3208, 0x6013, 0x1000
APP, CODE, NOTE, SPARE, SIZE = 0x5000, 0xF000, 0x12000, 0x13000, 0x9E00
BOOT_SHA = "20b9904986708ffae77491630faa24a5fb98ef073cdb557488a82be05e9ce5e7"
STOCK_SHA = "e5bc101ea9b9f1c970a7fbffe4a92261400ad49cbdb58d4190d08a6fd404b3fe"
MAGIC = 0xAEB14D6C
sha = lambda b: hashlib.sha256(b).hexdigest()


class Stop(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Stop(text)


def full(image):
    need(APP + len(image) <= CODE + S, "program too long")
    return image + b"\xff" * (CODE + S - APP - len(image))


def check_new(new, stock):
    n = struct.unpack_from("<I", stock, 0x18)[0]
    import zlib
    need(
        new[:S] == stock[:S],
        "the first sector differs from the original: this tool never writes it",
    )
    need(
        struct.unpack_from("<I", new, n)[0] == sum(new[:n - 4]) & 0xFFFFFFFF
        and struct.unpack_from("<I", new, n - 4)[0] == zlib.crc32(new[:n - 4]) ^ 0xFFFFFFFF,
        "sums of the new program are wrong",
    )
    need(
        all(b == 0xFF for b in new[SIZE:CODE - APP]),
        "unexpected bytes between the program and our part",
    )


def note(magic):
    b = struct.pack("<12I", 0, 0, 0, 0x6A, 0, 0, magic, SPARE, SIZE, 0, 0, 0)
    return b + struct.pack("<I", crc16_modbus(b))


def devices(pid):
    return [d for d in hid.enumerate(VID) if d["product_id"] == pid]


def wait_for(pid, seconds, why):
    t = time.monotonic()
    while time.monotonic() - t < seconds:
        d = devices(pid)
        if d:
            time.sleep(0.4)
            return (devices(pid) or d)[0]
        time.sleep(0.2)
    raise Stop(why)


class Normal:
    """The dongle's normal program: only its two reading commands and the change to rescue mode."""

    def __init__(self, d):
        self.pad = u2w_read_flash.Pad(d, boot=False, timeout_ms=800, retries=4)

    def who(self):
        return self.pad.identify()

    def read(self, a, n):
        return b"".join(self.pad.read(a + i, min(46, n - i)) for i in range(0, n, 46))

    def rescue(self):
        self.pad.dev.write(bytes([0x81, 5, 0, 0x51, 0]).ljust(64, b"\0"))

    def close(self):
        self.pad.close()


class Rescue:
    def __init__(self, d):
        self.pad = BootPad(d, timeout_ms=1500, retries=4)

    def who(self):
        return self.pad.identify()

    def read(self, a, n):
        return self.pad.read_range(a, n)

    def close(self):
        self.pad.close()

    def sector(self, a, data):
        """Erase, write and read back one sector."""
        need(
            a
            in (0x6000, 0x7000, 0x8000, 0x9000, 0xA000, 0xB000, 0xC000, 0xD000, 0xE000, CODE, NOTE)
            and len(data) == S,
            f"this sector is never written: {a:#x}",
        )
        for _ in range(3):
            self.pad.erase_sector(a)
            for i in range(0, S, 32):
                if data[i:i + 32] != b"\xff" * 32:
                    self.pad.write_chunk(a + i, data[i:i + 32])
            if self.read(a, S) == data:
                return
        raise Stop(f"sector {a:#x} does not read back as written")

    def restart(self):
        p = bytearray(65)
        p[1], p[2] = 5, 7
        self.pad.dev.write(bytes(p))


def look(dev, stock, new, strict):
    """Reads what matters and says what is on the dongle. Only a dongle that is known in every part
    goes on."""
    who = dev.who()
    need(who == WHO, f"this is not the dongle of the Ultimate 2 Wireless (it says {who:#x})")
    need(sha(dev.read(0, 0x5000)) == BOOT_SHA, "unknown boot program")
    need(
        dev.read(SPARE, SIZE) == stock,
        "the original in the second place is not whole: nothing will be written",
    )
    n = dev.read(NOTE, 0x34)
    need(n in (note(0), note(MAGIC)) or not strict, "the update note is unknown")
    prog = dev.read(APP, CODE + S - APP)
    need(prog[:S] == stock[:S], "the first sector is not the original's: another version?")
    st = full(stock)
    state = "original" if prog[:SIZE] == stock else "new" if new and prog == full(new) else "other"
    if strict:
        need(state != "other" or prog[SIZE:] != st[SIZE:], "an unknown program is on the dongle")
        need(prog[S:SIZE] != b"\xff" * (SIZE - S), "empty program")
    return prog, n, state


def save(path, spare_only=True, say=print):
    """Reads the original out of this dongle (its second place, only reading) or the whole 128 KB,
    and keeps it as a file."""
    a = devices(IDLE)
    need(a, "no dongle found: plug it in and turn the controller off")
    need(not path.exists(), f"{path} exists already: nothing was read")
    dev = Normal(a[0])
    try:
        need(dev.who() == WHO, "this is not the dongle of the Ultimate 2 Wireless")
        d = dev.read(SPARE, SIZE)
        need(
            sha(d) == STOCK_SHA,
            "the original in the dongle is not version 1.06: this project does not fit",
        )
        if not spare_only:
            d = dev.read(0, 0x20000)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(d)
        say(f"saved {len(d)} bytes in {path}")
        return d
    finally:
        dev.close()


def run(new, stock, back=False, execute=False, say=print):
    need(sha(stock) == STOCK_SHA, "the file with the original is not the known one")
    need(back or new, "no new program given")
    if new:
        check_new(new, stock)
    target = full(stock if back else new)
    name = "the original" if back else "the new program"
    a, b = devices(IDLE), devices(RESCUE)
    need(
        len(b) <= 1 and not (a and b),
        "more than one 8BitDo device in rescue mode or a controller in rescue mode: plug it out",
    )
    if b:
        dev = Rescue(b[0])
        say("the dongle is in rescue mode already")
    else:
        need(a, "no dongle found: plug it in and turn the controller off")
        dev = Normal(a[0])
    try:
        prog, n, state = look(dev, stock, new, strict=not b)
        todo = [
            x
            for x in range(APP + S, CODE + S, S)
            if prog[x - APP:x - APP + S] != target[x - APP:x - APP + S]
        ]
        say(
            f"on the dongle now: {state}. Sectors to write for {name}: "
            f"{[hex(x) for x in todo] or 'none'}"
        )
        if not todo and n == note(0) and not b:
            say("nothing to do")
            return "nothing"
        if not execute:
            say("only read, nothing was written (--execute does it)")
            return "dry"
        if not b:
            dev.rescue()
            dev.close()
            dev = Rescue(
                wait_for(
                    RESCUE,
                    15,
                    "the dongle did not come back in rescue mode: unplug it and plug it in again, "
                    "nothing was changed",
                )
            )
            prog2, n, state = look(dev, stock, new, strict=False)
            need(prog2 == prog, "the two ways of reading differ: nothing was written")
        if todo:
            say("note: update not finished")
            dev.sector(NOTE, note(MAGIC).ljust(S, b"\xff"))
            for x in todo:
                say(f"writing {x:#x}")
                dev.sector(x, target[x - APP:x - APP + S])
        need(dev.read(APP, len(target)) == target, "the program does not read back as written")
        need(
            sha(dev.read(0, 0x5000)) == BOOT_SHA and dev.read(SPARE, SIZE) == stock,
            "something else has changed",
        )
        say("note: finished")
        dev.sector(NOTE, note(0).ljust(S, b"\xff"))
        dev.restart()
        dev.close()
        dev = Normal(
            wait_for(
                IDLE,
                15,
                "written and checked, but the dongle did not start by itself: unplug it and plug "
                "it in again",
            )
        )
        prog, n, state = look(dev, stock, new, strict=True)
        need(prog == target and n == note(0), "after the start the program is a different one")
        say(f"done: {name} is on the dongle and runs")
        return "done"
    finally:
        dev.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--new")
    ap.add_argument("--stock")
    ap.add_argument("--save-stock")
    ap.add_argument("--save-full")
    ap.add_argument("--back", action="store_true")
    ap.add_argument("--execute", action="store_true")
    o = ap.parse_args()
    if not (o.stock or o.save_stock or o.save_full):
        ap.error("--stock, --save-stock or --save-full is needed")
    try:
        if o.save_stock:
            save(pathlib.Path(o.save_stock))
        if o.save_full:
            save(pathlib.Path(o.save_full), spare_only=False)
        if o.stock:
            run(
                pathlib.Path(o.new).read_bytes() if o.new else None,
                pathlib.Path(o.stock).read_bytes(),
                o.back,
                o.execute,
            )
    except (Stop, RuntimeError, OSError) as e:
        sys.exit(f"STOPPED: {e}")
