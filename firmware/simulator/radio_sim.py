"""Controller, dongle and PC together, without a cable: the real code of both devices (start, radio
state machines, USB code of the dongle). Only the air between the two antennas, the USB wires and
the PC are replaced.
"""

import sys
import pathlib
import random
import struct

import controller_sim
import usb_sim
from usb_sim import *
from fast import FastMain

# ---------------------------------------------------------------- the controller: its own
# radio code instead of the shortcuts of the other simulators
for a in (0xEEF8, 0x2BC, 0x1360, 0x1838):
    HOOKS.pop(a)


def _radio_off(a):
    return 0x801000 <= a < 0x802000 or 0x1000000 <= a < 0x1002000


class RadioMain(usb_sim.UsbMain):
    def ld(self, a, n):
        if _radio_off(a):
            return self.regs.get(a, 0)
        return super().ld(a, n)

    def st(self, a, v, n):
        if _radio_off(a):
            self.regs[a] = v
        elif a in (0x800648, 0x800F20):
            self.regs[a] = self.regs.get(a, 0) & ~v
        else:
            super().st(a, v, n)


controller_sim.SimMain = RadioMain


def _send(m, pc):  # the radio sends a packet and then listens
    a = m.r[0] & 0xFFFF
    m.pad.air.append(bytes(m.ram[a + 5:a + 5 + m.ram[a + 4]]))
    return _ret(m)


def _ret(m, v=0):
    m.r[0] = v
    return m.r[14] & ~1


HOOKS[0x4390] = _send
_div8 = HOOKS[0x15C]


# the original's count of lost packets divides by zero in a second without any packet
def _share(m, pc):
    if m.r[1] == 0 and m.r[14] & ~1 in (0x11C0, 0x11D6, 0x11E8):
        return _ret(m)
    return _div8(m, pc)


HOOKS[0x15C] = HOOKS[0x154] = _share


# ---------------------------------------------------------------- the dongle
def _sleep(d, pc):
    d.clk += d.r[0] * 16
    return _ret(d)


def _tx(d, pc):
    a = d.r[0] & 0xFFFF
    d.air.append(bytes(d.ram[a + 5:a + 5 + d.ram[a + 4]]))
    return _ret(d)


def _mode(d, pc):  # processor mode for the two stacks
    return pc + 2


def _div(d, pc):  # the dividing unit: 0x1B0 / 0x1B4 with sign, 0x1B8 / 0x1BC without
    a, b = d.r[0], d.r[1]
    if pc in (0x1B0, 0x1B4):
        a, b = sx(a, 32), sx(b, 32)
    if not b:  # (only for a debug line of the original)
        assert (d.r[14] & ~1) == 0x7D30, f"division by zero, called from {d.r[14]:#x}"
        return _ret(d)
    q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
    return _ret(d, (q if pc in (0x1B4, 0x1BC) else a - q * b) & M)


DHOOKS = {
    0x750: _sleep, 0xCAFC: _tx, 0x8F90: lambda d, pc: _ret(d), 0x54: _mode, 0x5C: _mode,
    0x1B0: _div, 0x1B4: _div, 0x1B8: _div, 0x1BC: _div
}
TOP, IRQ = 0x7CFE, 0x1340


class Dongle(FastMain):
    hooks, stops = DHOOKS, frozenset((TOP,))
    # (from, to): in this part of the code an interrupt may come between any two instructions
    fine = None

    def __init__(self, dump, image=None, seed=1):
        full = bytearray(open(dump, "rb").read())
        full += b"\xff" * (0x80000 - len(full))
        new = open(image, "rb").read() if image else b""
        full[0x5000:0x5000 + len(new)] = new
        super().__init__(full, lambda f: None)
        self.ram[:] = bytes(random.Random(seed).getrandbits(8) for _ in range(0x10000))
        self.rnd, self.ana, self.air, self.ep0, self.at0 = (
            random.Random(seed), {0x88: 0x80, 0xCF: 0xC0, 0x7F: 1}, [], bytearray(64), 0
        )
        self.fifo = {i: [] for i in range(2, 9)}
        self.out = {5: [], 6: []}
        self.outat = {5: 0, 6: 0}
        self.unplugs = self.edge = 0
        self.early, self.log, self.count, self.irqlow, self.fires, self.inside = (
            [], [], 60, 0x843220, 0, []
        )
        self.ram[:0x2700] = full[0x5000:0x7700]
        self.ramcode = bytes(self.ram[:0x2700])
        self.patches = []
        self.code = {}
        pc = 0
        k = 0
        while pc != TOP:
            pc = (self.code.get(pc) or self.block(pc))(self)
            k += 1
            assert k < 600_000, (hex(pc), hex(self.r[14]))
        self.start_blocks = k
        self.minsp = 1 << 32

    def ld(self, a, n):
        a &= M
        if a < 0x2700:  # this part of the program runs from the RAM
            return int.from_bytes(self.ram[a:a + n], "little")
        if a >> 16 == 0x84 or a < 0x80000:
            return super().ld(a, n)
        if a == 0x800740:
            self.clk += 16
            return self.clk & M
        if a == 0x80074B:  # the slow clock goes up and down
            self.edge ^= 0x20
            return self.edge
        if a == 0x8000B9:
            return self.ana.get(self.regs.get(0x8000B8, 0), 0)
        if a == 0x800101:
            v = self.ep0[self.at0 & 63]
            self.at0 += 1
            return v
        if a in (0x80011D, 0x80011E):
            e = a - 0x800118
            v = self.out[e][self.outat[e]] if self.outat[e] < len(self.out[e]) else 0
            self.outat[e] += 1
            return v
        if a in (0x80000C, 0x80000D):
            return super().ld(a, n)
        assert a != 0x8006FC, f"long multiplication at {self.pc:#x}"
        assert a >> 12 == 0x800 or _radio_off(a), f"dongle read {a:#x} at {self.pc:#x}"
        return self.regs.get(a, 0)

    def st(self, a, v, n):
        a &= M
        if a >> 16 == 0x84:
            o = a & 0xFFFF
            self.ram[o:o + n] = (v & (1 << 8 * n) - 1).to_bytes(n, "little")
            return
        if a in (0x80000C, 0x80000D):
            return super().st(a, v, n)
        assert a >> 12 == 0x800 or _radio_off(a), f"dongle write {a:#x} at {self.pc:#x}"
        if a in (0x800648, 0x800F20, 0x800103, 0x800139):
            self.regs[a] = self.regs.get(a, 0) & ~v
        elif a == 0x8000BA and v == 0x60:
            self.analog(self.regs.get(0x8000B8, 0), self.regs.get(0x8000B9, 0))
        elif a == 0x800100:
            self.at0 = v
        elif a == 0x800101:
            self.ep0[self.at0 & 63] = v & 255
            self.at0 += 1
        elif 0x800112 <= a <= 0x800114:
            self.fifo[a & 15] = []
        elif a in (0x800115, 0x800116):
            self.outat[a & 15] = 0
        elif 0x80011A <= a <= 0x80011C:
            if self.regs.get(a + 8, 0):
                self.early.append((a - 0x800118, hex(self.pc)))
            self.fifo[a - 0x800118].append(v & 255)
        else:
            self.regs[a] = v

    def analog(self, a, v):
        if a == 0x0B and self.ana.get(a, 0) & 0x80 and not v & 0x80:
            self.unplugs += 1
        self.ana[a] = v

    def irq(self, flags):
        """The radio's interrupt, on its own stack, at any moment of the main program."""
        r, keep = self.r, (list(self.r), self.N, self.Z, self.C, self.V, self.minsp)
        r[13], r[14], self.minsp = 0x843220, self.RET, 1 << 32
        self.regs[0x800648] = self.regs.get(0x800648, 0) | 0x2000
        self.regs[0x800F20] = flags
        pc = IRQ
        code = self.code
        while pc != self.RET:
            pc = (code.get(pc) or self.block(pc))(self)
        assert r[13] == 0x843220 and r[4:12] == keep[0][4:12], (
            "interrupt damaged the stack or registers"
        )
        self.regs[0x800648] &= ~0x2000
        assert not self.regs[0x800F20]
        self.irqlow = min(self.irqlow, self.minsp)
        r[:], self.N, self.Z, self.C, self.V, self.minsp = keep

    def receive(self, data, good=True):
        i = self.ram[0x32C8]
        a = 0x32D0 + 64 * i
        L = len(data)
        self.ram[a:a + 64] = (
            struct.pack("<IB", L + 11, L) + data + bytes(8) + b"\x9c" + bytes([0 if good else 1])
        ).ljust(64, b"\0")
        self.irq(1)

    def turn(self, events=()):
        """One pass of the real main loop; each event (a function) comes at some moment of it."""
        ev = list(events)
        r = self.r
        top = r[13]
        at = sorted(self.rnd.randrange(self.count + 4) for _ in ev)
        n = 0
        pc = TOP
        code = self.code
        F = self.fine
        while True:
            if ev and n >= at[0] and self.regs.get(0x800643, 1) & 1:
                self.inside.append(pc)
                at.pop(0)
                ev.pop(0)()
                self.fires += 1
            if F and F[0] <= pc < F[1]:
                h = self.hooks.get(pc)
                self.pc = pc
                pc = self.one(pc)
            else:
                pc = (code.get(pc) or self.block(pc))(self)
            n += 1
            if pc == TOP:
                break
        assert r[13] == top, "main stack"
        self.count = n
        for e in ev:
            e()
        if self.ram[:0x2700] != self.ramcode:
            new = bytes(self.ram[:0x2700])
            self.patches += [
                (hex(i), self.ramcode[i], new[i])
                for i in range(0x2700)
                if new[i] != self.ramcode[i]
            ]
            self.ramcode = new
            self.code = {}

    @property
    def mode(self):
        return self.ram[0x307C]


class Host:
    """The PC at the dongle's USB plug: finds the device, reads its descriptions, asks for reports,
    sends questions."""
    keyboard = 8  # how often it asks for keyboard / mouse, ms (0 = never)
    take, what, held = UsbPad.take, UsbPad.what, UsbPad.held

    def __init__(self, d):
        self.d, self.ms, self.t, self.at, self.script, self.ready, self.asleep = (
            d, 0, 0, 40, None, False, 0
        )
        self.seen, self.bad, self.answers, self.pads, self.descr = [], [], [], [], []
        self.x, self.y, self.finds, self.next2 = 0, 0, 0, 0
        self.last, self.known = None, d.unplugs

    def control(self, kind, req, val, idx, length):
        d, g, out = self.d, self.d.regs, b""
        d.ep0[:8] = struct.pack("<BBHHH", kind, req, val, idx, length)
        d.at0 = 0
        g[0x800102] = 0
        g[0x800103] = g.get(0x800103, 0) | 0x10
        yield
        if g[0x800102] == 2:
            return None
        if kind & 0x80:
            while True:
                n = d.at0 & 63
                out += bytes(d.ep0[:n])
                if n < 8 or len(out) >= length:
                    break
                d.at0 = 0
                g[0x800103] |= 0x20
                yield
        g[0x800103] |= 0x40
        yield
        return out[:length]

    def find(self):
        """What Windows does with a new device."""
        g = self.d.regs
        g[0x800648] = g.get(0x800648, 0) | 0x20000
        yield
        g[0x800648] &= ~0x20000
        yield
        got = []
        c = lambda *a: self.control(*a)
        v = yield from c(0x80, 6, 0x100, 0, 18)
        got.append(v)
        v = yield from c(0x80, 6, 0x200, 0, 9)
        total = v[2] | v[3] << 8
        conf = yield from c(0x80, 6, 0x200, 0, total)
        got.append(conf)
        for s in (0x300, 0x301, 0x302, 0x303):
            v = yield from c(0x80, 6, s, 0x409, 255)
            got.append(v)
        yield from c(0, 9, 1, 0, 0)
        i = 0
        cls = None
        while i < len(conf):
            if conf[i + 1] == 4:
                num, cls = conf[i + 2], conf[i + 5]
            if conf[i + 1] == 0x21 and cls == 3:
                yield from c(0x21, 10, 0, num, 0)
                v = yield from c(0x81, 6, 0x2200, num, conf[i + 7] | conf[i + 8] << 8)
                got.append(v)
            i += conf[i]
        self.descr.append(got)
        self.game = conf[8 + 1 + 6] == 0xFF if len(conf) > 16 else False
        self.game = 0xFF in (conf[14],)
        for _ in range(3):
            yield
        if self.game:
            for b in (b"\x01\x03\x02", b"\x02\x08\x03"):
                self.send(5, b)
                yield
        self.ready = True
        self.finds += 1

    def send(self, e, b):
        d = self.d
        d.out[e] = list(b)
        d.outat[e] = 0
        d.regs[0x800110 + e] = len(b)
        d.regs[0x800139] = d.regs.get(0x800139, 0) | (0x20 if e == 5 else 0x40)

    def before(self):
        d, g = self.d, self.d.regs
        if d.unplugs != self.known:
            self.known = d.unplugs
            self.ready = False
            self.script = None
            self.at = self.ms + 60
            self.now = {1: bytes(8), 2: bytes(2), 3: 0}
            self.last = None
            [g.pop(0x800120 + e, None) for e in (2, 3, 4)]
        if self.at is not None and self.ms >= self.at:
            self.at = None
            self.script = self.find()
        if self.script:
            try:
                next(self.script)
            except StopIteration:
                self.script = None

    def after(self):
        d, g = self.d, self.d.regs
        if not self.ready or self.asleep:
            return
        for e in (3, 4):
            if g.get(0x800120 + e, 0):
                g[0x800120 + e] = 0
                b = bytes(d.fifo[e])
                (self.answers.append(b) if e == 3 else self.pad(b))
        if self.keyboard and self.ms >= self.next2:
            self.next2 = self.ms + self.keyboard
            if g.get(0x800122, 0) & 1:
                g[0x800122] = 0
                self.take(bytes(d.fifo[2]))

    def pad(self, b):
        if b != self.last:
            self.last = b
            self.pads.append((self.ms, b))


class Pair:
    """loss: chance that a packet is lost on its way (each direction). Time goes on by whole
    milliseconds."""

    def __init__(
        self, pad_dump, pad_image, dongle_dump, dongle_image, body=None, loss=0.0, seed=1,
        settle=700, keyboard=8, **kw
    ):
        self.rnd = random.Random(seed)
        self.loss, self.block, self.sent, self.lost, self.heard = loss, None, 0, 0, []
        self.d = Dongle(dongle_dump, dongle_image, seed)
        self.h = Host(self.d)
        self.h.keyboard = keyboard
        self.make = lambda **k: UsbPad(
            pad_dump, pad_image, **{**dict(cable_pc=0, settle=0), **kw, **k}
        )
        self.p = self.radio(self.make(body=body))
        self.base = self.d.clk
        self.ms = 0
        self.off = False
        for _ in range(12):  # let the PC find the empty dongle first
            self.step(20, pad=False)
        self.run(settle)

    def radio(self, p):
        p.usb = 8
        p.air = []
        p.poke()
        m = p.m
        m.ram[0x615F] = 0
        m.ram[0x5FA0] = 0
        m.call(0xFF94)
        struct.pack_into("<I", m.ram, 0x616C, 0x840000 + 0x3F00)
        m.ram[0x6D54:0x6D59] = bytes(5)
        return p

    def gone(self, way):
        self.sent += 1
        if self.block and self.block(way):
            return True
        if self.rnd.random() < self.loss:
            self.lost += 1
            return True
        return False

    def step(self, ms, pad=True):
        d, h, p = self.d, self.h, self.p
        for _ in range(ms):
            self.ms += 1
            h.ms = self.ms
            now = self.base + self.ms * MS
            h.t = p.t if pad else 0
            ev = []
            if pad:
                p.run(1)
            if pad and p.air:
                q = p.air.pop()
                assert not p.air, "two packets at the same time"
                d.air.clear()

                def arrive(q=q):
                    if not self.gone(0):
                        d.receive(q)
                    if d.air:  # "sent"
                        d.irq(2)
                    a = d.air.pop() if d.air else None
                    d.air.clear()
                    m = p.m
                    if a is not None and not self.gone(1):
                        L = len(a)
                        m.ram[0x3F00:0x3F40] = (
                            struct.pack("<IB", L + 11, L) + a + bytes(8) + b"\x9c\0"
                        ).ljust(64, b"\0")
                        f = 1
                        self.heard.append(a) if len(self.heard) < 200000 else None
                    else:
                        f = 4
                    self.answer = f

                ev = [arrive]
            self.answer = None
            if d.clk < now:
                d.clk = now
                h.before()
                d.turn(ev)
                h.after()
            else:
                # the dongle waits in one place (100 ms while it changes what it is
                # for the PC): only its radio goes on
                [e() for e in ev]
            if self.answer is not None:
                g = p.m.regs
                g[0x800648] = g.get(0x800648, 0) | 0x2000
                g[0x800F20] = self.answer
                p.m.call(0x9E8)

    def run(self, ms):
        self.step(ms, not self.off)

    def linked(self):
        return self.p.m.ram[0x615F] == 1 and self.h.ready and self.d.mode == 0

    def press(self, *names, ms=60, after=80):
        for n in names:
            self.p.hold(n)
        self.run(ms)
        for n in names:
            self.p.free(n)
        self.run(after)

    def ask(self, op, where=0, data=b"", choice=0, count=None, word=b"KEY9", wait=600):
        """One message of the PC through the dongle to the controller and back."""
        n = len(data) if count is None else count
        self.h.answers.clear()
        self.h.send(
            6,
            (
                bytes([0x81, 4])
                + struct.pack("<HHHB4sBI", 0x121, 0, n, op, word, choice, where)
                + data
            ).ljust(64, b"\0"),
        )
        for _ in range(wait):
            self.run(1)
            if self.h.answers:
                b = self.h.answers[-1]
                return (
                    b[1 + 1 + 0x0B],
                    b[1 + 0x11:1 + 0x11 + struct.unpack_from("<H", b, 1 + 1 + 4)[0]],
                    b,
                )
        return None

    def check(self):
        assert not self.h.bad and not [e for e in self.d.early if e[0] == 2], (
            (self.h.bad[:3], self.d.early[:3])
        )
