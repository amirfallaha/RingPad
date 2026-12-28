#!/usr/bin/env python3
"""Makes the RingPad program out of YOUR OWN copy of the original and a patch file.

    make_image.py <patch file> <original> <result> [--save-stock <file>]

<original> can be a backup of the whole memory, or only the original program. Any other version of
the original is refused, and nothing is written unless the result is exactly the program that was
tested. Works only on files, it opens no device. The whole commands are in docs/controller.md and
docs/dongle.md.
"""

import argparse
import hashlib
import json
import pathlib
import sys

sha = lambda b: hashlib.sha256(b).hexdigest()
START = 0x5000  # both programs start at flash 0x5000


def find_stock(data, patch):
    n = patch["base_size"]
    # the program itself, a backup of the whole memory, 8BitDo's update file (28 bytes in front)
    for at in (0, START, 28):
        if sha(data[at:at + n]) == patch["base_sha256"]:
            return data[at:at + n]
    raise ValueError(
        f"the original program of the {patch['device']}, version {patch['base_version']}, is not "
        f"in this file (another version, or already changed)"
    )


def apply(stock, patch):
    if patch.get("format") != "ringpad-patch-v1":
        raise ValueError("not a patch file of this project")
    if sha(stock) != patch["base_sha256"]:
        raise ValueError("wrong original")
    new = bytearray(stock) + b"\xff" * (patch["result_size"] - len(stock))
    for c in patch["changes"]:
        at, b = int(c["at"], 16) - START, bytes.fromhex("".join(c["hex"]))
        if at < 0 or at + len(b) > len(new):
            raise ValueError("a change is outside the program")
        new[at:at + len(b)] = b
    if sha(new) != patch["result_sha256"]:
        raise ValueError("the result is not the tested program: nothing was written")
    return bytes(new)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("patch")
    ap.add_argument("original")
    ap.add_argument("out")
    ap.add_argument(
        "--save-stock",
        help="also keep the original program as a file of its own (needed for going back)",
    )
    o = ap.parse_args()
    try:
        patch = json.loads(pathlib.Path(o.patch).read_text(encoding="utf-8"))
        stock = find_stock(pathlib.Path(o.original).read_bytes(), patch)
        new = apply(stock, patch)
    except (ValueError, KeyError, OSError) as e:
        sys.exit(f"STOPPED: {e}")
    if o.save_stock:
        q = pathlib.Path(o.save_stock)
        if q.exists() and q.read_bytes() != stock:
            sys.exit(f"STOPPED: {q} exists and is something else")
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(stock)
        print("original:", q, sha(stock))
    pathlib.Path(o.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(o.out).write_bytes(new)
    print(f"{patch['title']}: {o.out} {sha(new)}")
