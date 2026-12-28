"""The dongle's own boot program (its first 20 KB, never changed): the decision at the start,
putting
the spare copy back, rescue mode and its commands.
"""

import sys
import pathlib
import random
import struct

from radio_sim import *
from radio_sim import _mode, _ret
from fast import FastMain
from main_chip import Spi

LOOP, START, RESET, READ, WAIT = 0x1DE8, 0x7414, 0xBF8, 0x75A8, 0x75C4
MAGIC = 0xAEB14D6C
CODE = {}


class PowerOff(Exception):
    pass


def _read(b, pc):
    a, n, p = b.r[0], b.r[1], b.r[2] & 0xFFFF
    b.ram[p:p + n] = (
        bytes(b.flash[a + i & 0x7FFFF] for i in range(n)) if a + n > 0x80000 else b.flash[a:a + n]
    )
    b.reads += 1
    assert b.reads < 60_000, "reads for hours"
    return _ret(b)


def _wait(b, pc):
    b.clk += b.r[0] * 16
    return _ret(b)


class Boot(Dongle):
    hooks, stops = (
        {0x54: _mode, 0x5C: _mode, READ: _read, WAIT: _wait}, frozenset((LOOP, START, RESET))
    )
    fine = None

    def __init__(self, flash, hold=0, cut=None, slow=False):
        """hold: register 0x3C (survives a restart, not a power cut). cut: power goes off after that
        many bytes / erases of writing."""
        self.link = lambda f: None
        self.flash = flash
        self.ram = bytearray(random.Random(5).getrandbits(8) for _ in range(0x10000))
        self.ram[:0x3000] = flash[:0x3000]
        self.spi = Spi(flash)
        self.r, self.N, self.Z, self.C, self.V = [0] * 16, 0, 0, 0, 0
        self.regs = {0x80007D: 1}
        self.clk, self.busy_until, self.lost, self.minsp, self.steps = 1 << 20, 0, [], 1 << 32, 0
        self.op = [T[i] for i in range(16)]
        self.rs = 0
        self.ana = {0x3C: hold, 0x88: 0x80, 0xCF: 0xC0, 0x7F: 1}
        self.ep0, self.at0 = bytearray(64), 0
        self.fifo = {i: [] for i in range(2, 9)}
        self.out = {2: [], 5: [], 6: []}
        self.outat = {2: 0, 5: 0, 6: 0}
        self.reads = 0
        self.unplugs = self.edge = 0
        self.early = []
        self.code = CODE.setdefault(slow, {})
        if slow:
            self.hooks = {k: v for k, v in self.hooks.items() if k != READ}
        if cut is not None:
            self.limit(cut)
        self.state = self.go(0)

    def limit(self, n):
        spi, left = self.spi, [n]
        end = spi.end

        def stop():
            c = spi.tx[0] if spi.tx else None
            if c in (2, 0x20):
                if left[0] <= 0:
                    raise PowerOff
                left[0] -= 1
            end()

        spi.end = stop

    def ld(self, a, n):
        a &= M
        if a < 0x7400:
            return int.from_bytes(self.flash[a:a + n], "little")
        if a < 0x7800:
            return int.from_bytes(self.ram[a:a + n], "little")
        assert a >= 0x80000, f"boot program read {a:#x} at {self.pc:#x}"
        if a == 0x80011A:
            v = self.out[2][self.outat[2]]
            self.outat[2] += 1
            return v
        return super().ld(a, n)

    def go(self, pc):
        n = 0
        code = self.code
        while True:
            pc = (code.get(pc) or self.block(pc))(self)
            n += 1
            if pc == LOOP:
                return "rescue"
            if pc == START:
                assert self.r[0] == 0x5000
                return "start"
            if pc == RESET:
                return "reset"
            assert n < 3_000_000, hex(pc)

    # ---- rescue mode, as the PC sees it
    def message(self, b):
        """One report from the PC; the answer is a report from the dongle or None."""
        assert self.state == "rescue" and len(b) == 64
        g = self.regs
        self.out[5] = list(b)
        self.outat[5] = 0
        g[0x800115] = 64
        g[0x800139] = g.get(0x800139, 0) | 0x20
        self.fifo[4] = []
        g[0x800124] = 0
        for _ in range(3):
            self.state = self.go(self.first())
            if self.state != "rescue":
                break
        return bytes(self.fifo[4]) if g.get(0x800124) else None

    def first(self):
        return (self.code.get(LOOP) or self.block(LOOP))(self)


def power_on(flash, **k):
    return Boot(flash, **k)
