"""Where the tests find the simulator, the tools and the programs to test."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "firmware"
DONGLE = FIRMWARE / "dongle"
BACKUPS = ROOT / "backups"
BUILD = ROOT / "build"

for _folder in (FIRMWARE / "toolchain", FIRMWARE / "simulator", ROOT / "tools"):
    if str(_folder) not in sys.path:
        sys.path.insert(1, str(_folder))


def old_version(version):
    """The program of an older version, made by build_all.py --history."""
    return str(BUILD / f"ringpad-controller-{version}.bin")
