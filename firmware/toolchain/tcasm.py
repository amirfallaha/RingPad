"""Mini assembler for the main chip (TC32), Thumb-style text in, machine code out. Inverse of
tc32.py."""

import re
import struct

from tc32 import T, R, ALU, CC

INV = {v: k for k, v in T.items()}
LO = {f"r{i}": i for i in range(8)}


def enc(t):  # Thumb halfword -> TC32 halfword
    return INV[t >> 12] << 12 | t & 0xFFF


def num(s):
    return int(s, 0)


class Asm:
    def __init__(self, base, symbols=None):
        self.base, self.sym, self.items, self.labels = base, dict(symbols or {}), [], {}

    def val(self, s):
        s = s.strip()
        if s in self.sym:
            return self.sym[s]
        if s in self.labels:
            return self.labels[s]
        m = re.fullmatch(r"(\w+)\+(\w+)", s)
        return self.val(m[1]) + self.val(m[2]) if m else num(s)

    def source(self, text):
        """Two passes: sizes first, then encoding. Literals go to '.pool' lines."""
        lines = []
        for raw in text.splitlines():
            s = raw.split(";")[0].strip()
            while (m := re.match(r"(\w+):\s*", s)):
                lines.append(("label", m[1]))
                s = s[m.end():]
            if s:
                lines.append(("ins", s))
        a, pool, plan = self.base, [], []
        for kind, s in lines:
            if kind == "label":
                self.labels[s] = a
                continue
            if s == ".pool":
                a = a + 3 & ~3
                plan.append((a, "pool", list(pool)))
                for i, v in enumerate(pool):  # nearest pool wins on lookup below
                    self.labels["=" + v] = a + 4 * i
                plan[-1] = (a, "pool", [(v, a + 4 * i) for i, v in enumerate(pool)])
                a += 4 * len(pool)
                pool = []
                continue
            if s.startswith(".byte"):
                b = [x for x in s[5:].split(",")]
                plan.append((a, "bytes", b))
                a += len(b)
                a += a & 1
                continue
            m = re.match(r"ldr (r\d), ?=(.+)", s)
            if m and m[2] not in pool:
                pool.append(m[2])
            plan.append((a, "ins", s))
            a += 4 if s.startswith("bl ") else 2
        assert not pool, f"literals without .pool: {pool}"
        self.end = a
        out = bytearray(a - self.base)
        pools = [p for p in plan if p[1] == "pool"]
        self.listing = []
        for at, kind, x in plan:
            o = at - self.base
            if kind == "pool":
                for v, la in x:
                    struct.pack_into("<I", out, la - self.base, self.val(v) & 0xFFFFFFFF)
            elif kind == "bytes":
                out[o:o + len(x)] = bytes(self.val(b) for b in x)
            else:
                lits = {}
                for p in reversed(pools):
                    if p[0] >= at:  # earliest following pool overrides later ones
                        lits.update(dict(p[2]))
                hs = self.one(x, at, lits)
                for i, h in enumerate(hs):
                    struct.pack_into("<H", out, o + 2 * i, h)
                self.listing.append((at, x))
        return bytes(out)

    def one(self, s, a, lits):
        op, _, rest = s.partition(" ")
        rest = rest.strip()
        A = [x.strip() for x in re.split(r",(?![^\[{]*[\]}])", rest)] if rest else []

        def bad(why=""):
            raise ValueError(f"{a:#x}: {s}: {why or 'not supported'}")

        def imm(x, top, mul=1):
            v = self.val(x[1:])
            if v % mul or not 0 <= v // mul <= top:
                bad("immediate out of range")
            return v // mul

        if op == "bl":
            d = self.val(A[0]) - (a + 4)
            if d & 1 or not -(1 << 22) <= d < 1 << 22:
                bad("range")
            return [enc(0xF000 | d >> 12 & 0x7FF), enc(0xF800 | d >> 1 & 0x7FF)]
        if op == "b":
            d = self.val(A[0]) - (a + 4)
            if not -2048 <= d < 2048:
                bad("range")
            return [enc(0xE000 | d >> 1 & 0x7FF)]
        if op[0] == "b" and op[1:] in CC[:14]:
            d = self.val(A[0]) - (a + 4)
            if not -256 <= d < 256:
                bad(f"range {d}")
            return [enc(0xD000 | CC.index(op[1:]) << 8 | d >> 1 & 0xFF)]
        if op == "bx":
            return [enc(0x4700 | R.index(A[0]) << 3)]
        if op in ("push", "pop"):
            regs = [x.strip() for x in A[0].strip("{}").split(",")]
            v = 0xB400 if op == "push" else 0xBC00
            for x in regs:
                v |= 0x100 if x in ("lr", "pc") else 1 << LO[x]
            return [enc(v)]
        if op == "stm":
            return [
                enc(
                    0xC000
                    | LO[A[0].rstrip("!")] << 8
                    | sum(1 << LO[x.strip()] for x in A[1].strip("{}").split(","))
                )
            ]
        if op in ("ldr", "str", "ldrb", "strb", "ldrh", "strh"):
            rd = LO[A[0]]
            if op == "ldr" and A[1].startswith("="):
                d = lits[A[1][1:]] - ((a & ~3) + 4)
                if d % 4 or not 0 <= d < 1024:
                    bad(f"literal range {d}")
                return [enc(0x4800 | rd << 8 | d >> 2)]
            m = re.fullmatch(r"\[(\w+)(?:, ?(#?\w+))?\]", A[1]) or bad()
            b, o = m[1], m[2] or "#0"
            if b == "sp":
                return [enc((0x9800 if op == "ldr" else 0x9000) | rd << 8 | imm(o, 255, 4))]
            if o.startswith("#"):
                base, mul = {
                    "str": (0x6000, 4), "ldr": (0x6800, 4), "strb": (0x7000, 1),
                    "ldrb": (0x7800, 1), "strh": (0x8000, 2), "ldrh": (0x8800, 2)
                }[op]
                return [enc(base | imm(o, 31, mul) << 6 | LO[b] << 3 | rd)]
            return [
                enc(
                    {
                        "str": 0x5000, "strh": 0x5200, "strb": 0x5400, "ldr": 0x5800,
                        "ldrh": 0x5A00, "ldrb": 0x5C00
                    }[op]
                    | LO[o] << 6
                    | LO[b] << 3
                    | rd
                )
            ]
        if op in ("add", "sub") and A[0] == "sp":
            return [enc(0xB000 | (0x80 if op == "sub" else 0) | imm(A[1], 127, 4))]
        if op == "add" and len(A) == 3 and A[1] == "sp":
            return [enc(0xA800 | LO[A[0]] << 8 | imm(A[2], 255, 4))]
        if op in ("mov", "cmp", "add", "sub") and len(A) == 2 and A[1].startswith("#"):
            return [
                enc(
                    {"mov": 0x2000, "cmp": 0x2800, "add": 0x3000, "sub": 0x3800}[op]
                    | LO[A[0]] << 8
                    | imm(A[1], 255)
                )
            ]
        if op == "mov" and A[1] in LO:
            return [enc(0x1C00 | LO[A[1]] << 3 | LO[A[0]])]
        if op in ("add", "sub") and len(A) == 3:
            v = 0x1800 | (0x200 if op == "sub" else 0) | LO[A[1]] << 3 | LO[A[0]]
            return [
                enc(v | 0x400 | imm(A[2], 7) << 6 if A[2].startswith("#") else v | LO[A[2]] << 6)
            ]
        if op in ("lsl", "lsr", "asr") and len(A) == 3:
            return [
                enc(
                    ["lsl", "lsr", "asr"].index(op) << 11
                    | imm(A[2], 31) << 6
                    | LO[A[1]] << 3
                    | LO[A[0]]
                )
            ]
        if op in ALU and len(A) == 2:
            return [enc(0x4000 | ALU.index(op) << 6 | LO[A[1]] << 3 | LO[A[0]])]
        bad()
