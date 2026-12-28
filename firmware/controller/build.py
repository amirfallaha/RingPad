#!/usr/bin/env python3
"""Builds the RingPad program for the controller out of the original program and our source.

    build.py <original program> <output file>

Works only on files, it opens no device. Only the part of the main chip changes; the program of the
second chip (the lights) stays as it is. Usually started by firmware/build_all.py.
"""

import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "firmware" / "toolchain"), str(ROOT / "tools")]

import tc32
from checks import changed_places, check_labels, differences, image_of, plain, unknown_kinds
from symbols import CODE, K, SYMBOLS
from tables import TABLE_SYMBOLS, tables
from tcasm import Asm
from u2w_boot import validate_and_fix_image

PARTS = ("lights.s", "buttons.s", "battery.s", "pc_keys.s", "mouse.s", "speed_ring.s")

RAM_CODE = 0x5040  # the first bytes of the program run from the RAM: their address = their place
CODE_END = 0xD000  # where the empty area ends
STACK_TOP = 0xD4  # place of the start value of the main stack

# Where our routines are called from: address, routine, the original instructions that it replaces
# (each routine does their work too).
CALLS = [
    # the main loop
    (0x0D99C, "loop_hook", ["bl 0x7b0"]),
    (0x0D92E, "init_hook", ["bl 0xe8a4"]),
    # messages to the second chip, which draws the lights
    (0x0DBDA, "profile_hook", ["mov r0, #0x10", "mov r2, #0xa4"]),
    (0x0FD8E, "tx_hook", ["mov r3, r0", "mov r2, r1"]),
    (0x007D4, "status_slot", ["bl 0xda74"]),
    # the buttons, every millisecond
    (0x00688, "keys_hook", ["ldr r3, =0x845fbc", "ldr r2, [r3, #0x0]"]),
    # battery and charger, once a second
    (0x0DFFE, "pct_tick", ["bl 0xdf24"]),
    (0x0DF26, "pct_get", ["ldr r3, =0x845f9c", "ldr r0, [r3, #0x0]"]),
    (0x0E00C, "charge_hook", ["bl 0xde34"]),
    (0x0DE80, "done_hook", ["bl 0xdd5c"]),
    (0x0FC5E, "off_hook", ["mov r0, #0x1d", "mov r1, #0x0"]),
    # questions of the PC and messages of the dongle
    (0x11400, "theme_hook", ["ldrb r3, [r5, #0x0]", "strb r3, [r4, #0x11]"]),
    (0x11E5A, "cmd_hook", ["bl 0x1190c"]),
    (0x11980, "info_hook", ["bl 0xfce0"]),
    (0x00CD0, "rx_hook", ["ldrb r2, [r4, #0x1]", "ldr r3, =0x846189"]),
]

# Single instructions that change: address, original, new
REPLACED = [
    # The original waits without end until the PC has taken the last keyboard report. If the PC never
    # asks for it, the controller would hang.
    (0x10F82, "bne 0x10f7e", "mov r0, #0"),
    # The rest of the original routine behind pct_get.
    (0x0DF2A, None, "pop {r4, r5, pc}"),
]

# The first 4 KB are written last. Two filler bytes in them (behind an endless loop: never run, never
# read) differ in every version, so the checksum is right only when every part is in place.
FILLER, FILLER_ORIGINAL, FILLER_VERSION = 0xC4, bytes.fromhex("fe87c046"), 0xCF


def source():
    texts = [(HERE / name).read_text(encoding="utf-8") for name in PARTS]
    return "\n".join(texts + [tables()])


def halfwords(values):
    return b"".join(struct.pack("<H", value) for value in values)


def build(original):
    """The original program (0x23800 bytes) -> (the new program, the assembler with its labels)."""
    symbols = {**SYMBOLS, **TABLE_SYMBOLS}
    text = source()
    check_labels(text, symbols)
    asm = Asm(CODE, symbols)
    code = asm.source(text)
    assert asm.end < CODE_END, "our code is too long"
    assert asm.labels["ms_jobs"] % 4 == 0

    new = bytearray(original)
    before = image_of(original)

    def place(address):
        return address if address < RAM_CODE else address - 0x5000

    def put(address, data):
        new[place(address):place(address) + len(data)] = data

    start = place(CODE)
    assert not any(new[start:start + len(code) + 64]), "the area for our code is not empty"
    put(CODE, code)

    for address, routine, expected in CALLS:
        found = []
        at = address
        while at < address + 4:
            instruction, length = tc32.dis(before, at)[:2]
            found.append(plain(instruction))
            at += length
        assert found == list(map(plain, expected)), f"unexpected original at {address:#x}: {found}"
        put(address, halfwords(Asm(address, asm.labels).one(f"bl {routine}", address, {})))

    for address, expected, instruction in REPLACED:
        assert expected in (None, tc32.dis(before, address)[0]), f"unexpected at {address:#x}"
        put(address, halfwords(Asm(address, symbols).one(instruction, address, {})))

    # The main stack starts below our memory.
    assert new[STACK_TOP:STACK_TOP + 4] == struct.pack("<I", 0x848000)
    new[STACK_TOP:STACK_TOP + 4] = struct.pack("<I", K)

    assert new[FILLER:FILLER + 4] == FILLER_ORIGINAL
    new[FILLER + 2] = FILLER_VERSION

    return bytes(validate_and_fix_image(new, bytes(original), fix_sums=True)), asm


def main():
    original = pathlib.Path(sys.argv[1]).read_bytes()
    new, asm = build(original)
    pathlib.Path(sys.argv[2]).write_bytes(new)

    print("read back differently:", differences(new, asm)[:8] or "none", "of", len(asm.listing))
    print("instructions the original never uses:", unknown_kinds(original, new, asm) or "none")
    print("our code:", asm.end - CODE, "bytes")
    places, sectors = changed_places(original, new)
    print("changed places:", places)
    print("sectors to write:", sectors)
    main_chip = struct.unpack_from("<I", original, 0x18)[0] + 4
    print("second chip's program untouched:", new[main_chip:] == original[main_chip:])


if __name__ == "__main__":
    main()
