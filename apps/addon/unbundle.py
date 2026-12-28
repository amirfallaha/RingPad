"""Unpacks the .NET files out of your own copy of the 8BitDo app into a folder: the add-on is
compiled against them. usage: unbundle.py "8BitDo Ultimate Software V2.exe" folder
The folder belongs to 8BitDo and Microsoft: do not publish it."""

import sys
import struct
import mmap
import pathlib

src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
f = open(src, "rb")
m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
sig = bytes.fromhex(
    "8b1202b96a61203872 7b930214d7a03213f5b9e6efae3318ee3b2dce24b36aae".replace(" ", "")
)
i = m.find(sig)
print("bundle mark at", hex(i))
if i < 0:
    sys.exit("no bundle mark")
p = struct.unpack_from("<q", m, i - 8)[0]
print("header at", hex(p))


def s():
    global p
    n = k = 0
    while True:
        b = m[p]
        p += 1
        n |= (b & 127) << k
        k += 7
        if not b & 128:
            break
    t = m[p:p + n].decode()
    p += n
    return t


major, minor, count = struct.unpack_from("<IIi", m, p)
p += 12
bid = s()
print("bundle version", major, minor, "files", count, "id", bid)
if major >= 2:
    print("deps/runtimeconfig/flags", struct.unpack_from("<qqqqQ", m, p))
    p += 40
rows = []
for _ in range(count):
    if major >= 6:
        off, size, comp = struct.unpack_from("<qqq", m, p)
        p += 24
    else:
        off, size = struct.unpack_from("<qq", m, p)
        comp = 0
        p += 16
    t = m[p]
    p += 1
    rows.append((off, size, comp, t, s()))
own = [
    r
    for r in rows
    if not r[4].startswith(
        (
            "System.", "Microsoft.", "api-ms", "Presentation", "WindowsBase", "UIAutomation",
            "mscor", "netstandard", "ReachFramework", "WindowsFormsIntegration", "DirectWrite",
            "Accessibility"
        )
    )
    and not r[4].endswith(".resources.dll")
]
for r in own:
    print(r)
for off, size, comp, t, name in rows:
    q = out / name.replace("\\", "/")
    assert out.resolve() in q.resolve().parents
    q.parent.mkdir(parents=True, exist_ok=True)
    assert comp == 0
    q.write_bytes(m[off:off + size])
print("written", len(rows))
for r in rows:
    if r[4].endswith("runtimeconfig.json"):
        print(m[r[0]:r[0] + r[1]].decode())
