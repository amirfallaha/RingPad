#!/usr/bin/env python3
"""Builds the RingPad program for the dongle out of the original program and pc_keys.s.

    build.py <original program> <output file>

Works only on files, it opens no device. The start, the main loop and everything for the PC stay as
they are. Only two calls differ, and both are used only when a controller has sent a whole message.
Usually started by firmware/build_all.py.
"""

import pathlib
import struct
import sys
import zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "toolchain")]

import tc32
from checks import changed_places, check_labels, differences, image_of
from tcasm import Asm

START = 0x5000  # where the program lies in the flash memory
CODE = 0xF000  # our code: empty flash memory behind the program
D = 0x843C00  # our memory: above everything the original uses

SYMBOLS = dict(
    # our memory
    D=D, dmagic=0, dheard=4, dput=8, dtaken=9, dseq=10, dready=11, cmb=12, cmed=14, ckb=16, ckb2=20,
    dqueue=24, dzero=184, dany=204, DSIZE=208,
    MAGIC=0x3950434B, MARK10=0x4D4B4339, SIGN=0x39, T_SILENT=8000000,
    # the original program
    INBOX=0x843A44, ANSWER=0x8436E4, CLK=0x800740, EP=0x800110, MODE=0x84307C, HIDUP=0x8433EE,
    ASLEEP=0x84322A, stock_question=0x1808, stock_usb=0x1B78, RAMCALL=0x841CC2, RAMWAIT=0x841966,
)

LENGTH, SUMMED = 0x9E00, 0x9D74  # the original v1.06, and how much of it the checksums cover

# Calls that go to our code: address, routine, original
CALLS = [
    (0x154E, "d_first", "bl 0x1808"),  # the main loop
    (0x119E, "d_take", "bl 0x1808"),  # the radio interrupt
]

# What d_first changes later in the copy of the program that is in the RAM: address, original
IN_RAM = [(0x1CC2, "bl 0x1b78"), (0x1966, "bne 0x1962")]


def halfwords(values):
    return b"".join(struct.pack("<H", value) for value in values)


def checksums(program):
    data = program[:SUMMED - 4]
    return zlib.crc32(data) ^ 0xFFFFFFFF, sum(data) & 0xFFFFFFFF


def build(original):
    """The original program (0x9E00 bytes) -> (the new one, which is longer, and the assembler)."""
    assert len(original) == LENGTH and original[8:12] == b"KNLT"
    assert struct.unpack_from("<I", original, 0x18)[0] == SUMMED
    assert struct.unpack_from("<II", original, SUMMED - 4) == checksums(original), "damaged original"
    before = image_of(original)
    for address, _, expected in CALLS:
        assert tc32.dis(before, address)[0] == expected, f"unexpected original at {address:#x}"
    for address, expected in IN_RAM:
        assert tc32.dis(before, address)[0] == expected, f"unexpected original at {address:#x}"

    text = (HERE / "pc_keys.s").read_text(encoding="utf-8")
    check_labels(text, SYMBOLS)

    # Our code writes two instructions into the RAM. The first of them calls d_usb, whose address is
    # only known after assembling: so once with place holders, then once more.
    dry = Asm(CODE, {**SYMBOLS, "CALL1": 0x12345671, "CALL2": 0x12345672, "NOWAIT": 0x12345673})
    dry.source(text)
    call = Asm(0x1CC2, dry.labels).one("bl d_usb", 0x1CC2, {})
    no_wait = Asm(0x1966, {}).one("mov r0, #0", 0x1966, {})
    asm = Asm(CODE, {**SYMBOLS, "CALL1": call[0], "CALL2": call[1], "NOWAIT": no_wait[0]})
    code = asm.source(text)
    assert asm.labels == dry.labels and asm.end < 0x10000

    new = bytearray(original) + b"\xff" * (CODE - START - len(original))
    for address, routine, _ in CALLS:
        new[address:address + 4] = halfwords(Asm(address, asm.labels).one(f"bl {routine}", address, {}))
    struct.pack_into("<II", new, SUMMED - 4, *checksums(new))
    return bytes(new + code), asm


def main():
    original = pathlib.Path(sys.argv[1]).read_bytes()
    new, asm = build(original)
    pathlib.Path(sys.argv[2]).write_bytes(new)

    print("read back differently:", differences(new, asm)[:8] or "none", "of", len(asm.listing))
    print("our code:", asm.end - CODE, "bytes")
    places, sectors = changed_places(original, new)
    print("changed places:", places)
    print("sectors to write:", sectors)
    print("first 4 KB untouched:", new[:0x1000] == original[:0x1000])


if __name__ == "__main__":
    main()
