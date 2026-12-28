"""The tables behind our code: what the buttons do in mouse mode, how fast the cursor moves, and the
colours of the original light patterns (the speed ring goes on with them on the right side).
"""

import math

from symbols import SYMBOLS

NOTHING, KEY, MEDIA, MOUSE_BUTTON = range(4)
WIN, CTRL_WIN = 8, 9  # bits: 1 Ctrl, 2 Shift, 4 Alt, 8 Windows

# Mouse mode: button bit -> (kind, modifiers, code)
MOUSE_JOBS = {
    13: (MOUSE_BUTTON, 0, 1),  # A: left button
    15: (MOUSE_BUTTON, 0, 1),  # RT: left button
    4: (MOUSE_BUTTON, 0, 2),  # X: right button
    14: (MOUSE_BUTTON, 0, 2),  # LT: right button
    1: (MOUSE_BUTTON, 0, 4),  # press on the left stick: middle button
    12: (KEY, 0, 0x29),  # B: Esc
    5: (KEY, CTRL_WIN, 0x12),  # Y: Windows + Ctrl + O, the keyboard on the screen
    9: (KEY, 0, 0x52),  # D-pad: arrow keys
    8: (KEY, 0, 0x51),
    7: (KEY, 0, 0x50),
    6: (KEY, 0, 0x4F),
    0: (KEY, WIN, 0),  # +: Windows key
    3: (KEY, WIN, 0x2B),  # -: Windows + Tab, all windows
    21: (MEDIA, 0, 0x224),  # L4: back
    30: (MEDIA, 0, 0x225),  # R4: forward
    # LB and RB change the speed. Press on the right stick, PR and PL do nothing.
    # All five are listed because the game must not see them either.
    10: (NOTHING, 0, 0),
    11: (NOTHING, 0, 0),
    2: (NOTHING, 0, 0),
    25: (NOTHING, 0, 0),
    26: (NOTHING, 0, 0),
}
TRIGGER_LOCKS = 3 << 19  # the two switches beside the triggers: also hidden from the game

# Cursor steps for one second with the stick all the way: one speed for each of the 12 lamps of a
# ring. The sixth is the normal one, each next one is 20 % faster.
SPEEDS = [round(1400 * 1.2 ** (i - 5)) for i in range(12)]
WHEEL = 10  # wheel steps for one second, all the way

# The light colours of the original (edition 1), as the second chip has them:
# tracing 5 x (spot, rest), rotating 5 x (first, second), one colour x 5
COLOURS = [
    0x130019, 0x042728, 0x681F00, 0x000000, 0x041F00, 0x3A0015, 0x270F00, 0x111B29, 0x330000,
    0x01183A,
    0x663100, 0x660000, 0x780000, 0x000040, 0x0B4D00, 0x4D001D, 0x3D054D, 0x394C4D, 0x7D2600,
    0x000000,
    0x3F1900, 0x094000, 0x1C0A34, 0x011A3D, 0x2D170D,
]

# The stick counts squared: (1023 - DEAD)^2 / 16 is the most that ms_stick in mouse.s can give.
FULL = (1023 - SYMBOLS["DEAD"]) ** 2 // 16
TIME = 1.048576  # time counts in 2^20 millionths of a second
GAINS = [round(speed * 16 * TIME * 4096 / FULL) for speed in SPEEDS]
assert GAINS[-1] < 1 << 16 and GAINS[-1] * 461 // 256 * FULL < 1 << 31, "too fast for 32 bits"

TABLE_SYMBOLS = dict(
    MMAP=sum(1 << bit for bit in MOUSE_JOBS),
    MHIDE=sum(1 << bit for bit in MOUSE_JOBS) | TRIGGER_LOCKS,
    WGAIN=round(WHEEL * 4096 * TIME * 4096 / FULL),
)


def _bytes(label, values):
    return f"{label}:\n    .byte " + ", ".join(map(str, values)) + "\n"


def tables():
    """The tables as source text for the assembler."""
    tangents = [round(math.tan(math.radians(degree)) * 32768) for degree in range(1, 46)]
    jobs = [MOUSE_JOBS.get(bit, (NOTHING, 0, 0)) for bit in range(32)]
    return "".join((
        "    .pool\n",
        _bytes("tangents", [x for t in tangents for x in (t & 255, t >> 8)]),
        _bytes("colours", [x for c in COLOURS for x in (c >> 16, c >> 8 & 255, c & 255)]),
        "    .pool\n",
        _bytes("ms_jobs", [x for k, m, c in jobs for x in (k, m, c & 255, c >> 8)]),
        _bytes("ms_speed", [x for gain in GAINS for x in (gain & 255, gain >> 8)]),
    ))
