"""Small TC32 (Telink) disassembler: maps each halfword to its Thumb-1 twin and prints it, with
literals and callers."""

import struct
import sys
import pathlib
import collections

# TC32 top nibble -> Thumb top nibble
T = {
    0xF: 0x0, 0xE: 0x1, 0xA: 0x2, 0xB: 0x3, 0x0: 0x4, 0x1: 0x5, 0x5: 0x6, 0x4: 0x7, 0x2: 0x8,
    0x3: 0x9, 0x7: 0xA, 0x6: 0xB, 0xD: 0xC, 0xC: 0xD, 0x8: 0xE, 0x9: 0xF
}
R = [
    "r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12", "sp", "lr",
    "pc"
]
ALU = [
    "and", "eor", "lsl", "lsr", "asr", "adc", "sbc", "ror", "tst", "neg", "cmp", "cmn", "orr",
    "mul", "bic", "mvn"
]
CC = [
    "eq", "ne", "cs", "cc", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le", "al", "nv"
]


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


class Image:
    """Flash dump. RAM-resident code runs at 0..ram_size but is stored from app start."""

    def __init__(self, path):
        self.flash = pathlib.Path(path).read_bytes()
        self.app = 0x5000
        self.ram_size = struct.unpack_from("<H", self.flash, self.app + 0x0C)[0] * 16
        self.n = struct.unpack_from("<I", self.flash, self.app + 0x18)[0]

    def off(self, addr):
        return addr + self.app if addr < self.ram_size else addr

    def h(self, a):
        return struct.unpack_from("<H", self.flash, self.off(a))[0]

    def w(self, a):
        return struct.unpack_from("<I", self.flash, self.off(a))[0]


def dis(img, a):
    """(text, size, kind, target): kind is one of None, 'call', 'jump', 'cjump', 'lit', 'ret'."""
    x = img.h(a)
    t = T[x >> 12] << 12 | x & 0xFFF
    o, rd, rs, rn = t >> 11, t & 7, t >> 3 & 7, t >> 6 & 7
    i5, i8, r8 = t >> 6 & 31, t & 255, t >> 8 & 7
    if o < 3:
        return f"{['lsl','lsr','asr'][o]} {R[rd]}, {R[rs]}, #{i5}", 2, None, None
    if o == 3:
        op = "sub" if t & 0x200 else "add"
        if t & 0x400:
            return (
                (f"mov {R[rd]}, {R[rs]}" if rn == 0 else f"{op} {R[rd]}, {R[rs]}, #{rn}"),
                2,
                None,
                None,
            )
        return f"{op} {R[rd]}, {R[rs]}, {R[rn]}", 2, None, None
    if o < 8:
        return f"{['mov','cmp','add','sub'][o-4]} {R[r8]}, #{i8:#x}", 2, None, None
    if o == 8:
        if not t & 0x400:
            return f"{ALU[t>>6&15]} {R[rd]}, {R[rs]}", 2, None, None
        hd, hs, op = rd | t >> 4 & 8, t >> 3 & 15, t >> 8 & 3
        if op == 3:
            return f"bx {R[hs]}", 2, "ret", None
        return f"{['add','cmp','mov'][op]} {R[hd]}, {R[hs]}", 2, None, None
    if o == 9:
        la = (a & ~3) + 4 + i8 * 4
        try:
            v = img.w(la)
        except struct.error:
            v = 0
        return f"ldr {R[r8]}, ={v:#x}", 2, "lit", (la, v)
    if o in (10, 11):
        return (
            f"{['str','strh','strb','ldrsb','ldr','ldrh','ldrb','ldrsh'][t>>9&7]} {R[rd]}, "
            f"[{R[rs]}, {R[rn]}]",
            2,
            None,
            None,
        )
    if o < 16:
        return (
            f"{['str','ldr','strb','ldrb'][o-12]} {R[rd]}, [{R[rs]}, #{i5*(4 if o<14 else 1):#x}]",
            2,
            None,
            None,
        )
    if o < 18:
        return f"{['strh','ldrh'][o-16]} {R[rd]}, [{R[rs]}, #{i5*2:#x}]", 2, None, None
    if o < 20:
        return f"{['str','ldr'][o-18]} {R[r8]}, [sp, #{i8*4:#x}]", 2, None, None
    if o < 22:
        return f"add {R[r8]}, {['pc','sp'][o-20]}, #{i8*4:#x}", 2, None, None
    if o in (22, 23):
        k = t >> 8 & 15
        if k == 0:
            return f"{'sub' if t & 0x80 else 'add'} sp, #{(t&127)*4:#x}", 2, None, None
        if k in (4, 5, 12, 13):
            regs = (
                [R[i] for i in range(8) if t >> i & 1]
                + ([["lr"], ["pc"]][k >= 12] if k & 1 else [])
            )
            return (
                f"{'pop' if k>=12 else 'push'} {{{', '.join(regs)}}}",
                2,
                "ret" if k == 13 else None,
                None,
            )
        return f".tc32 {x:#06x}", 2, None, None
    if o < 26:
        return (
            f"{['stm','ldm'][o-24]} {R[r8]}!, {{{', '.join(R[i] for i in range(8) if t>>i&1)}}}",
            2,
            None,
            None,
        )
    if o in (26, 27):
        c = t >> 8 & 15
        if c >= 14:
            return f".tc32 {x:#06x}", 2, None, None
        d = a + 4 + sx(i8, 8) * 2
        return f"b{CC[c]} {d:#x}", 2, "cjump", d
    if o == 28:
        d = a + 4 + sx(t & 0x7FF, 11) * 2
        return f"b {d:#x}", 2, "jump", d
    if o == 30:
        y = img.h(a + 2)
        if T[y >> 12] == 0xF and y & 0x800:
            d = (a + 4 + (sx(t & 0x7FF, 11) << 12) + ((y & 0x7FF) << 1)) & 0xFFFFFFFF
            return f"bl {d:#x}", 4, "call", d
    return f".half {x:#06x}", 2, None, None


def explore(img, seeds, limit):
    """Follow code from the seeds. Returns {addr: (text, size, kind, target)}, callers and literal
    uses."""
    code, calls, lits, starts = (
        {}, collections.defaultdict(list), collections.defaultdict(list), set(seeds)
    )
    todo = list(seeds)
    while todo:
        a = todo.pop()
        while a not in code and 0 <= a < limit and not a & 1:
            ins = dis(img, a)
            code[a] = ins
            _, size, kind, tgt = ins
            if kind == "call" and tgt < limit:
                calls[tgt].append(a)
                if tgt not in starts:
                    starts.add(tgt)
                    todo.append(tgt)
            elif kind == "cjump":
                todo.append(tgt)
            elif kind == "jump":
                todo.append(tgt)
                break
            elif kind == "ret":
                break
            elif kind == "lit":
                lits[tgt[1]].append(a)
            a += size
    return code, calls, lits, starts


def analyse(path):
    img = Image(path)
    limit = 0x5000 + img.n
    # Entry point, interrupt entry, and every push {.., lr} that a pointer or a sweep can reach.
    seeds = {0}
    for a in list(range(0x20, img.ram_size, 2)) + list(range(0x5000 + img.ram_size, limit, 2)):
        if img.h(a) >> 8 == 0x65 and img.h(a) != 0x6500:
            seeds.add(a)
    code, calls, lits, starts = explore(img, seeds, limit)
    return img, code, calls, lits, starts


def function(code, start):
    """Addresses of the function at start, following its own branches."""
    seen, todo = set(), [start]
    while todo:
        a = todo.pop()
        while a in code and a not in seen:
            seen.add(a)
            _, size, kind, tgt = code[a]
            if kind == "cjump":
                todo.append(tgt)
            if kind == "jump":
                todo.append(tgt)
                break
            if kind == "ret":
                break
            a += size
    return sorted(seen)


def show(img, code, calls, start):
    print(
        f"--- {start:#x}  callers: "
        f"{', '.join(hex(c) for c in calls.get(start, [])[:12]) or 'none seen'}"
    )
    prev = None
    for a in function(code, start):
        if prev is not None and a > prev:
            print("      ...")
        t = code[a]
        print(f"{a:06x}  {t[0]}")
        prev = a + t[1]


if __name__ == "__main__":
    img, code, calls, lits, starts = analyse(sys.argv[1])
    bad = sum(1 for v in code.values() if v[0].startswith("."))
    print(
        f"ram code {img.ram_size:#x}, code length {img.n:#x}, instructions {len(code)}, unknown "
        f"{bad}, functions {len(starts)}"
    )
    peer = 0x5000 + img.n + 4
    m = struct.unpack_from("<I", img.flash, peer + 0x14)[0]
    print(
        f"peer image at {peer:#x}, first words {img.flash[peer:peer+32].hex(' ')}, size word {m:#x}"
    )
    for name, v in (("raw buttons", 0x845FE8), ("decoded buttons", 0x846D44)):
        print(name, hex(v), "used at", [hex(x) for x in lits.get(v, [])][:40])
