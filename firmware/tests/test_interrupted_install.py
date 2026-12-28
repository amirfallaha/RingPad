"""The installation interrupted at any moment: what does the controller's own boot program do then?

Its test (0x1e4): flag byte at 0x501e, length N at 0x5018, sum of N - 4 bytes against the word at N.
The controller may come back with the old or the new program, or in rescue mode, but never with a
mixture of both.

usage: test_interrupted_install.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import struct
import collections

from locations import old_version

full = bytearray(open(sys.argv[1], "rb").read())
new = open(sys.argv[2], "rb").read()
group = sys.argv[3]
stock = bytes(full[0x5000:0x28800])
before = open(old_version("v11"), "rb").read()
W = 32
n = failed = 0


def passes(f, base):
    if f[0x501E] == 0:
        return True
    n = struct.unpack_from("<I", f, 0x5018)[0]
    if n > 0x100000:  # header missing: the test runs practically forever
        return None
    return (
        sum(f[base:base + (n - 4) // 4 * 4]) & 0xFFFFFFFF
        == struct.unpack_from("<I", f, base + n)[0]
    )


def meta(f):
    m = f[0x31000:0x31034]
    return (
        struct.unpack_from("<II", m, 0x1C) == (0x32000, 0x23800)
        and f[0x3201C:0x3201E] == b"\x12\x60"
    )


for title, a, b in (
    ("over the version before", before, new),
    ("back to the version before", new, before),
    ("over the original", stock, new),
    ("back to the original", new, stock),
):
    f = bytearray(full)
    f[0x5000:0x28800] = a
    res = collections.Counter()
    bad = []
    order = [
        s
        for s in [*range(0x6000, 0x29000, 0x1000), 0x5000]
        if a[s - 0x5000:s - 0x4000] != b[s - 0x5000:s - 0x4000]
    ]

    def look(tag):
        ok = passes(f, 0x5000)
        if ok:
            r = (
                "starts normally"
                if bytes(f[0x5000:0x28800]) in (a, b)
                else "STARTS A MIXED PROGRAM"
            )
        elif ok is None:
            r = "needs the rescue buttons (LB + RB)"
        else:
            r = (
                "original comes back by itself from the spare copy"
                if passes(f, 0x32000) and meta(f)
                else "rescue mode by itself"
            )
        res[r] += 1
        if "MIXED" in r:
            bad.append(tag)

    look("start")
    for s in order:
        end = min(s + 0x1000, 0x28800)
        f[s:end] = b"\xff" * (end - s)
        look((hex(s), "erased"))
        for c in range(s, end, W):
            f[c:c + W] = b[c - 0x5000:c - 0x5000 + W]
            look((hex(s), hex(c)))
    print(title, "| sectors", [hex(x) for x in order], "| moments checked", sum(res.values()))
    [print("   ", v, "x", k) for k, v in res.most_common()]
    print("    mixed at:", bad[:6] or "never")
    n += sum(res.values())
    failed += len(bad)
print(group, ":", n, "checks,", failed, "failed")
