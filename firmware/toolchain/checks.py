"""Checks for a finished build. The disassembler was written without the assembler, so what it reads
back must be exactly our source.
"""

import pathlib
import re
import struct
import tempfile

import tc32

FLASH_SIZE = 0x80000
START = 0x5000  # where both programs lie in the flash memory


def flash_of(program):
    flash = bytearray(b"\xff" * FLASH_SIZE)
    flash[START:START + len(program)] = program
    return bytes(flash)


def image_of(program):
    """A program as the disassembler wants it."""
    image = tc32.Image.__new__(tc32.Image)
    image.flash = flash_of(program)
    image.app = START
    image.ram_size = struct.unpack_from("<H", program, 0x0C)[0] * 16
    return image


def check_labels(text, symbols):
    names = re.findall(r"(?m)^\s*(\w+):", text)
    twice = {name for name in names if names.count(name) > 1}
    assert not twice, f"a label is used twice: {twice}"
    both = set(names) & set(symbols)
    assert not both, f"a label has the name of a constant: {both}"


def plain(text):
    """Every number written the same way."""
    return re.sub(r"#(0x[0-9a-f]+|\d+)", lambda m: "#" + str(int(m[1], 0)), text)


def spelled(text, asm):
    """A line of our source in the disassembler's spelling."""
    text = re.sub(r"\s+", " ", text)
    m = re.match(r"ldr (r\d), ?=(.+)", text)
    if m:
        return f"ldr {m[1]}, ={asm.val(m[2]) & 0xFFFFFFFF:#x}"
    m = re.match(r"(b\w*) (\w+)$", text)
    if m and m[1] != "bx":
        return f"{m[1]} {asm.val(m[2]):#x}"
    text = re.sub(r"\[(r\d|sp)\]", r"[\1, #0]", text)
    return re.sub(r"#(\w+)", lambda k: "#" + str(asm.val(k[1])), text)


def differences(program, asm):
    """Instructions that read back differently: (address, our source, what is there)."""
    image = image_of(program)
    wrong = []
    for address, text in asm.listing:
        found = tc32.dis(image, address)[0]
        if plain(spelled(text, asm)) != plain(found):
            wrong.append((hex(address), text, found))
    return wrong


def _kind(text):
    text = re.sub(r"\{.*\}", "{}", text)
    text = re.sub(r"\br\d\b", "r", text)
    return re.sub(r"#\S+|=\S+|0x\w+", "N", text).replace("Nx", "N")


def unknown_kinds(original, program, asm):
    """Kinds of instructions in our code that the original's compiler never used."""
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "original.bin"
        path.write_bytes(flash_of(original))
        code = tc32.analyse(str(path))[1]
    known = {_kind(entry[0]) for entry in code.values()}
    image = image_of(program)
    return sorted({_kind(tc32.dis(image, address)[0]) for address, _ in asm.listing} - known)


def changed_places(original, program):
    """(first and last changed byte of each place, the 4 KB sectors they lie in), as text."""
    original = original + b"\xff" * (len(program) - len(original))
    changed = [START + i for i in range(len(program)) if program[i] != original[i]]
    places = []
    for address in changed:
        if places and address - places[-1][1] <= 16:
            places[-1][1] = address
        else:
            places.append([address, address])
    sectors = sorted({address & ~0xFFF for address in changed})
    return [f"{a:#x}-{b:#x}" for a, b in places], [f"{sector:#x}" for sector in sectors]
