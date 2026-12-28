"""Both chips together: the main chip's real code (stock or modified) talking to the second chip's
real code."""

import random
import struct

from tc32 import T
from light_chip import Second, sx

M = 0xFFFFFFFF
MS = 16000  # clock ticks per millisecond
STAR, SQUARE, UP, DOWN, LEFT, RIGHT, BTN = 1 << 16, 1 << 27, 1 << 9, 1 << 8, 1 << 7, 1 << 6, 1 << 5


class Spi:
    """The main chip's flash as its own code drives it: command bytes on 0x80000c, chip select /
    auto-read on 0x80000d."""

    def __init__(self, mem):
        self.mem, self.cs, self.auto = mem, 1, 0
        self.tx, self.rx, self.wel = [], 0, 0
        self.erases, self.writes, self.bad = [], [], []

    def ctrl(self, v):
        if v & 1:
            if not self.cs:
                self.end()
            self.cs = 1
            self.auto = 0
        elif self.cs:
            self.cs = 0
            self.auto = 0
            self.tx = []
        else:
            self.auto = v >> 3 & 1

    def addr(self):
        return self.tx[1] << 16 | self.tx[2] << 8 | self.tx[3]

    def shift(self, b):
        self.tx.append(b)
        c, n = self.tx[0], len(self.tx)
        self.rx = 0
        if c == 3 and n > 4:
            self.rx = self.mem[self.addr() + n - 5]
        elif c == 0x9F and 1 < n < 5:
            self.rx = (0xC8, 0x60, 0x13)[n - 2]

    def put(self, b):
        if not self.cs:
            self.shift(b)

    def get(self):
        v = self.rx
        if self.auto and not self.cs:
            self.shift(0)
        return v

    def end(self):
        c, t = self.tx[0] if self.tx else None, self.tx
        if c == 6:
            self.wel = 1
        elif c == 2:
            a = self.addr()
            self.writes.append((a, len(t) - 4))
            if not self.wel:
                self.bad.append("write without enable")
            for i, b in enumerate(t[4:]):
                p = a & ~255 | a + i & 255
                self.mem[p] &= b
            self.wel = 0
        elif c == 0x20:
            a = self.addr() & ~0xFFF
            self.erases.append(a)
            if not self.wel:
                self.bad.append("erase without enable")
            self.mem[a:a + 0x1000] = b"\xff" * 0x1000
            self.wel = 0


class Main:
    """TC32 (Thumb-1 semantics) interpreter over the flash image."""
    RET = 0xFFFFFFFE

    def __init__(self, full, link):
        self.flash, self.ram, self.link = full, bytearray(0x10000), link
        self.spi = Spi(full)
        self.ram[:0x5040] = full[0x5000:0xA040]
        self.r, self.N, self.Z, self.C, self.V = [0] * 16, 0, 0, 0, 0
        self.regs = {0x800598: 0, 0x800588: 0}
        self.clk, self.busy_until, self.lost, self.minsp, self.steps = 1 << 20, 0, [], 1 << 32, 0
        self.rs = struct.unpack_from("<H", full, 0x500C)[0] * 16
        self.op = [T[i] for i in range(16)]

    def ld(self, a, n):
        a &= M
        if a >> 16 == 0x84:
            o = a & 0xFFFF
            return int.from_bytes(self.ram[o:o + n], "little")
        if a < 0x80000:
            o = a + 0x5000 if a < self.rs else a
            return int.from_bytes(self.flash[o:o + n], "little")
        if a >> 12 == 0x800:
            if a == 0x800740:  # reading the clock takes about a microsecond
                self.clk += 16
                return self.clk & M
            if a == 0x80009E:
                return int(self.clk >= self.busy_until)
            if a == 0x80000C:
                return self.spi.get()
            if a == 0x80000D:
                return 0
            return self.regs.get(a, 0)
        raise MemoryError(f"main read {a:#x} at {self.pc:#x}")

    def st(self, a, v, n):
        a &= M
        if a >> 16 == 0x84:
            o = a & 0xFFFF
            if 0x6D88 <= o < 0x6D88 + 0x204 and self.clk < self.busy_until:
                self.lost.append(("buffer overwritten while sending", hex(self.pc)))
            self.ram[o:o + n] = (v & (1 << 8 * n) - 1).to_bytes(n, "little")
        elif a >> 12 == 0x800:
            if a == 0x800C24 and v & 2:  # start of a transmission
                ln = struct.unpack_from("<I", self.ram, 0x6D88)[0]
                self.busy_until = self.clk + ln * 160
                self.link(bytes(self.ram[0x6D8C:0x6D8C + ln]))
            elif a == 0x80000C:
                self.spi.put(v & 255)
            elif a == 0x80000D:
                k = len(self.spi.erases)
                self.spi.ctrl(v & 255)
                self.clk += 60 * MS * (len(self.spi.erases) - k)
            else:
                self.regs[a] = v
        else:
            raise MemoryError(f"main write {a:#x} at {self.pc:#x}")

    def call(self, pc, *args, stop=None, sp=None):
        r = self.r
        r[13] = sp or struct.unpack_from("<I", self.flash, 0x50D4)[0] - 0x40
        r[14] = self.RET
        top = r[13]
        for i, v in enumerate(args):
            r[i] = v & M
        saved = [0x11111111 * i for i in range(4, 8)]
        r[4:8] = saved
        while pc != self.RET and pc != stop:
            self.pc = pc
            pc = self.one(pc)
            self.steps += 1
            if r[13] < self.minsp:
                self.minsp = r[13]
        assert r[13] == top and (stop or r[4:8] == saved), (
            f"stack or saved registers damaged by {args}"
        )
        return r[0]

    def nz(self, v):
        v &= M
        self.N, self.Z = v >> 31, int(v == 0)
        return v

    def addc(self, a, b, c):
        t = a + b + c
        v = t & M
        self.C = t >> 32
        self.V = (~(a ^ b) & (a ^ v)) >> 31 & 1
        return self.nz(v)

    def one(self, pc):
        r = self.r
        x = self.ld(pc, 2)
        t = self.op[x >> 12] << 12 | x & 0xFFF
        o = t >> 11
        rd, rs, rn, i5, i8, r8 = t & 7, t >> 3 & 7, t >> 6 & 7, t >> 6 & 31, t & 255, t >> 8 & 7
        nx = pc + 2
        if o < 3:
            v = r[rs]
            if o == 0:
                if i5:
                    self.C = v >> (32 - i5) & 1
                v <<= i5
            else:
                n = i5 or 32
                s = v if o == 1 else sx(v, 32)
                self.C = s >> (n - 1) & 1
                v = s >> n
            r[rd] = self.nz(v)
        elif o == 3:
            b = rn if t & 0x400 else r[rn]
            r[rd] = self.addc(r[rs], ~b & M, 1) if t & 0x200 else self.addc(r[rs], b, 0)
        elif o == 4:
            r[r8] = self.nz(i8)
        elif o == 5:
            self.addc(r[r8], ~i8 & M, 1)
        elif o == 6:
            r[r8] = self.addc(r[r8], i8, 0)
        elif o == 7:
            r[r8] = self.addc(r[r8], ~i8 & M, 1)
        elif o == 8:
            if not t & 0x400:
                k, a, b = t >> 6 & 15, r[rd], r[rs]
                if k in (2, 3, 4):
                    n = b & 255
                    if n:
                        if k == 2:
                            self.C = a >> (32 - n) & 1 if n <= 32 else 0
                            a = a << n if n < 32 else 0
                        else:
                            s = a if k == 3 else sx(a, 32)
                            self.C = s >> min(n - 1, 40) & 1
                            a = s >> min(n, 40)
                    r[rd] = self.nz(a)
                elif k == 5:
                    r[rd] = self.addc(a, b, self.C)
                elif k == 6:
                    r[rd] = self.addc(a, ~b & M, self.C)
                elif k == 8:
                    self.nz(a & b)
                elif k == 9:
                    r[rd] = self.addc(0, ~b & M, 1)
                elif k == 10:
                    self.addc(a, ~b & M, 1)
                elif k == 11:
                    self.addc(a, b, 0)
                elif k == 7:
                    raise NotImplementedError("ror")
                else:
                    r[rd] = self.nz(
                        {0: a & b, 1: a ^ b, 12: a | b, 13: a * b, 14: a & ~b, 15: ~b}[k]
                    )
            else:
                hd, hs, k = rd | t >> 4 & 8, t >> 3 & 15, t >> 8 & 3
                if k == 3:
                    return r[hs] & ~1
                if k == 0:
                    r[hd] = r[hd] + r[hs] & M
                elif k == 1:
                    self.addc(r[hd], ~r[hs] & M, 1)
                else:
                    r[hd] = r[hs]
                if hd == 15:
                    return r[15] & ~1
        elif o == 9:
            r[r8] = self.ld((pc & ~3) + 4 + i8 * 4, 4)
        elif o < 12:
            a, k = r[rs] + r[rn], t >> 9 & 7
            if k < 3:
                self.st(a, r[rd], (4, 2, 1)[k])
            else:
                r[rd] = [
                    lambda: sx(self.ld(a, 1), 8) & M,
                    lambda: self.ld(a, 4),
                    lambda: self.ld(a, 2),
                    lambda: self.ld(a, 1),
                    lambda: sx(self.ld(a, 2), 16) & M,
                ][k - 3]()
        elif o < 18:
            n = (4, 4, 1, 1, 2, 2)[o - 12]
            a = r[rs] + i5 * n
            if o & 1:
                r[rd] = self.ld(a, n)
            else:
                self.st(a, r[rd], n)
        elif o == 18:
            self.st(r[13] + i8 * 4, r[r8], 4)
        elif o == 19:
            r[r8] = self.ld(r[13] + i8 * 4, 4)
        elif o < 22:
            r[r8] = (r[13] if o == 21 else (pc & ~3) + 4) + i8 * 4 & M
        elif o < 24:
            k = t >> 8 & 15
            if k == 0:
                r[13] += -(t & 127) * 4 if t & 128 else (t & 127) * 4
            else:
                L = [i for i in range(8) if t >> i & 1]
                if k in (4, 5):
                    L += [14] * (k & 1)
                    r[13] -= 4 * len(L)
                    for i, g in enumerate(L):
                        self.st(r[13] + 4 * i, r[g], 4)
                elif k in (12, 13):
                    for g in L:
                        r[g] = self.ld(r[13], 4)
                        r[13] += 4
                    if k & 1:
                        v = self.ld(r[13], 4)
                        r[13] += 4
                        return v & ~1
                else:
                    raise NotImplementedError(f"{x:#x} at {pc:#x}")
        elif o < 26:
            a = r[r8]
            for i in range(8):
                if t >> i & 1:
                    if o == 24:
                        self.st(a, r[i], 4)
                    else:
                        r[i] = self.ld(a, 4)
                    a += 4
            if o == 24 or not t >> r8 & 1:
                r[r8] = a & M
        elif o < 28:
            c = t >> 8 & 15
            N, Z, C, V = self.N, self.Z, self.C, self.V
            if [
                Z, not Z, C, not C, N, not N, V, not V, C and not Z, not C or Z, N == V, N != V,
                not Z and N == V, Z or N != V
            ][c]:
                nx = pc + 4 + sx(i8, 8) * 2
        elif o == 28:
            nx = pc + 4 + sx(t & 0x7FF, 11) * 2
        elif o == 30:
            y = self.ld(pc + 2, 2)
            r[14] = pc + 4 | 1
            nx = pc + 4 + (sx(t & 0x7FF, 11) << 12) + ((y & 0x7FF) << 1) & M
        else:
            raise NotImplementedError(f"{x:#x} at {pc:#x}")
        return nx


class Pad:
    """The controller as seen by a user: buttons and battery in, ring picture out."""

    def __init__(
        self, dump, image=None, mode=2, pct=80, config=None, profile=False, early=0, page=None
    ):
        self.drop = self.inject = None
        full = bytearray(open(dump, "rb").read())
        if image:
            full[0x5000:0x5000 + 0x23800] = open(image, "rb").read()
        self.stock = image is None
        self.dump = dump
        self.s = Second(dump)
        if config is not None:
            self.s.flash[0xF000:0xF800] = config
            self.s.call(0x85B2)
            self.s.saves = 0
        self.queue, self.sentlog = [], []
        if page is not None:
            full[0x2D000:0x2E000] = page
        self.m = Main(full, self.queue.append)
        self.m.ram[0x5FAC] = 1  # stock unlocks the flash before its first own save
        self.m.ram[0x5A00:0x5A80] = full[0x1C6DC:0x1C75C]
        self.ms, self.next_draw, self.pct, self.buttons = 0, 31, pct, 0
        self.power, self.test = 1, 0
        if profile:  # a saved PC-software profile with its own colours
            self.m.ram[0x66CC:0x66CC + 0x640] = profile
            self.m.regs[0x800588] = 8
        # RAM is not clean at power-on; for our image it even holds words that look
        # like valid settings
        g = random.Random(5)
        for i in range(0x7780, 0x8000, 4):
            struct.pack_into(
                "<I", self.m.ram, i, 0x20200911 if image and g.random() < .3 else g.getrandbits(32)
            )
        self.poke()
        if early:  # the main loop turns a few times before the profile is sent
            self.run(early)
        self.m.call(0xDAB4)  # stock sends the profile while starting
        self.deliver()
        if config is None and mode is not None:
            self.s.uart(0x19, bytes([mode]))
            self.s.saves = 0
        self.run(200)

    def poke(self):
        r = self.m.ram
        r[0x6D11], r[0x6034], r[0x6040], r[0x5F89] = 1, self.power, self.test, self.pct

    def deliver(self):
        for f in self.queue:
            if self.drop and f[1] != 4 and self.drop():
                continue
            self.sentlog.append((self.ms, f[1], bytes(f[4:-2])))
            for b in f:
                self.s.call(0x20001870, b)
        self.queue.clear()
        for f in self.s.sent:
            for b in f:
                self.m.call(0x1634, b)
        self.s.sent.clear()

    def run(self, ms, step=3):
        """Advance time; returns the list of ring pictures that were visible."""
        start = len(self.s.frames)
        for _ in range(0, ms, step):
            self.ms += step
            self.m.clk += step * MS
            self.poke()
            struct.pack_into("<I", self.m.ram, 0x5FE8, self.buttons)
            self.m.call(0xD99C, stop=0xD9A0)  # the main loop's status call, stock or modified
            assert struct.unpack_from("<I", self.m.ram, 0x5FE8)[0] == self.buttons, (
                "real buttons were changed"
            )
            if self.inject:
                self.inject(self)
            self.m.call(0x1718)  # stock resend logic
            self.deliver()
            if self.ms >= self.next_draw:
                self.next_draw += 31
                self.s.call(0x20001074)
                pkt = bytearray(14)  # second chip's regular report carries the mode
                pkt[12] = self.s.call(0x8A0C) & 255
                f = bytes([3, 14, 0]) + pkt
                f = b"\xAA" + f + struct.pack("<H", sum(f))
                for b in f:
                    self.m.call(0x1634, b)
        return self.s.frames[start:]

    def press(self, *seq):
        """(buttons, milliseconds) pairs, then everything released."""
        out = []
        for b, ms in seq:
            self.buttons = b
            out += self.run(ms)
        self.buttons = 0
        return out

    @property
    def mode(self):
        return self.s.theme

    def look(self):
        return ring(self.s.frames[-1]) if self.s.frames else "never drawn"


def theirs(p):
    """Light settings the second chip really uses: presets, tracing brightness, speed, one-colour
    brightness."""
    b = p.s.ram[0x2368:0x2368 + 0xE8]
    return (
        [b[0], b[0x4C], b[0x98]],
        [b[12 + 12 * i + k] for i in range(5) for k in (0, 1)],
        [b[0x5A + 12 * i] for i in range(5)],
        [b[0xA4 + 12 * i] for i in range(5)],
    )


def ours(p):
    b = p.m.ram[0x7F20:0x7F38]
    return list(b[0:3]), list(b[4:14]), list(b[14:19]), list(b[19:24])


def page(p):
    return bytes(p.m.flash[0x2D000:0x2E000])


def ring(px):
    def c(p):
        r, g, b = p
        return (
            "."
            if p == (0, 0, 0)
            else "R"
            if not g and not b
            else "G"
            if not r and not b
            else "Y"
            if not b and r > g
            else "o"
        )

    return "".join(map(c, px[:12])) + " " + "".join(map(c, px[12:]))
