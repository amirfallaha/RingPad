"""Runs the second chip's own (unmodified) code on the PC: UART bytes in, ring LED colours out."""

import struct
import pathlib

M = 0xFFFFFFFF


def sx(v, b):
    return v - (1 << b) if v >> (b - 1) & 1 else v


def bt(x, h, l):
    return x >> l & ((1 << (h - l + 1)) - 1)


def s32(v):
    return sx(v & M, 32)


class Second:
    GP, RET = 0x20002288, 0xDEAD0000

    def __init__(self, dump):
        f = pathlib.Path(dump).read_bytes()
        n = struct.unpack_from("<I", f, 0x1CA68 + 0x14)[0]
        self.flash = bytearray(b"\xff" * 0x10000)
        self.flash[0x3000:0x3000 + n] = f[0x1CA68:0x1CA68 + n]
        self.ram = bytearray(0x5000)
        self.ram[0:0x1A04] = self.flash[0x3100:0x4B04]
        self.ram[0x1A04:0x1AC8] = self.flash[0xEB80:0xEC44]
        self.r = [0] * 32
        self.saves, self.frames, self.log, self.io = 0, [], [], {}
        self.hooks = {
            0x6E9C: self.erase, 0x6E4A: self.write, 0x9446: self.shown, 0xD222: self.say,
            0xD3E0: self.say, 0x95B4: self.tx
        }
        self.sent = []
        self.call(0x85B2)  # load the light settings, as at power-on
        self.saves = 0

    # --- replaced hardware helpers
    def erase(self, a, n, *_):
        o = a & 0xFFFF
        self.flash[o:o + n] = b"\xff" * n
        if o == 0xF500 and n == 0x200:
            self.saves += 1
        return 4

    def write(self, a, src, n, *_):
        o = a & 0xFFFF
        for i in range(n):
            self.flash[o + i] &= self.ld(src + i, 1)
        return 4

    def shown(self, *_):
        px = []
        for i in range(24):
            g, r, b = (
                sum(
                    (self.ld(0x200024C0 + (i * 3 + c) * 8 + k, 1) == 0x78) << (7 - k)
                    for k in range(8)
                )
                for c in range(3)
            )
            px.append((r, g, b))
        self.frames.append(px)

    def say(self, a, *_):
        s = bytes(self.ld(a + i, 1) for i in range(60)).split(b"\0")[0]
        self.log.append(s.decode("ascii", "replace").strip())

    def tx(self, a, n, *_):
        self.sent.append(bytes(self.ld(a + i, 1) for i in range(n & 0xFFFF)))

    # --- memory
    def ld(self, a, n):
        a &= M
        if a >> 16 == 0x2000 and (a & 0xFFFF) + n <= 0x5000:
            m, o = self.ram, a & 0xFFFF
        elif a >> 16 in (0, 0x800):
            m, o = self.flash, a & 0xFFFF
        elif a >> 28 in (4, 0xE):
            return self.io.get(a, 0)
        else:
            raise MemoryError(f"read {a:#x} pc {self.pc:#x}")
        return int.from_bytes(m[o:o + n], "little")

    def st(self, a, v, n):
        a &= M
        if a >> 16 == 0x2000 and (a & 0xFFFF) + n <= 0x5000:
            self.ram[a & 0xFFFF:(a & 0xFFFF) + n] = (v & ((1 << 8 * n) - 1)).to_bytes(n, "little")
        elif a >> 28 in (4, 0xE):
            self.io[a] = v
        else:
            raise MemoryError(f"write {a:#x} pc {self.pc:#x}")

    # --- run one function to its return
    def call(self, pc, *args):
        r = self.r
        r[1], r[2], r[3] = self.RET, 0x20005000, self.GP
        for i, v in enumerate(args):
            r[10 + i] = v & M
        for _ in range(3_000_000):
            if pc == self.RET:
                return r[10]
            if pc in self.hooks:
                v = self.hooks[pc](*r[10:14])
                r[10] = v & M if v is not None else r[10]
                pc = r[1]
                continue
            self.pc = pc
            x = self.ld(pc, 2)
            pc = self.i32(x | self.ld(pc + 2, 2) << 16, pc) if x & 3 == 3 else self.i16(x, pc)
            r[0] = 0
        raise RuntimeError("did not return")

    def alu(self, f, a, b, alt, mul):
        if mul:
            sa, sb = s32(a), s32(b)
            if f == 0:
                return a * b
            if f == 1:
                return sa * sb >> 32
            if f == 2:
                return sa * b >> 32
            if f == 3:
                return a * b >> 32
            if b == 0:
                return M if f in (4, 5) else a
            if f == 4:
                return int(abs(sa) // abs(sb)) * (1 if (sa < 0) == (sb < 0) else -1)
            if f == 5:
                return a // b
            if f == 6:
                return (abs(sa) % abs(sb)) * (-1 if sa < 0 else 1)
            return a % b
        return [
            lambda: a - b if alt else a + b,
            lambda: a << (b & 31),
            lambda: int(s32(a) < s32(b)),
            lambda: int(a < b),
            lambda: a ^ b,
            lambda: s32(a) >> (b & 31) if alt else a >> (b & 31),
            lambda: a | b,
            lambda: a & b,
        ][f]()

    def i32(self, x, pc):
        r = self.r
        op, rd, f, a, b = x & 127, bt(x, 11, 7), bt(x, 14, 12), r[bt(x, 19, 15)], r[bt(x, 24, 20)]
        I = sx(x >> 20, 12)
        nx = pc + 4
        if op == 0x37:
            r[rd] = x & 0xFFFFF000
        elif op == 0x17:
            r[rd] = pc + (x & 0xFFFFF000) & M
        elif op == 0x6F:
            nx = (
                pc
                + sx(
                    bt(x, 31, 31) << 20
                    | bt(x, 19, 12) << 12
                    | bt(x, 20, 20) << 11
                    | bt(x, 30, 21) << 1,
                    21,
                )
                & M
            )
            r[rd] = pc + 4
        elif op == 0x67:
            nx = a + I & 0xFFFFFFFE
            r[rd] = pc + 4
        elif op == 0x63:
            t = {
                0: a == b, 1: a != b, 4: s32(a) < s32(b), 5: s32(a) >= s32(b), 6: a < b, 7: a >= b
            }[f]
            if t:
                nx = (
                    pc
                    + sx(
                        bt(x, 31, 31) << 12
                        | bt(x, 7, 7) << 11
                        | bt(x, 30, 25) << 5
                        | bt(x, 11, 8) << 1,
                        13,
                    )
                    & M
                )
        elif op == 0x03:
            n = 1 << (f & 3)
            v = self.ld(a + I, n)
            r[rd] = (v if f & 4 else sx(v, 8 * n)) & M
        elif op == 0x23:
            self.st(a + sx(x >> 25 << 5 | rd, 12), b, 1 << f)
        elif op == 0x13:
            r[rd] = (
                self.alu(f, a, bt(x, 24, 20) if f in (1, 5) else I & M, f == 5 and x >> 30 & 1, 0)
                & M
            )
        elif op == 0x33:
            r[rd] = self.alu(f, a, b, x >> 30 & 1, x >> 25 == 1) & M
        elif op == 0x73:
            r[rd] = 0
        elif op != 0x0F:
            raise NotImplementedError(f"{x:#x} at {pc:#x}")
        return nx

    def i16(self, x, pc):
        r = self.r
        q, f, rd, r2 = x & 3, x >> 13, bt(x, 11, 7), bt(x, 6, 2)
        p, s = 8 + bt(x, 4, 2), 8 + bt(x, 9, 7)
        nx = pc + 2
        i6 = sx(bt(x, 12, 12) << 5 | r2, 6)
        if q == 0:
            iw = bt(x, 12, 10) << 3 | bt(x, 6, 6) << 2 | bt(x, 5, 5) << 6
            ib = bt(x, 12, 12) | bt(x, 11, 10) << 3 | bt(x, 6, 5) << 1
            if f == 0 and x:
                r[p] = (
                    r[2]
                    + (bt(x, 10, 7) << 6 | bt(x, 12, 11) << 4 | bt(x, 5, 5) << 3 | bt(x, 6, 6) << 2)
                )
            elif f == 2:
                r[p] = self.ld(r[s] + iw, 4)
            elif f == 6:
                self.st(r[s] + iw, r[p], 4)
            elif f == 1:
                r[p] = self.ld(r[s] + ib, 1)
            elif f == 5:
                self.st(r[s] + ib, r[p], 1)
            elif f == 4:  # WCH stack-pointer byte/halfword forms
                k, b, h = bt(x, 6, 5), bt(x, 10, 7), bt(x, 10, 8) << 1 | bt(x, 7, 7) << 4
                if k == 0:
                    r[p] = self.ld(r[2] + b, 1)
                elif k == 1:
                    r[p] = self.ld(r[2] + h, 2)
                elif k == 2:
                    self.st(r[2] + b, r[p], 1)
                else:
                    self.st(r[2] + h, r[p], 2)
            else:
                raise NotImplementedError(f"{x:#x} at {pc:#x}")
        elif q == 1:
            if f == 0:
                r[rd] = r[rd] + i6 & M
            elif f in (1, 5):
                nx = (
                    pc
                    + sx(
                        bt(x, 12, 12) << 11 | bt(x, 8, 8) << 10 | bt(x, 10, 9) << 8
                        | bt(x, 6, 6) << 7 | bt(x, 7, 7) << 6 | bt(x, 2, 2) << 5
                        | bt(x, 11, 11) << 4 | bt(x, 5, 3) << 1,
                        12,
                    )
                    & M
                )
                if f == 1:
                    r[1] = pc + 2
            elif f == 2:
                r[rd] = i6 & M
            elif f == 3:
                if rd == 2:
                    r[2] = (
                        r[2]
                        + sx(
                            bt(x, 12, 12) << 9 | bt(x, 4, 3) << 7 | bt(x, 5, 5) << 6
                            | bt(x, 2, 2) << 5 | bt(x, 6, 6) << 4,
                            10,
                        )
                        & M
                    )
                else:
                    r[rd] = i6 << 12 & M
            elif f == 4:
                k = bt(x, 11, 10)
                if k == 0:
                    r[s] >>= r2
                elif k == 1:
                    r[s] = s32(r[s]) >> r2 & M
                elif k == 2:
                    r[s] &= i6 & M
                else:
                    r[s] = [r[s] - r[p], r[s] ^ r[p], r[s] | r[p], r[s] & r[p]][bt(x, 6, 5)] & M
            elif (r[s] == 0) == (f == 6):
                nx = (
                    pc
                    + sx(
                        bt(x, 12, 12) << 8 | bt(x, 6, 5) << 6 | bt(x, 2, 2) << 5
                        | bt(x, 11, 10) << 3 | bt(x, 4, 3) << 1,
                        9,
                    )
                    & M
                )
        else:
            ih = bt(x, 12, 10) << 3 | bt(x, 6, 5) << 1
            if f == 0:
                r[rd] = r[rd] << r2 & M
            elif f == 2:
                r[rd] = self.ld(
                    r[2] + (bt(x, 3, 2) << 6 | bt(x, 12, 12) << 5 | bt(x, 6, 4) << 2), 4
                )
            elif f == 6:
                self.st(r[2] + (bt(x, 8, 7) << 6 | bt(x, 12, 9) << 2), r[r2], 4)
            elif f == 1:
                r[p] = self.ld(r[s] + ih, 2)
            elif f == 5:
                self.st(r[s] + ih, r[p], 2)
            elif f == 4:
                if r2:
                    r[rd] = (r[rd] if x & 0x1000 else 0) + r[r2] & M
                else:
                    nx = r[rd] & 0xFFFFFFFE
                    if x & 0x1000:
                        r[1] = pc + 2
            else:
                raise NotImplementedError(f"{x:#x} at {pc:#x}")
        return nx

    # --- the outside world
    def uart(self, cmd, data=b""):
        f = bytes([0xAA, cmd]) + struct.pack("<H", len(data)) + data
        for b in f + struct.pack("<H", sum(f[1:]) & 0xFFFF):
            self.call(0x20001870, b)

    def step(self, buttons=0, power=1, kind=None):
        """One 30 ms round: the main chip's status message, then the second chip draws."""
        k = self.ram[0x1B30] if kind is None else kind
        self.uart(4, struct.pack("<IBBBBB", buttons, 6, 1, power, k, 0))
        self.call(0x20001074)
        return self.frames[-1] if self.frames else None

    @property
    def theme(self):
        return struct.unpack_from("<I", self.ram, 0x1A98)[0]


MAGIC = 0x20200911


def profile(leds=None):
    """The 164-byte profile message; only the per-LED part is filled in."""
    d = bytearray(164)
    if leds:
        d[0x40:] = struct.pack("<I24I", MAGIC, *(r << 16 | g << 8 | b for r, g, b in leds))
    return bytes(d)


def digits(pct, color):
    tens, units = (10, 0) if pct >= 100 else divmod(pct, 10)
    return (
        [color if i < tens else (0, 0, 0) for i in range(12)]
        + [color if i < units else (0, 0, 0) for i in range(12)]
    )
