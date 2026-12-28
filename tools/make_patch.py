#!/usr/bin/env python3
"""Compares a changed program with the original and writes only the changed bytes in a patch file.

    make_patch.py <original> <changed program> <patch file>
        --title "..." --device "..." --version "..."

The patch holds no byte of the original: a run of changed bytes only bridges a gap where the
original is empty (0x00 or 0xFF).
"""

import argparse
import hashlib
import json
import pathlib

sha = lambda b: hashlib.sha256(b).hexdigest()
START, GAP, LINE = 0x5000, 8, 64  # both programs start at flash 0x5000


def changes(stock, new):
    base = stock + b"\xff" * (len(new) - len(stock))
    runs = []
    for i in (i for i in range(len(new)) if new[i] != base[i]):
        gap = base[runs[-1][1]:i] if runs else None
        if runs and len(gap) <= GAP and not gap.strip(b"\0\xff"):
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1])
    return [
        dict(at=f"{START + a:#07x}", hex=[new[k:min(k + LINE, b)].hex() for k in range(a, b, LINE)])
        for a, b in runs
    ]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("stock")
    ap.add_argument("new")
    ap.add_argument("out")
    ap.add_argument("--title", required=True)
    ap.add_argument("--device", required=True)
    ap.add_argument("--version", required=True)
    o = ap.parse_args()
    stock, new = pathlib.Path(o.stock).read_bytes(), pathlib.Path(o.new).read_bytes()
    doc = dict(
        format="ringpad-patch-v1", title=o.title, device=o.device, base_version=o.version,
        base_size=len(stock), base_sha256=sha(stock), result_size=len(new), result_sha256=sha(new),
        changes=changes(stock, new)
    )
    pathlib.Path(o.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(o.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(
        f"{o.out}: {len(doc['changes'])} places, "
        f"{sum(len(h) // 2 for c in doc['changes'] for h in c['hex'])} bytes"
    )
