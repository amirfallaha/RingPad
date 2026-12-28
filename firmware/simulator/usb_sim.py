"""The controller on its cable: controller_sim plus the PC's side of the keyboard and mouse end
point
(2) and of the answers (3).
"""

import sys
import pathlib
import struct
import random

import controller_sim
from controller_sim import *

K = 0x7E00
NAMES = 0x66E0
BIT = dict(
    A=13, B=12, X=4, Y=5, LB=10, RB=11, LT=14, RT=15, L3=1, R3=2, VIEW=3, MENU=0, HOME=17, UP=9,
    DOWN=8, LEFT=7, RIGHT=6, PR=25, PL=26, L4=21, R4=30
)
KEY, MEDIA, MOUSE, WHEEL, MACRO = 1, 2, 3, 4, 5
END, KDOWN, KUP, MED, MDOWN, MUP, WH, PDOWN, PUP, WAIT, MOVE, FAR = range(12)


class UsbMain(controller_sim.SimMain):
    def __init__(self, *a):
        super().__init__(*a)
        self.fifo = {2: [], 3: []}
        self.ready = {2: None, 3: None}
        self.early = []

    def st(self, a, v, n):
        if a in (0x800112, 0x800113):
            self.fifo[a & 15] = []
        elif a in (0x80011A, 0x80011B):
            e = a - 0x800118
            if self.ready[e] is not None:  # the PC had not taken the last one
                self.early.append((e, hex(self.pc)))
            self.fifo[e].append(v & 255)
        elif a in (0x800122, 0x800123):
            self.ready[a & 15] = bytes(self.fifo[a & 15]) if v & 1 else None
        super().st(a, v, n)


controller_sim.SimMain = UsbMain


def _word(b):
    return list(struct.unpack(f"<{len(b) // 4}I", b))


def sum9(seq, body):
    s = seq * 33 + len(body) & 0xFFFFFFFF
    for w in _word(body):
        s = s * 33 + w & 0xFFFFFFFF
    return s


def name9(n):
    return n.encode("utf-16-be")[:32].ljust(32, b"\0")


def body9(profiles, macros=()):
    """profiles: {name: {button: (kind, mods, code)}}, macros: [(play, steps)] with steps = [(op,
    values...)] -> bytes after the front."""
    out = bytearray()
    at = 20 + 160 * len(profiles)
    steps, lst = bytearray(), bytearray()
    p0 = at + 4 * len(macros)
    for play, st in macros:
        lst += struct.pack("<HBB", p0 + len(steps), play, 0)
        for s in st:
            op, v = s[0], s[1:]
            steps += (
                bytes([op])
                + (
                    b""
                    if op == END
                    else struct.pack("<BB", *v)
                    if op in (KDOWN, KUP)
                    else struct.pack("<H", *v)
                    if op in (MED, WAIT)
                    else struct.pack("<bb", *v)
                    if op == MOVE
                    else struct.pack("<hh", *v)
                    if op == FAR
                    else bytes(v)
                )
            )
        steps += b"\0"
    out += struct.pack("<BBH", len(profiles), len(macros), at)
    for n, d in profiles.items():
        t = bytearray(128)
        for b, (kind, mods, code) in d.items():
            struct.pack_into("<BBH", t, 4 * BIT[b], kind, mods, code)
        out += name9(n) + t
    out += lst + steps
    out += bytes(-len(out) % 4)
    return bytes(out)


def bank9(body, seq=1):
    return struct.pack("<4sIII", b"K9PC", len(body), sum9(seq, body), seq) + body


class UsbPad(SimPad):
    """usb: 1 cable with a PC, 0 none. asleep: the PC sleeps. polls: how often the PC asks for
    keyboard / mouse (ms), 0 = never."""
    cable_pc, asleep, polls, slot, names, flags = 1, 0, 8, 0, ("Game", "Work", ""), (1, 1, 1)

    def __init__(self, dump, image, body=None, raw=None, seq=1, **kw):
        self.seen, self.answers, self.next_poll, self.x, self.y, self.bad = [], [], 0, 0, 0, []
        self.names, self.slot = kw.pop("names", self.names), kw.pop("slot", self.slot)
        for k in ("cable_pc", "polls", "asleep"):
            if k in kw:
                setattr(self, k, kw.pop(k))
        full = bytearray(open(dump, "rb").read())
        full[0x56000:0x60000] = b"\xff" * 0xA000
        if body is not None:
            b = bank9(body, seq)
            full[0x56000:0x56000 + len(b)] = b
        if raw is not None:
            full[0x56000:0x60000] = raw
        self._full = full
        self._real_open = open
        kw.setdefault("mode", 4)
        controller_sim.open = lambda f, mode="r": _Mem(full) if f == dump else self._real_open(
            f, mode
        )
        try:
            super().__init__(dump, image, **kw)
        finally:
            del controller_sim.open
        self.settled = True

    @property
    def store(self):
        return bytes(self.m.flash[0x56000:0x60000])

    def poke(self):
        super().poke()
        r = self.m.ram
        r[0x651A] = 2 if self.cable_pc else 0
        r[0x6524] = self.cable_pc
        r[0x653E] = self.asleep
        r[0x66DE] = self.slot
        for i in range(3):
            struct.pack_into("<I", r, 0x66CC + 4 * i, 0x20200911 if self.flags[i] else 0xFFFFFFFF)
            r[NAMES + 32 * i:NAMES + 32 * i + 32] = name9(self.names[i])
        if self.polls and self.cable_pc and not self.asleep and self.ms >= self.next_poll:
            self.next_poll = self.ms + self.polls
            m = self.m
            if m.ready[2] is not None:
                self.take(m.ready[2])
                m.ready[2] = None
                m.regs[0x800122] = 0
        if self.cable_pc and not self.asleep and self.m.ready[3] is not None:
            self.answers.append(self.m.ready[3])
            self.m.ready[3] = None
            self.m.regs[0x800123] = 0

    @property
    def t(self):  # the controller's own clock in ms (reading it takes time in the simulator too)
        return self.m.clk // 16000

    def take(self, b):
        """What the PC makes of a report: (time, what, value)."""
        i = b[0]
        if len(b) != {1: 9, 2: 3, 3: 8}.get(i):
            self.bad.append(b.hex())
            return
        old = getattr(self, "now", {1: bytes(8), 2: bytes(2), 3: 0})
        self.now = old
        if i == 1:
            n = b[1:]
            o = old[1]
            if n[1]:
                self.bad.append(b.hex())
            for k in range(8):
                if (n[0] ^ o[0]) >> k & 1:
                    self.seen.append((self.t, "down" if n[0] >> k & 1 else "up", 0xE0 + k))
            for k in o[2:]:
                if k and k not in n[2:]:
                    self.seen.append((self.t, "up", k))
            for k in n[2:]:
                if k and k not in o[2:]:
                    self.seen.append((self.t, "down", k))
            old[1] = n
        elif i == 2:
            old[2] = b[1:]
            self.seen.append((self.t, "media", b[1] | b[2] << 8))
        else:
            q, dx, dy, w, h = struct.unpack("<Bhhbb", b[1:])
            if dx or dy:
                self.x += dx
                self.y += dy
                self.seen.append((self.t, "move", (dx, dy)))
            for k in range(8):
                if (q ^ old[3]) >> k & 1:
                    self.seen.append((self.t, "press" if q >> k & 1 else "let go", k))
            if w:
                self.seen.append((self.t, "wheel", w))
            if h:
                self.seen.append((self.t, "side wheel", h))
            old[3] = q

    def what(self):
        return [e[1:] for e in self.seen]

    def held(self):
        n = getattr(self, "now", None)
        return (
            []
            if n is None
            else [x for x in n[1][2:] if x]
            + [0xE0 + k for k in range(8) if n[1][0] >> k & 1]
            + ([("media", n[2])] if any(n[2]) else [])
            + ([("mouse", n[3])] if n[3] else [])
        )

    def run(self, ms, step=1):
        return super().run(ms, step)

    def press9(self, *names, ms=40, after=40):
        for n in names:
            self.hold(n)
        self.run(ms)
        for n in names:
            self.free(n)
        self.run(after)

    def hold(self, n):
        if n == "LT":
            self.trig |= 0xFF
        elif n == "RT":
            self.trig |= 0xFF00
        else:
            self.buttons |= 1 << BIT[n]

    def free(self, n):
        if n == "LT":
            self.trig &= 0xFF00
        elif n == "RT":
            self.trig &= 0xFF
        else:
            self.buttons &= ~(1 << BIT[n])

    def ask(self, op, where=0, data=b"", choice=0, count=None, word=b"KEY9", radio=0):
        """One message of the PC through the controller's whole command chain -> (result, data) or
        None."""
        n = len(data) if count is None else count
        q = bytes([0x81, 4]) + struct.pack("<HHHB4sBI", 0x121, 0, n, op, word, choice, where) + data
        q = q.ljust(64, b"\0")
        a = 0x4000
        self.m.ram[a:a + 64] = q
        k = len(self.answers)
        self.poke()
        self.m.call(0x11D8C, 0x840000 + a + 2, radio)
        self.poke()
        if len(self.answers) != k + 1:
            return None
        b = self.answers[-1]
        return b[1 + 1 + 0x0B], b[1 + 0x11:1 + 0x11 + struct.unpack_from("<H", b, 1 + 1 + 4)[0]], b

    def save(self, body, stop=None):
        """The same steps as the add-on."""
        r, s, _ = self.ask(0)
        seq = struct.unpack_from("<I", s, 16)[0] if any(s[4:20]) else 0
        b = bank9(body, seq + 1)
        n = 0

        def go(*a, **k):
            nonlocal n
            n += 1
            if stop is not None and n > stop:
                raise Off
            v = self.ask(*a, **k)
            assert v and v[0] == 0, (a, v)
            return v[1]

        for p in range((len(b) + 4095) // 4096):
            go(1, p)
        for o in list(range(32, len(b), 32)) + [0]:
            assert go(2, o, b[o:o + 32]) == b[o:o + 32]
        go(4)
        return n


class _Mem:
    def __init__(self, b):
        self.b = b

    def read(self):
        return bytes(self.b)


def again9(p, **kw):
    a = dict(
        mode=None, config=p.config, pages=p.pages, raw=p.store, names=p.names, slot=p.slot,
        cable_pc=p.cable_pc, polls=p.polls
    )
    a.update(kw)
    return UsbPad(p.dump, p.image, **a)


_state = HOOKS[0x1360]


# the radio's queue: type 4 is a message for the dongle, not a report for the game
def _queue(m, pc):
    if m.r[0] == 4:
        m.pad.greets = getattr(m.pad, "greets", 0) + 1
        return m.r[14] & ~1
    return _state(m, pc)


HOOKS[0x1360] = _queue
