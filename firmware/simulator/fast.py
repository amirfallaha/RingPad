"""The two chip simulators, faster: each straight piece of machine code is translated once into a
Python function. The results are the same as those of main_chip.Main and light_chip.Second (set
SLOW=1 to use these instead).
"""

import struct

from tc32 import T
from main_chip import Main
from light_chip import Second, sx, bt, s32

M = 0xFFFFFFFF
OP = [T[i] for i in range(16)]


def st4(m, a, v):
    o = a - 0x840000
    if 0 <= o < 0xFFFD and not 0x6D85 <= o < 0x6F8C:
        struct.pack_into("<I", m.ram, o, v)
    else:
        m.st(a, v, 4)


def st2(m, a, v):
    o = a - 0x840000
    if 0 <= o < 0xFFFF and not 0x6D87 <= o < 0x6F8C:
        struct.pack_into("<H", m.ram, o, v & 0xFFFF)
    else:
        m.st(a, v, 2)


def st1(m, a, v):
    o = a - 0x840000
    if 0 <= o < 0x10000 and not 0x6D88 <= o < 0x6F8C:
        m.ram[o] = v & 255
    else:
        m.st(a, v, 1)


def ld4(m, a):
    o = a - 0x840000
    return struct.unpack_from("<I", m.ram, o)[0] if 0 <= o < 0xFFFD else m.ld(a, 4)


def ld2(m, a):
    o = a - 0x840000
    return struct.unpack_from("<H", m.ram, o)[0] if 0 <= o < 0xFFFF else m.ld(a, 2)


def ld1(m, a):
    o = a - 0x840000
    return m.ram[o] if 0 <= o < 0x10000 else m.ld(a, 1)


def low():  # remember the lowest stack position
    return "\n if r[13]<m.minsp: m.minsp=r[13]"


def tc(m, pc, stops):
    """Python source for the code from pc to the next jump: list of (text, flags written, flags
    read)."""
    out, a, n = [], pc, 0

    def add(text, w="", rd=""):
        out.append((text, w, rd))

    NZ = " m.N=v>>31;m.Z=int(v==0)"

    def arith(d, A, B, sub, keep=True):  # flags of a + b or a - b
        add(
            f" a={A};b={B};t=a+b+{1 if sub else 0};v=t&{M}"
            if not sub
            else f" a={A};b={M}&~({B});t=a+b+1;v=t&{M}"
        )
        if keep:
            add(f" r[{d}]=v")
        add(NZ, "n")
        add(" m.C=t>>32", "c")
        add(" m.V=(~(a^b)&(a^v))>>31&1", "v")

    while True:
        if n and a in stops:
            add(f" return {a}")
            break
        x = m.ld(a, 2)
        t = OP[x >> 12] << 12 | x & 0xFFF
        o = t >> 11
        n += 1
        rd, rs, rn, i5, i8, r8 = t & 7, t >> 3 & 7, t >> 6 & 7, t >> 6 & 31, t & 255, t >> 8 & 7
        nx = a + 2
        if o < 3:
            add(f" v=r[{rs}]")
            if o == 0:
                if i5:
                    add(f" m.C=v>>{32 - i5}&1", "c")
                add(f" v=v<<{i5}&{M}")
            else:
                k = i5 or 32
                if o == 2:
                    add(" s=v-(v>>31<<32)")
                else:
                    add(" s=v")
                add(f" m.C=s>>{k - 1}&1", "c")
                add(f" v=s>>{k}&{M}")
            add(f" r[{rd}]=v")
            add(NZ, "n")
        elif o == 3:
            arith(rd, f"r[{rs}]", str(rn) if t & 0x400 else f"r[{rn}]", bool(t & 0x200))
        elif o == 4:
            add(f" r[{r8}]={i8}")
            add(f" m.N=0;m.Z={int(i8 == 0)}", "n")
        elif o == 5:
            arith(0, f"r[{r8}]", str(i8), True, False)
        elif o == 6:
            arith(r8, f"r[{r8}]", str(i8), False)
        elif o == 7:
            arith(r8, f"r[{r8}]", str(i8), True)
        elif o == 8:
            if not t & 0x400:
                k = t >> 6 & 15
                if k in (2, 3, 4):
                    add(f" a=r[{rd}];n=r[{rs}]&255")
                    if k == 2:
                        add(" if n: m.C=a>>(32-n)&1 if n<=32 else 0;a=a<<n if n<32 else 0", "", "c")
                    else:
                        add(
                            " if n: s="
                            + ("a" if k == 3 else "a-(a>>31<<32)")
                            + ";m.C=s>>min(n-1,40)&1;a=s>>min(n,40)",
                            "",
                            "c",
                        )
                    add(f" v=a&{M};r[{rd}]=v")
                    add(NZ, "n")
                elif k == 5:
                    add(f" a=r[{rd}];b=r[{rs}];t=a+b+m.C;v=t&{M};r[{rd}]=v", "", "c")
                    add(NZ, "n")
                    add(" m.C=t>>32", "c")
                    add(" m.V=(~(a^b)&(a^v))>>31&1", "v")
                elif k == 6:
                    add(f" a=r[{rd}];b={M}&~r[{rs}];t=a+b+m.C;v=t&{M};r[{rd}]=v", "", "c")
                    add(NZ, "n")
                    add(" m.C=t>>32", "c")
                    add(" m.V=(~(a^b)&(a^v))>>31&1", "v")
                elif k == 8:
                    add(f" v=r[{rd}]&r[{rs}]")
                    add(NZ, "n")
                elif k == 9:
                    arith(rd, "0", f"r[{rs}]", True)
                elif k == 10:
                    arith(0, f"r[{rd}]", f"r[{rs}]", True, False)
                elif k == 11:
                    arith(0, f"r[{rd}]", f"r[{rs}]", False, False)
                elif k == 7:
                    raise NotImplementedError("ror")
                else:
                    e = {
                        0: "{0}&{1}", 1: "{0}^{1}", 12: "{0}|{1}", 13: "{0}*{1}&4294967295",
                        14: "{0}&~{1}", 15: "~{1}&4294967295"
                    }[k].format(f"r[{rd}]", f"r[{rs}]")
                    add(f" v={e};r[{rd}]=v")
                    add(NZ, "n")
            else:
                hd, hs, k = rd | t >> 4 & 8, t >> 3 & 15, t >> 8 & 3
                if k == 3:
                    add(f" return r[{hs}]&~1")
                    break
                if k == 0:
                    add(f" r[{hd}]=r[{hd}]+r[{hs}]&{M}" + (low() if hd == 13 else ""))
                elif k == 1:
                    arith(0, f"r[{hd}]", f"r[{hs}]", True, False)
                else:
                    add(f" r[{hd}]=r[{hs}]" + (low() if hd == 13 else ""))
                if hd == 15 and k != 1:
                    add(" return r[15]&~1")
                    break
        elif o == 9:
            add(f" r[{r8}]={m.ld((a & ~3) + 4 + i8 * 4, 4)}")
        elif o < 12:
            k = t >> 9 & 7
            A = f"r[{rs}]+r[{rn}]&{M}"
            if k < 3:
                add(f" st{(4, 2, 1)[k]}(m,{A},r[{rd}])")
            else:
                add(
                    f" r[{rd}]="
                    + (
                        f"((ld1(m,{A})^128)-128)&{M}", f"ld4(m,{A})", f"ld2(m,{A})", f"ld1(m,{A})",
                        f"((ld2(m,{A})^32768)-32768)&{M}"
                    )[k - 3]
                )
        elif o < 18:
            k = (4, 4, 1, 1, 2, 2)[o - 12]
            A = f"r[{rs}]+{i5 * k}&{M}"
            add(f" r[{rd}]=ld{k}(m,{A})" if o & 1 else f" st{k}(m,{A},r[{rd}])")
        elif o == 18:
            add(f" st4(m,r[13]+{i8 * 4},r[{r8}])")
        elif o == 19:
            add(f" r[{r8}]=ld4(m,r[13]+{i8 * 4})")
        elif o < 22:
            add(f" r[{r8}]=r[13]+{i8 * 4}&{M}" if o == 21 else f" r[{r8}]={(a & ~3) + 4 + i8 * 4}")
        elif o < 24:
            k = t >> 8 & 15
            if k == 0:
                add(f" r[13]{'-' if t & 128 else '+'}={(t & 127) * 4}" + low())
            else:
                L = [i for i in range(8) if t >> i & 1]
                if k in (4, 5):
                    L += [14] * (k & 1)
                    add(f" r[13]-={4 * len(L)}" + low())
                    for i, g in enumerate(L):
                        add(f" st4(m,r[13]+{4 * i},r[{g}])")
                elif k in (12, 13):
                    add(" q=r[13]")
                    for i, g in enumerate(L):
                        add(f" r[{g}]=ld4(m,q+{4 * i})")
                    if k & 1:
                        add(f" v=ld4(m,q+{4 * len(L)});r[13]=q+{4 * len(L) + 4};return v&~1")
                        break
                    add(f" r[13]=q+{4 * len(L)}")
                else:
                    raise NotImplementedError(f"{x:#x} at {a:#x}")
        elif o < 26:
            add(f" q=r[{r8}]")
            L = [i for i in range(8) if t >> i & 1]
            for i, g in enumerate(L):
                add(f" st4(m,q+{4 * i},r[{g}])" if o == 24 else f" r[{g}]=ld4(m,q+{4 * i})")
            if o == 24 or not t >> r8 & 1:
                add(f" r[{r8}]=q+{4 * len(L)}&{M}")
        elif o < 28:
            c = t >> 8 & 15
            e = [
                "m.Z", "not m.Z", "m.C", "not m.C", "m.N", "not m.N", "m.V", "not m.V",
                "m.C and not m.Z", "not m.C or m.Z", "m.N==m.V", "m.N!=m.V",
                "not m.Z and m.N==m.V", "m.Z or m.N!=m.V"
            ][c]
            add(f" return {a + 4 + sx(i8, 8) * 2} if {e} else {nx}", "", "nvc")
            break
        elif o == 28:
            add(f" return {a + 4 + sx(t & 0x7FF, 11) * 2}")
            break
        elif o == 30:
            y = m.ld(a + 2, 2)
            add(
                f" r[14]={a + 4 | 1};return "
                f"{a + 4 + (sx(t & 0x7FF, 11) << 12) + ((y & 0x7FF) << 1) & M}"
            )
            break
        else:
            raise NotImplementedError(f"{x:#x} at {a:#x}")
        a = nx
        if n > 60:
            add(f" return {a}")
            break
    live, keep = set("ncv"), []
    for text, w, rd in reversed(out):
        if w and not set(w) & live:
            continue
        live -= set(w)
        live |= set(rd)
        keep.append(text)
    return "def f(m):\n r=m.r;m.pc=%d;m.steps+=%d\n" % (pc, n) + "\n".join(reversed(keep)), n


CACHE = {}


class FastMain(Main):
    hooks = {}
    stops = frozenset()

    def blocks(self):
        key = bytes(self.flash[0x5000:0x28800])
        self.code = CACHE.setdefault(hash(key), {})
        return self.code

    def block(self, pc):
        h = self.hooks.get(pc)
        if h:
            def f(m, h=h, pc=pc):
                m.steps += 1
                m.pc = pc
                return h(m, pc)
        else:
            src, _ = tc(self, pc, self.stops | self.hooks.keys())
            g = {k: globals()[k] for k in ("st1", "st2", "st4", "ld1", "ld2", "ld4")}
            exec(src, g)
            f = g["f"]
        self.code[pc] = f
        return f

    def call(self, pc, *args, stop=None, sp=None):
        assert stop is None or stop in self.stops, f"{stop:#x} is not a stop"
        r = self.r
        r[13] = sp or struct.unpack_from("<I", self.flash, 0x50D4)[0] - 0x40
        r[14] = self.RET
        top = r[13]
        for i, v in enumerate(args):
            r[i] = v & M
        saved = [0x11111111 * i for i in range(4, 8)]
        r[4:8] = saved
        code = self.code
        RET = self.RET
        while pc != RET and pc != stop:
            pc = (code.get(pc) or self.block(pc))(self)
        assert r[13] == top and (stop or r[4:8] == saved), (
            f"stack or saved registers damaged by {args}"
        )
        return r[0]


def rv(s, pc):
    out, a, n = [], pc, 0
    add = out.append
    R = lambda i: f"r[{i}]" if i else "0"

    def put(d, e):
        add(f" r[{d}]={e}" if d else f" {e}")

    def S(e):
        return f"s32({e})"

    while True:
        if n and a in s.hooks:
            add(f" return {a}")
            break
        x = s.ld(a, 2)
        n += 1
        if x & 3 == 3:
            x |= s.ld(a + 2, 2) << 16
            op, rd, f, A, B = (
                x & 127, bt(x, 11, 7), bt(x, 14, 12), R(bt(x, 19, 15)), R(bt(x, 24, 20))
            )
            I = sx(x >> 20, 12)
            nx = a + 4
            if op == 0x37:
                put(rd, x & 0xFFFFF000)
            elif op == 0x17:
                put(rd, a + (x & 0xFFFFF000) & M)
            elif op == 0x6F:
                if rd:
                    add(f" r[{rd}]={a + 4}")
                add(
                    f" return "
                    f"{a + sx(bt(x, 31, 31) << 20 | bt(x, 19, 12) << 12 | bt(x, 20, 20) << 11 | bt(x, 30, 21) << 1, 21) & M}"
                )
                break
            elif op == 0x67:
                add(f" q={A}+{I}&{0xFFFFFFFE}")
                rd and add(f" r[{rd}]={a + 4}")
                add(" return q")
                break
            elif op == 0x63:
                e = {
                    0: f"{A}=={B}", 1: f"{A}!={B}", 4: f"{S(A)}<{S(B)}", 5: f"{S(A)}>={S(B)}",
                    6: f"{A}<{B}", 7: f"{A}>={B}"
                }[f]
                add(
                    f" return "
                    f"{a + sx(bt(x, 31, 31) << 12 | bt(x, 7, 7) << 11 | bt(x, 30, 25) << 5 | bt(x, 11, 8) << 1, 13) & M} "
                    f"if {e} else {nx}"
                )
                break
            elif op == 0x03:
                k = 1 << (f & 3)
                e = f"m.ld({A}+{I},{k})"
                put(rd, e if f & 4 or k == 4 else f"sx({e},{8 * k})&{M}")
            elif op == 0x23:
                add(f" m.st({A}+{sx(x >> 25 << 5 | rd, 12)},{B},{1 << f})")
            elif op in (0x13, 0x33):
                alt = x >> 30 & 1
                b = (str(bt(x, 24, 20)) if f in (1, 5) else str(I & M)) if op == 0x13 else B
                if op == 0x13:
                    alt = alt if f == 5 else 0
                if op == 0x33 and x >> 25 == 1:
                    put(rd, f"m.alu({f},{A},{B},0,True)&{M}")
                else:
                    put(
                        rd,
                        [
                            f"{A}{'-' if alt else '+'}{b}&{M}",
                            f"{A}<<({b}&31)&{M}",
                            f"int({S(A)}<{S(b)})",
                            f"int({A}<{b})",
                            f"{A}^{b}",
                            f"{S(A)}>>({b}&31)&{M}" if alt else f"{A}>>({b}&31)",
                            f"{A}|{b}",
                            f"{A}&{b}",
                        ][f],
                    )
            elif op == 0x73:
                put(rd, 0)
            elif op != 0x0F:
                raise NotImplementedError(f"{x:#x} at {a:#x}")
        else:
            # the short forms: only the common ones are translated, the rest runs
            # through the original interpreter
            q, f, rd, r2 = x & 3, x >> 13, bt(x, 11, 7), bt(x, 6, 2)
            p, g = 8 + bt(x, 4, 2), 8 + bt(x, 9, 7)
            nx = a + 2
            i6 = sx(bt(x, 12, 12) << 5 | r2, 6)
            iw = bt(x, 12, 10) << 3 | bt(x, 6, 6) << 2 | bt(x, 5, 5) << 6
            ib = bt(x, 12, 12) | bt(x, 11, 10) << 3 | bt(x, 6, 5) << 1
            if q == 0 and f == 2:
                add(f" r[{p}]=m.ld(r[{g}]+{iw},4)")
            elif q == 0 and f == 6:
                add(f" m.st(r[{g}]+{iw},r[{p}],4)")
            elif q == 0 and f == 1:
                add(f" r[{p}]=m.ld(r[{g}]+{ib},1)")
            elif q == 0 and f == 5:
                add(f" m.st(r[{g}]+{ib},r[{p}],1)")
            elif q == 1 and f == 0:
                rd and add(f" r[{rd}]=r[{rd}]+{i6}&{M}")
            elif q == 1 and f == 2:
                rd and add(f" r[{rd}]={i6 & M}")
            elif q == 1 and f == 4 and bt(x, 11, 10) == 0:
                add(f" r[{g}]>>={r2}")
            elif q == 1 and f == 4 and bt(x, 11, 10) == 2:
                add(f" r[{g}]&={i6 & M}")
            elif q == 1 and f == 4 and bt(x, 11, 10) == 3:
                add(f" r[{g}]=r[{g}]{'-^|&'[bt(x, 6, 5)]}r[{p}]&{M}")
            elif q == 2 and f == 0:
                rd and add(f" r[{rd}]=r[{rd}]<<{r2}&{M}")
            else:
                jump = q == 1 and f in (1, 5, 6, 7) or q == 2 and f == 4 and not r2
                if jump:
                    add(f" q=m.i16({x},{a});r[0]=0;return q")
                    break
                add(f" m.i16({x},{a});r[0]=0")
        a = nx
        if n > 60:
            add(f" return {a}")
            break
    return "def f(m):\n r=m.r;m.pc=%d\n" % pc + "\n".join(out)


RV = {}


class FastSecond(Second):
    def call(self, pc, *args):
        r = self.r
        r[1], r[2], r[3] = self.RET, 0x20005000, self.GP
        hooks, RET = self.hooks, self.RET
        for i, v in enumerate(args):
            r[10 + i] = v & M
        for _ in range(3_000_000):
            if pc == RET:
                return r[10]
            if pc in hooks:
                v = hooks[pc](*r[10:14])
                r[10] = v & M if v is not None else r[10]
                pc = r[1]
                continue
            f = RV.get(pc)
            if f is None:
                g = {"sx": sx, "s32": s32}
                exec(rv(self, pc), g)
                f = RV[pc] = g["f"]
            pc = f(self)
        raise RuntimeError("did not return")
