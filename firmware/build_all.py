#!/usr/bin/env python3
"""Builds the programs for the controller and the dongle and compares them with the published ones.

    build_all.py            the two programs of this version
    build_all.py --history  also the older versions, which the tests compare with

Needs the original programs of your own devices, see docs/building.md:

    backups/controller-stock.bin
    backups/dongle-stock.bin

The results go to the folder build. Works only on files, it opens no device.
"""

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
BACKUPS, BUILD, PATCHES = ROOT / "backups", ROOT / "build", ROOT / "patches"

# name -> (build script, original program)
CURRENT = {
    "ringpad-controller-v12": (HERE / "controller" / "build.py", "controller-stock.bin"),
    "ringpad-dongle": (HERE / "dongle" / "build.py", "dongle-stock.bin"),
}
HISTORY = ("v8", "v9", "v10", "v11")


def run(*command):
    command = [sys.executable, "-B", *map(str, command)]
    return subprocess.run(command, capture_output=True, text=True)


def build_current(name, script, original):
    """Builds from the source. The patch file says what the result has to be."""
    out = BUILD / f"{name}.bin"
    result = run(script, BACKUPS / original, out)
    if result.returncode:
        print(f"{name}: failed\n{result.stderr[-1500:]}")
        return False
    want = json.loads((PATCHES / f"{name}.patch.json").read_text(encoding="utf-8"))["result_sha256"]
    same = hashlib.sha256(out.read_bytes()).hexdigest() == want
    print(f"{name}: {'same as the published program' if same else 'DIFFERENT from the patch file'}")
    return same


def build_old(version):
    """Older versions are kept as patch files. make_image.py checks the result by itself."""
    name = f"ringpad-controller-{version}"
    patch = HERE / "history" / f"{name}.patch.json"
    result = run(
        ROOT / "tools" / "make_image.py", patch, BACKUPS / "controller-stock.bin", BUILD / f"{name}.bin"
    )
    print(f"{name}: {'made' if not result.returncode else 'failed: ' + result.stderr[-1500:]}")
    return not result.returncode


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--history", action="store_true", help="also make the older versions")
    options = parser.parse_args()

    BUILD.mkdir(exist_ok=True)
    good = [build_current(name, *entry) for name, entry in CURRENT.items()]
    if options.history:
        good += [build_old(version) for version in HISTORY]
    sys.exit(0 if all(good) else 1)


if __name__ == "__main__":
    main()
