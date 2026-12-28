"""tools/flash_dongle.py against a simulated dongle: the real code of its normal program and of its
boot program answer the tool.

usage: test_dongle_install.py <dongle backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import pathlib
import random
import time
import struct

import locations
import u2w_boot
import u2w_read_flash
from dongle_boot_sim import *

RESTART = 0x1EE8


class Restart(Exception):
    pass


def _restart(d, pc):
    raise Restart


class World:
    """One simulated dongle in a simulated USB port; stands in for the module 'hid'."""

    def __init__(self, flash, lose=0.0, seed=1):
        self.flash, self.rnd, self.lose, self.ops, self.inbox, self.states = (
            flash, random.Random(seed), lose, [], [], []
        )
        self.t = 0.0
        self.b = None
        self.start(0)

    def start(self, hold):
        self.b = Boot(self.flash, hold=hold)
        self.watch(self.b.spi)
        self.states.append(self.b.state)
        if self.b.state == "start":
            self.app()
        else:
            self.d = None

    def app(self):
        n = struct.unpack_from("<I", self.flash, 0x5018)[0]
        d = Dongle.__new__(Dongle)
        keep = DHOOKS.copy()
        DHOOKS[RESTART] = _restart
        tmp = HERE_TMP / f"w{id(self)}.bin"
        tmp.write_bytes(self.flash)
        d.__init__(str(tmp))
        tmp.unlink()
        d.flash[:] = self.flash
        d.flash = self.flash
        d.spi.mem = self.flash
        self.watch(d.spi)
        self.d, self.h = d, Host(d)
        self.ms = 0
        self.h.pad = lambda b: self.inbox.append(b) if self.h.ready else None
        for _ in range(400):
            self.tick()
        assert self.h.ready

    def watch(self, spi):
        end = spi.end

        def f():
            t = list(spi.tx)
            if t and t[0] in (2, 0x20):
                self.ops.append((t[0], t[1] << 16 | t[2] << 8 | t[3], bytes(t[4:])))
            end()

        spi.end = f

    def tick(self):
        self.ms += 1
        h, d = self.h, self.d
        h.ms = self.ms
        h.before()
        d.clk += MS
        d.turn()
        h.after()

    # ---- what the tools use of "hid"
    def enumerate(self, vid=0):
        return [
            dict(
                product_id=0x6013 if self.d else 0x3208, path=b"simulated", interface_number=0,
                usage_page=0, usage=0
            )
        ]

    def device(self):
        return self

    def open_path(self, p):
        assert p == b"simulated"

    def close(self):
        pass

    def set_nonblocking(self, v):
        pass

    def write(self, b):
        b = bytes(b)
        lost = self.rnd.random() < self.lose
        if self.d:
            assert len(b) == 64 and b[0] == 0x81
            if lost:
                return 64
            self.h.send(5, b)
            try:
                for _ in range(4):
                    self.tick()
            except Restart:
                self.start(self.d.ana.get(0x3C, 0))
        else:
            assert len(b) == 65 and b[0] == 0
            if lost:
                return 65
            a = self.b.message(b[1:])
            if self.b.state == "reset":
                self.start(self.b.ana[0x3C])
            elif a and self.rnd.random() >= self.lose:
                self.inbox.append(a)
        return len(b)

    def read(self, n, timeout=0):
        if self.d and not self.inbox:
            self.tick()
        if self.inbox:
            return list(self.inbox.pop(0))[:n]
        CLOCK[0] += (timeout or 1) / 1000
        return []


CLOCK = [0.0]


class Clock:  # the tools wait in simulated time
    monotonic = staticmethod(lambda: CLOCK[0])
    time = monotonic

    @staticmethod
    def sleep(s):
        CLOCK[0] += s


def plug(world):
    import flash_dongle as f
    for m in (f, u2w_boot, u2w_read_flash):
        m.hid = world
        m.time = Clock
    f.wait_for.__globals__["time"] = Clock
    return f


def fresh(dump, prog=None):
    f = bytearray(open(dump, "rb").read())
    f += b"\xff" * (0x80000 - len(f))
    if prog:
        f[0x5000:0x5000 + len(prog)] = prog
    return f


if __name__ == "__main__":
    dump, new, what, stock = sys.argv[1:5]
    N, O = open(new, "rb").read(), open(stock, "rb").read()
    import tempfile
    HERE_TMP = pathlib.Path(tempfile.mkdtemp())
    quiet = lambda *a: None
    t0 = time.time()
    bad = checks = 0

    def ok(c, text):
        global bad, checks
        checks += 1
        bad += not c
        print(("  ok    " if c else "  WRONG ") + text)

    base = fresh(dump)
    done = fresh(dump, N)
    if what == "way":
        w = World(fresh(dump))
        f = plug(w)
        say = lambda s: print("     >", s)
        ok(
            f.run(N, O, say=say) == "dry" and w.flash == base and not w.ops,
            "dry run: nothing written",
        )
        ok(f.run(N, O, execute=True, say=say) == "done", "installed")
        ok(w.flash == done, "the dongle holds exactly the new program, everything else unchanged")
        ok(
            {a & ~0xFFF for _, a, _ in w.ops} == {0x6000, 0xE000, 0xF000, 0x12000},
            "sectors touched: " + str(sorted({hex(a & ~0xFFF) for _, a, _ in w.ops})),
        )
        ok(w.states == ["start", "rescue", "start"], str(w.states))
        ok(f.run(N, O, execute=True, say=say) == "nothing", "a second time: nothing to do")
        ok(
            f.run(None, O, back=True, execute=True, say=say) == "done" and w.flash == base,
            "back: bit for bit the dongle of before",
        )
    if what == "save":
        w = World(fresh(dump))
        f = plug(w)
        q = HERE_TMP / "a" / "stock.bin"
        f.save(q, say=quiet)
        ok(
            q.read_bytes() == O and w.flash == base and not w.ops,
            "--save-stock: exactly the original, nothing written to the dongle",
        )
        w = World(fresh(dump, N))
        f = plug(w)
        q = HERE_TMP / "full.bin"
        f.save(q, spare_only=False, say=quiet)
        ok(
            q.read_bytes() == bytes(done[:0x20000]) and not w.ops,
            "--save-full: the whole memory, nothing written to the dongle",
        )
        try:
            f.save(q, say=quiet)
            r = "overwritten"
        except f.Stop as e:
            r = f"stopped: {e}"
        ok(r.startswith("stopped"), "an existing file is never overwritten")
        x = fresh(dump)
        x[0x13800] ^= 4
        w = World(x)
        f = plug(w)
        try:
            f.save(HERE_TMP / "b.bin", say=quiet)
            r = "saved"
        except f.Stop as e:
            r = f"stopped: {e}"
        ok(
            r.startswith("stopped") and not (HERE_TMP / "b.bin").exists(),
            "a damaged original is not saved",
        )
    if what == "lost":
        for seed in range(3):
            w = World(fresh(dump), lose=0.04, seed=seed)
            f = plug(w)
            r = None
            for k in range(6):  # started again after a stop
                try:
                    r = f.run(N, O, execute=True, say=quiet)
                    break
                except (f.Stop, RuntimeError) as e:
                    print("     stopped:", e)
            ok(
                r in ("done", "nothing") and w.flash == done,
                f"4 % of all messages lost, {seed}: {r} after {k + 1} runs",
            )
    if what == "refuse":
        import flash_dongle as F

        def no(name, flash, n=N, back=False):
            keep = bytes(flash)
            w = World(flash)
            f = plug(w)
            try:
                r = f.run(n, O, back=back, execute=True, say=quiet)
            except (f.Stop, RuntimeError) as e:
                r = f"stopped: {e}"
            ok(str(r).startswith("stopped") and flash == keep and not w.ops, f"{name}: {r}")

        x = fresh(dump)
        x[0x13800] ^= 4
        no("spare original damaged", x)
        x = fresh(dump)
        x[0x2F90] ^= 4
        no("other boot program", x)
        y = bytearray(N)
        y[0x200] ^= 1
        no("wrong sums", fresh(dump), bytes(y))
        y = bytearray(N)
        y[0x1900] ^= 1
        no("wrong sums 2", fresh(dump), bytes(y))
        w = World(fresh(dump))
        f = plug(w)
        w.enumerate = lambda v=0: [
            dict(product_id=0x6013, path=b"simulated"), dict(product_id=0x3208, path=b"simulated")
        ]
        try:
            r = f.run(N, O, execute=True, say=quiet)
        except f.Stop as e:
            r = f"stopped: {e}"
        ok(
            str(r).startswith("stopped") and not w.ops,
            f"a controller in rescue mode is there too: {r}",
        )
    if what.startswith("cut"):  # cut0 ... cut7: each looks at every eighth step
        part, of = int(what[3:]), 8
        w = World(fresh(dump))
        f = plug(w)
        f.run(N, O, execute=True, say=quiet)
        inst = w.ops[:]
        w.ops.clear()
        f.run(None, O, back=True, execute=True, say=quiet)
        back = w.ops[:]
        rnd = random.Random(part)
        count = dict(states=0, new=0, original=0, restored=0, twice=0)

        def apply(fl, op, share=None):
            c, a, data = op
            if c == 0x20:
                if share is None:
                    fl[a:a + 0x1000] = b"\xff" * 0x1000
                else:
                    for i in range(a, a + 0x1000):
                        if rnd.random() < share:
                            fl[i] |= rnd.getrandbits(8)
            else:
                for i, v in enumerate(data):
                    if share is None or rnd.random() < share:
                        fl[a + i] &= v | (rnd.getrandbits(8) if share is not None else 0)

        def judge(fl, name):
            count["states"] += 1
            g = bytearray(fl)
            b = Boot(g)
            app = lambda x: bytes(x[0x5000:0xEE00])
            who = "new" if app(g) == app(done) else "original" if app(g) == app(base) else "MIXED"
            rest = g[:0x5000] == base[:0x5000] and g[0x13000:0x20000] == base[0x13000:0x20000]
            good = (
                b.state == "start"
                and who != "MIXED"
                and rest
                and (who == "original" or g[0xF000:0x10000] == done[0xF000:0x10000])
                and not b.spi.bad
            )
            count[who] = count.get(who, 0) + 1
            count["restored"] += bool(b.spi.erases)
            if not good:
                ok(False, f"{name}: {b.state}, {who}, rest unchanged {rest}")
            # the plug is pulled again while the boot program puts the original back
            if b.spi.erases and rnd.random() < 0.25:
                k = len(b.spi.erases) + len(b.spi.writes)
                h = bytearray(fl)
                try:
                    Boot(h, cut=rnd.randrange(k))
                except PowerOff:
                    pass
                b2 = Boot(h)
                count["twice"] += 1
                if not (
                    b2.state == "start"
                    and app(h) in (app(base), app(done))
                    and h[0x13000:0x20000] == base[0x13000:0x20000]
                ):
                    ok(False, f"{name}, pulled a second time: {b2.state}")

        for label, start, ops in (("installing", base, inst), ("going back", done, back)):
            fl = bytearray(start)
            n = 0
            for i, op in enumerate(ops):
                if n % of == part:
                    judge(fl, f"{label}, before step {i}")
                    for share in (0.3, 0.9):
                        g = bytearray(fl)
                        apply(g, op, share)
                        judge(g, f"{label}, in the middle of step {i} ({share})")
                n += 1
                apply(fl, op)
            ok(
                fl == (done if start is base else base),
                f"{label}: {len(ops)} steps of writing, the end state is right",
            )
        print("    ", count)
        checks += count["states"]
    print(f"{what} : {checks} checks, {bad} failed | s {time.time() - t0:.0f}")
    sys.exit(bad > 0)
