"""The controller: start, main loop, button scan, battery, charger, vibration and power-off of the
main
chip, together with the second chip, which draws the lights. All of it is the real code; only the
radio, the USB port and the wires of the buttons are replaced.
"""

import sys
import pathlib
import random
import struct

sys.path.insert(1, str(pathlib.Path(__file__).resolve().parents[1] / "toolchain"))
from main_chip import *
from fast import FastMain, FastSecond
import main_chip
import os

HOME, PAIR, PROF, L4, R4 = 1 << 17, 1 << 18, 1 << 28, 1 << 21, 1 << 30
BOTH = SQUARE | STAR
B, R, S = 0x7E80, 0x7EC0, 0x7F00
ADC = 0x497 * 0xE74


class Off(Exception):
    pass


SLOW = os.environ.get("SLOW")
Base, Second = (Main, Second) if SLOW else (FastMain, FastSecond)


class SimMain(Base):
    """Runs the real code; the few parts that need real wires or radio are answered here."""
    pad = None
    ZERO = {
        0x11374, 0x10E14, 0x408, 0x178C, 0x112C0, 0xEEF8, 0xD73C, 0x2BC, 0xE1A8, 0x15768, 0x165E0,
        0xFBA8, 0xDA20, 0xD54C
    }
    NOTE = {
        0xE180: "pairing", 0xFF40: "pairing", 0xDCC8: "profile switched", 0xE878: "profile erased",
        0xE884: "profile erased"
    }

    stops = frozenset((0xD932, 0xD93A, 0xD994, 0xD9A0))

    def one(self, pc):
        h = HOOKS.get(pc)
        if h is None:
            return Main.one(self, pc)
        return h(self, pc)


def _ret(m, v=0):
    m.r[0] = v & M
    return m.r[14] & ~1


def _div(m, pc):
    # the chip's dividing unit; the routine puts the kind into r2: 0x150 = 3, 0x154 = 1,
    # 0x158 = 2, 0x15C = 0. Bit 0 = with sign, bit 1 = remainder.
    # (Until 2026-12-28 this file had 0x154 and 0x15C the wrong way round: version 11 passed
    # every test, but on the real controller the cursor jumped.)
    a, b, k = m.r[0], m.r[1], {0x150: 3, 0x154: 1, 0x158: 2, 0x15C: 0}[pc]
    assert b, f"division by zero, called from {m.r[14]:#x}"
    if k & 1:
        a, b = sx(a, 32), sx(b, 32)
    q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
    m.r[2] = k
    return _ret(m, a - q * b if k & 2 else q)


def _scan(m, pc):  # instead of reading the wires of the button matrix
    p = m.pad
    m.r[4] = p.buttons & ~HOME
    m.regs[0x800580] = m.regs.get(0x800580, 0) & ~2 | (0 if p.buttons & HOME else 2)
    return 0x5FA


def _trig(m, pc):
    struct.pack_into("<H", m.ram, 0x6D50, m.pad.trig)
    return _ret(m)


def _game(m, pc):
    a = m.r[1] & 0xFFFF
    g = struct.unpack_from("<IIIH", m.ram, a)
    if not m.pad.game or m.pad.game[-1][1:] != g:
        m.pad.game.append((m.pad.ms,) + g)
    return _ret(m, 1)


def _sleep(m, pc):
    m.clk += m.r[0] * 16
    return _ret(m)


def _adc(m, pc):
    return _ret(m, -(-m.pad.mv * 1000 * 8192 // ADC))


def _off(m, pc):
    raise Off


def _skip(m, pc):
    return _ret(m)


def _note(m, pc):
    m.pad.notes.append((m.pad.ms, SimMain.NOTE[pc]))
    return _ret(m)


def _bat(m, pc):
    if not m.pad.real:
        return _ret(m)
    if SLOW:
        return Main.one(m, pc)
    m.r[13] -= 4
    m.st(m.r[13], m.r[14], 4)
    return 0x3B2


HOOKS = {
    0x150: _div, 0x154: _div, 0x158: _div, 0x15C: _div, 0x4AC: _scan, 0x418: _trig, 0x1360: _game,
    0x1B1C: _sleep, 0x1252C: _adc, 0xFC9E: _off, 0x3B0: _bat, 0x1838: lambda m, pc: 0x1718
}
HOOKS.update({a: _skip for a in SimMain.ZERO})
HOOKS.update({a: _note for a in SimMain.NOTE})
SimMain.hooks = HOOKS


class SimPad(main_chip.Pad):
    """real = False: the percentage is simply p.pct (light tests). real = True: battery voltage
    p.mv, lines p.cable, p.dock, p.done."""

    def __init__(
        self, dump, image, mode=2, pct=80, config=None, profile=False, early=0, page=None,
        pages=None, real=False, mv=3900, state=1, cable=0, dock=0, done=0, seed=5, settle=200
    ):
        self.drop = self.inject = None
        self.real, self.mv, self.cable, self.dock, self.done = real, mv, cable, dock, done
        full = bytearray(open(dump, "rb").read())
        full[0x5000:0x5000 + 0x23800] = open(image, "rb").read()
        self.stock, self.dump, self.image = False, dump, image
        self.s = Second(dump)
        if config is not None:
            self.s.flash[0xF000:0xF800] = config
            self.s.call(0x85B2)
            self.s.saves = 0
        self.queue, self.sentlog, self.game, self.notes, self.vib, self.light = (
            [], [], [], [], [], 0
        )
        if page is not None:
            full[0x2D000:0x2E000] = page
        if pages is not None:
            full[0x29000:0x31000] = pages
        m = self.m = SimMain(full, self.queue.append)
        m.pad = self
        if not SLOW:
            m.blocks()
        if not SLOW:
            m.blocks()
        m.ram[0x5FAC] = 1
        m.ram[0x5A00:0x5A80] = full[0x1C6DC:0x1C75C]
        m.ram[0x615F] = 1
        self.ms, self.next_draw, self.pct, self.buttons, self.trig, self.sticks = (
            0, 31, pct, 0, 0, (0x7FFF7FFF, 0x7FFF7FFF)
        )
        self.power, self.test, self.auto, self.off = state, 0, real, False
        m.regs[0x800588] = 0
        if profile:
            m.ram[0x66CC:0x66CC + 0x640] = profile
            self.usb = 8
        else:
            self.usb = 0
        g = random.Random(seed)
        for i in range(0x7780, 0x8000, 4):
            struct.pack_into("<I", m.ram, i, 0x20200911 if g.random() < .3 else g.getrandbits(32))
        m.ram[0x6034] = state
        self.poke()
        try:
            m.call(0xD92E, stop=0xD93A if real else 0xD932)
        except Off:
            self.off = True
            return
        self.poke()
        if early:
            self.run(early)
        m.call(0xDAB4)
        self.deliver()
        if config is None and mode is not None:
            self.s.uart(0x19, bytes([mode]))
            self.s.saves = 0
        if settle:
            self.run(settle)

    def poke(self):
        r, g = self.m.ram, self.m.regs
        r[0x6D11], r[0x6040] = 1, self.test
        g[0x800588] = self.usb | (0x80 if self.dock else 0) | 4
        g[0x800598] = (2 if self.cable else 0) | (4 if self.done else 0) | 0x21
        struct.pack_into("<II", r, 0x6D38, *self.sticks)
        if not self.auto:
            r[0x6034] = self.power
        if not self.real:
            r[0x5F89] = r[0x5F8C] = self.pct

    @property
    def state(self):
        return self.m.ram[0x6034]

    @property
    def shown(self):
        return self.m.ram[0x5F89]

    @property
    def rec(self):
        return self.m.ram[R + 0x0E]

    def b(self, o):
        return self.m.ram[B + o]

    def setting(self):
        return self.b(0x19), self.b(0x1A)

    @property
    def pages(self):
        return bytes(self.m.flash[0x29000:0x31000])

    @property
    def config(self):
        return bytes(self.s.flash[0xF000:0xF800])

    def loop(self):
        """One turn of the real main loop."""
        m = self.m
        r = m.r
        r[13] = struct.unpack_from("<I", m.flash, 0x50D4)[0] - 0x40
        top = r[13]
        r[4], r[5], r[6], r[7] = 0x800740, 0x845F80, 0x186A00, 0x77777777
        pc = 0xD994
        while SLOW:
            m.pc = pc
            pc = m.one(pc)
            m.steps += 1
            if r[13] < m.minsp:
                m.minsp = r[13]
            if pc == 0xD994:
                break
        while not SLOW:
            pc = (m.code.get(pc) or m.block(pc))(m)
            if pc == 0xD994:
                break
        assert r[13] == top and r[4:8] == [0x800740, 0x845F80, 0x186A00, 0x77777777], (
            "stack or saved registers damaged"
        )

    def run(self, ms, step=3):
        start = len(self.s.frames)
        if self.off:
            return []
        for _ in range(0, ms, step):
            self.ms += step
            self.m.clk += step * MS
            self.poke()
            try:
                self.loop()
            except Off:  # 0x0E = the second chip goes to sleep
                self.off = True
                self.queue[:] = [f for f in self.queue if f[1] != 0x0E]
                self.deliver()
                return self.s.frames[start:]
            home = self.m.ram[0x5FB9] > 9 and self.buttons & HOME
            assert (
                struct.unpack_from("<I", self.m.ram, 0x5FE8)[0]
                == self.buttons & ~HOME | (HOME if home else 0)
            ), "real buttons were changed"
            if self.inject:
                self.inject(self)
            self.deliver()
            v = max(self.m.regs.get(a, 0) & 0xFFFF for a in (0x800798, 0x80079C))
            if v and (not self.vib or self.vib[-1][1]):
                self.vib.append([self.ms, 0])
            if not v and self.vib and not self.vib[-1][1]:
                self.vib[-1][1] = self.ms
            if self.ms >= self.next_draw:
                self.next_draw += 31
                self.s.call(0x20001074)
                pkt = bytearray(14)
                pkt[12] = self.s.call(0x8A0C) & 255
                f = bytes([3, 14, 0]) + pkt
                f = b"\xAA" + f + struct.pack("<H", sum(f))
                for b in f:
                    self.m.call(0x1634, b)
        return self.s.frames[start:]

    def seconds(self, n, mv=None, every=None):
        """Only the once-a-second battery part (for hours of simulated time)."""
        for i in range(n):
            if self.off:
                return
            if mv is not None:
                self.mv = mv(i) if callable(mv) else mv
            self.m.clk += 1000 * MS
            self.ms += 1000
            self.poke()
            try:
                self.m.call(0xDFD4)
            except Off:
                self.off = True
                self.queue.clear()
                return
            self.queue.clear()
            if every:
                every(self, i)

    def switch_off(self):
        """The stock power-off routine (nothing happens on power)."""
        try:
            self.m.call(0xFC48)
        except Off:
            self.off = True
        self.queue.clear()

    @property
    def docklight(self):
        return round((self.m.regs.get(0x8007A4, 0) & 0xFFFF) / 100)


def again(p, **kw):
    """The same controller switched on again: both flash memories kept, everything else new."""
    a = dict(
        mode=None, config=p.config, pages=p.pages, real=p.real, mv=p.mv, cable=p.cable,
        dock=p.dock, done=p.done, seed=p.ms & 1023
    )
    a.update(kw)
    return SimPad(p.dump, p.image, **a)


def Pad(dump, image=None, **kw):
    return SimPad(dump, image, **kw) if image else main_chip.Pad(dump, None, **kw)
