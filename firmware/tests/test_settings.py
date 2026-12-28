"""The settings pages, the combinations, the reminder and the vibration at the limits.

usage: test_settings.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import itertools
import pathlib

import locations
import main_chip
import controller_sim
from controller_sim import *

LIMIT = (25, 25, 20)  # the company's own vibration at its limits, measured in its own code
vlog = []  # every vibration that is asked for: controller, time, strength left, right, length


def _vib(m, pc):
    vlog.append((m.pad, m.pad.ms, tuple(m.r[i] & 255 for i in range(3))))
    m.r[13] -= 8
    m.st(m.r[13], m.r[4], 4)
    m.st(m.r[13] + 4, m.r[14], 4)
    return 0x12222


controller_sim.HOOKS[0x12220] = _vib


def felt(p, since=0):
    return [(ms, v == LIMIT) for q, ms, v in vlog if q is p and ms >= since and v != (0, 0, 0)]


dump, img, group, STOCK = sys.argv[1:5]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
fails = []
n = 0
lows = []
SPECIAL = STAR | SQUARE | HOME | PAIR | PROF
ON, OFF = "o" * 12 + " " + "R" * 12, "G" * 12 + " " + "o" * 12  # page 2 of version 11: a switch
ALLR, ALLG, DARK = " ".join(["R" * 12] * 2), " ".join(["G" * 12] * 2), " ".join(["." * 12] * 2)
FREE = (0x7FFF7FFF, 0x7FFF7FFF)


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", text)


def gauge(p, colour=None):
    """The agreed picture: exact colours of all 24 lamps."""
    c = colour or ("R" if p <= 20 else "Y" if p <= 50 else "G")
    a, b = {
        "R": ((100, 0, 0), (5, 7, 7)), "Y": ((100, 55, 0), (4, 5, 7)), "G": ((0, 90, 0), (7, 5, 7))
    }[c]
    half_up = lambda q: int(q + .5)
    ring_ = lambda k: [a if (i - 6) % 12 < k else b for i in range(12)]
    return (
        [a] * 24
        if p >= 100
        else ring_(min(11, max(1, half_up(p * 12 / 100)))) + ring_(half_up(p % 10 * 12 / 10))
    )


def seen(p):
    return [tuple(x) for x in p.s.frames[-1]]


def is_(p, v, colour=None):
    return seen(p) == gauge(v, colour)


def health(p, what):
    lows.append(p.m.minsp)
    ok(not p.m.lost, f"{what}: message collision {p.m.lost[:2]}")
    ok(not p.m.spi.bad, f"{what}: flash {p.m.spi.bad}")
    t = [ms for ms, c, _ in p.sentlog if c == 4]
    g = max([b - a for a, b in zip(t, t[1:])] or [0])
    ok(g <= 36 or p.real, f"{what}: status message late {g} ms")
    ok(
        all(0x2C000 <= a < 0x31000 for a, _ in p.m.spi.writes)
        and all(0x2C000 <= a < 0x31000 for a in p.m.spi.erases),
        f"{what}: writes outside our pages {p.m.spi.writes[:3]}",
    )


def probe(p, step=3):
    """What the game gets for every single button, pressed one after the other: shows whether turbo
    or a mapping was changed."""
    out = []
    for i in range(31):
        if SPECIAL >> i & 1:
            continue
        k = len(p.game)
        t = p.ms
        p.press((1 << i, 60), (0, 0))
        p.run(60, step)
        out.append(tuple(g[1:] for g in p.game[k:]))
    return out


def chord(p, order, gaps, hold=120, up=None, step=1):
    b = 0
    for x, g in zip(order, gaps):
        b |= x
        p.buttons = b
        p.run(g, step)
    p.run(hold, step)
    for x, g in zip(up or order, gaps):
        b &= ~x
        p.buttons = b
        p.run(g, step)
    p.buttons = 0
    p.run(60, step)


def settings(p):
    p.press((BOTH | PAIR, 150))
    p.run(400)


def always(p):
    p.press((BOTH | L4 | R4, 150))
    p.run(400)


# every order of pressing the three / four buttons, with random small gaps
if name in ("KeysP", "KeysS", "KeysM"):
    four = name != "KeysS"
    keys = (
        (SQUARE, STAR, L4, R4)
        if name == "KeysP"
        else (SQUARE, STAR, 1 << 25, 1 << 26)
        if four
        else (SQUARE, STAR, PAIR)
    )
    orders = [o for i, o in enumerate(itertools.permutations(keys)) if not four or i % 4 == num]
    rnd = random.Random(num + 50)
    clean = probe(SimPad(dump, img, mode=4, pct=64))
    flag = 0x0A if name == "KeysM" else 0x10 if four else 0x11
    ok(sum(map(bool, clean)) >= 15, "the probe sees too few buttons")
    print("buttons the game sees:", sum(map(bool, clean)), "of", len(clean))
    for o in orders:
        for fast in (1, 0):
            p = SimPad(dump, img, mode=4, pct=64)
            p.m.ram[0x615F] = 0
            k = len(p.game)
            v = len(p.vib)
            for turn in (1, 0):  # on, then off with another order of letting go
                g = [rnd.randrange(1, 12) if fast else rnd.randrange(12, 90) for _ in o]
                chord(p, o, g, up=rnd.sample(o, len(o)), hold=rnd.randrange(60, 200))
                p.run(300)
                ok(
                    p.b(flag) == turn,
                    f"{[hex(x) for x in o]} {g}: state {p.b(flag)} instead of {turn}",
                )
                ok(len(p.vib) == v + 2 - turn, f"{g}: vibrations {len(p.vib) - v}")
            early = sum(
                {
                    x
                    for x in (L4, R4, PAIR)
                    if o.index(x if x in o else STAR) < max(o.index(SQUARE), o.index(STAR))
                }
            )
            got = {x for g in p.game[k:] for x in [g[1]] if x & (L4 | R4 | PAIR | STAR) & ~early}
            ok(not got, f"{[hex(x) for x in o]}: the game got {[hex(x) for x in got]}")
            ok(not p.notes, f"{o}: {p.notes}")
            w = probe(p)
            ok(
                w == clean,
                f"{[hex(x) for x in o]} {g}: buttons work differently afterwards: "
                f"{[(hex(1 << i), a, b) for i, (a, b) in enumerate(zip(w, clean)) if a != b][:2]}",
            )
            health(p, "keys")
elif name == "KeysHold":
    # the combinations held for a long time: no pairing, no profile erased, no calibration
    p = SimPad(dump, img, mode=4, pct=64)
    p.m.ram[0x615F] = 0
    for b in (PAIR, PROF, PROF | PAIR, 0xC09, 9, L4 | R4 | PROF):
        p.press((SQUARE, 30), (BOTH, 60), (BOTH | b, 9500))
        p.run(300)
        ok(not p.notes, f"held with {b:#x}: {p.notes}")
        ok(not [c for _, c, _ in p.sentlog if c in (0xA, 0xC)], "calibration started")
        if p.b(0x11):
            settings(p)
        if p.b(0x10):
            always(p)
    # one of them held on after the combination: still nothing, until it is let go
    for b in (PAIR, PROF, BTN, L4):
        k = len(p.game)
        p.press((BOTH, 100), (BOTH | b, 100), (b, 9000))
        p.run(200)
        ok(not p.notes, f"{b:#x} kept after the combination: {p.notes}")
        ok(all(not g[1] & b for g in p.game[k:]), f"{b:#x} reached the game")
        if p.b(0x11):
            settings(p)
        if p.b(0x10):
            always(p)
    q = SimPad(dump, STOCK, mode=4, pct=64)
    q.m.ram[0x615F] = 0
    q.press((BOTH | PAIR, 4000))
    print("the original with Square + Star + pairing held:", q.notes[:1])
    ok(q.notes, "the test must see the pairing of the original")
    p.press((PAIR, 4000))
    p.run(100)
    ok({x for _, x in p.notes} == {"pairing"}, f"pairing alone must still work: {p.notes}")
    p.notes.clear()
    p.press((PROF, 200))
    p.run(200)
    ok(
        [x for _, x in p.notes] == ["profile switched"],
        f"the profile button alone must still work: {p.notes}",
    )
    health(p, "hold")
elif name == "KeysGame":
    # a third button during Square + Star: not for the game, no turbo, no mapping;
    # normal play afterwards
    clean = probe(SimPad(dump, img, mode=4, pct=64))
    rnd = random.Random(1)
    for x in [i for i in range(31) if not SPECIAL >> i & 1][num::4]:
        b = 1 << x
        p = SimPad(dump, img, mode=4, pct=64)
        for pre in ((SQUARE,), (STAR,), ()):
            for lead in (4, 40, 200):
                for h in pre:
                    p.buttons = h
                    p.run(lead, 1)
                k = len(p.game)
                p.buttons = BOTH
                p.run(lead, 1)
                p.buttons = BOTH | b
                p.run(200, 1)
                ok(is_(p, 64) if lead > 100 else 1, "percentage must stay")
                p.buttons = rnd.choice((SQUARE, STAR)) | b
                p.run(100, 1)
                p.buttons = b
                p.run(100, 1)
                p.buttons = 0
                p.run(80, 1)
                ok(
                    all(not g[1] & b for g in p.game[k:]),
                    f"button {x} reached the game: {p.game[k:][:3]}",
                )
        w = probe(p)
        ok(
            w == clean,
            f"button {x}: buttons work differently afterwards "
            f"{[(i, a, c) for i, (a, c) in enumerate(zip(w, clean)) if a != c][:2]}",
        )
        ok(p.b(0x11) == p.b(0x10) == 0 and not p.notes, "nothing else may happen")
        health(p, "game")
elif name == "KeysMap":
    # Square alone + button (mapping) and Star alone + button (turbo) must work as in the original
    for first in (SQUARE, STAR):
        for x in (5, 1, 10, 21, 30, 25)[num::3]:
            for lead in (1, 60, 300):
                r = []
                for image in (STOCK, img):
                    p = SimPad(dump, image, mode=4, pct=64)
                    p.run(60, 1)
                    p.press((0, 1))
                    p.buttons = first
                    p.run(lead, 1)
                    p.buttons = first | 1 << x
                    p.run(400, 1)
                    p.buttons = first
                    p.run(60, 1)
                    p.buttons = 0
                    p.run(100, 1)
                    k = len(p.game)
                    for y in (5, x):
                        p.buttons = 1 << y
                        p.run(400, 1)
                        p.buttons = 0
                        p.run(100, 1)
                    r.append(
                        (
                            [
                                tuple(g[0] for g in q) if i != x and x < 11 else bool(q)
                                for i, q in zip(
                                    [i for i in range(31) if not SPECIAL >> i & 1], probe(p)
                                )
                            ],
                            len(p.game) - k,
                            p.notes,
                            len([1 for _, c, _ in p.sentlog if c not in (4, 0x10, 5, 0x19)]),
                        )
                    )
                ok(
                    r[0][0] == r[1][0] and abs(r[0][1] - r[1][1]) <= 6 and r[0][2] == r[1][2],
                    f"{first:#x} + button {x}, {lead} ms apart: original {r[0][1:]} ours "
                    f"{r[1][1:]} same buttons {r[0][0] == r[1][0]}",
                )
                print(
                    f"{'Square' if first == SQUARE else 'Star'} + button {x}, {lead} ms: messages "
                    f"to the game while pressing both again: original {r[0][1]}, ours {r[1][1]}"
                )
elif name == "Set":
    mode = (2, 3, 4, 8)[num]
    p = SimPad(dump, img, mode=mode, pct=(64, 15)[num % 2])
    p.run(1000)
    saves = p.s.saves
    w0 = len(p.m.spi.writes)
    p.sticks = (0x10002000, 0xF000E000)
    p.trig = 0x80FF
    p.run(100)
    ok(p.game[-1][2:] == (0x10002000, 0xF000E000, 0x80FF), f"sticks in normal play {p.game[-1]}")
    settings(p)
    ok(p.b(0x11) == 1 and is_(p, 100, "G"), f"first page {p.look()}")
    ok(p.game[-1][1:] == (0,) + FREE + (0,), f"sticks and triggers must be neutral: {p.game[-1]}")
    k = len(p.game)
    for i in range(3):
        p.press((UP, 80))
        p.run(150)
        ok(p.setting() == (100, 3) and is_(p, 100, "G"), "stops at 100")
    for v in range(95, 45, -5):
        p.press((DOWN, 80))
        p.run(180)
        ok(p.setting()[0] == v and is_(p, v, "G"), f"{v}: {p.setting()} {p.look()}")
    for i in range(3):
        p.press((DOWN, 80))
        p.run(150)
        ok(p.setting() == (50, 3) and is_(p, 50, "G"), "stops at 50")
    p.press((UP, 400))
    p.run(150)
    ok(p.setting()[0] == 55, "one press of less than half a second = one step")
    p.press((UP, 80))
    p.run(180)
    always(p)
    ok(
        p.b(0x10) == 0 and p.b(0x11) == 1 and is_(p, 60, "G"),
        "the other combination does nothing here",
    )
    p.press((STAR, 100))
    p.run(200)
    p.press((STAR, 100), (STAR | UP, 100))
    p.run(200)
    ok(
        is_(p, 65, "G") and p.setting()[0] == 65,
        f"Star does nothing, up still counts {p.setting()}",
    )
    p.press((DOWN, 80))
    p.run(200)
    p.press((RIGHT, 80))
    p.run(200)
    ok(p.look() == ON and seen(p) == [(5, 7, 7)] * 12 + [(100, 0, 0)] * 12, f"page 2 {p.look()}")
    p.press((RIGHT, 80))
    p.run(200)
    fr = {ring(f) for f in p.run(6000)}
    ok(fr == {ALLR, DARK}, f"page 3 on: red breathing {fr}")
    p.press((DOWN, 80))
    p.run(200)
    ok(
        p.setting() == (60, 1) and {ring(f) for f in p.run(1500)} <= {DARK} and p.look() == DARK,
        f"page 3 off {p.setting()} {p.look()}",
    )
    p.press((DOWN, 80))
    p.run(1500)
    ok(p.setting() == (60, 3) and p.look() == ALLR, "page 3 on again")
    p.press((RIGHT, 80))
    p.run(200)
    ok(p.b(0x11) == 1 and is_(p, 60, "G"), "pages go round")
    p.press((LEFT, 80))
    p.run(100)
    ok(p.b(0x11) == 3, "backwards too")
    p.press((LEFT, 80))
    p.run(200)
    ok(p.b(0x11) == 2 and p.look() == ON, "page 2")
    p.press((UP, 80))
    p.run(200)
    ok(p.look() == OFF and p.setting() == (60, 2), "red light off = left ring green")
    p.press((RIGHT, 80))
    p.run(1500)
    ok(p.look() == DARK, "page 3 locked and dark")
    p.press((UP, 80))
    p.run(100)
    p.press((DOWN, 80))
    p.run(1500)
    ok(p.look() == DARK and p.setting() == (60, 2), f"locked {p.setting()}")
    ok(len(p.m.spi.writes) == w0, "nothing written before leaving")
    ok(
        all(g[1:] == (0,) + FREE + (0,) for g in p.game[k:]),
        f"the game got {[g for g in p.game[k:] if g[1:] != (0,) + FREE + (0,)][:2]}",
    )
    settings(p)
    p.run(1200)
    ok(
        p.b(0x11) == 0 and len(p.m.spi.writes) == w0 + 1 and p.mode == mode,
        f"left: {len(p.m.spi.writes) - w0} writes, mode {p.mode}",
    )
    f = felt(p)
    ok(
        len([1 for _, l in f if not l]) == 2 and len([1 for _, l in f if l]) == 3 + 3 + 2,
        f"vibrations {f}",
    )
    ok(p.game[-1][2:] == (0x10002000, 0xF000E000, 0x80FF), "sticks back")
    ok(
        p.s.saves - saves <= 2 and (p.s.saves == saves or mode != 8),
        f"light chip saved {p.s.saves - saves} times",
    )
    settings(p)
    ok(p.b(0x11) == 1 and is_(p, 60, "G"), "entry always at page 1")
    settings(p)
    ok(len(p.m.spi.writes) == w0 + 1, "nothing changed: nothing written")
    q = again(p, pct=15)
    ok(q.setting() == (60, 2), f"kept over power-off {q.setting()}")
    q.run(1500)
    fr = {ring(f) for f in q.run(2500)} or {q.look()}
    print("mode", mode, "at 15 % with the red light switched off:", sorted(fr)[:2])
    s = main_chip.Pad(dump, None, config=p.config)
    s.run(1500)
    ref = {ring(f) for f in s.run(2500)} or {DARK}
    ok(
        len(fr ^ ref) <= (4 if mode == 3 else 0),
        f"red off must look like the original: {sorted(fr)[:2]} {sorted(ref)[:2]}",
    )
    q.press((BOTH, 500))
    q.run(100)
    q.buttons = BOTH
    q.run(500)
    ok(is_(q, 15), "the percentage itself stays red")
    q.buttons = 0
    q.run(1000)
    health(p, "set")
    health(q, "set")
elif name == "Limit":  # what is new in version 10
    mode = (2, 3, 4, 8)[num]
    p = SimPad(dump, img, mode=mode, pct=64)
    settings(p)
    p.run(600)

    def hold(b, ms, watch=None):
        """Holds a button: [(ms after pressing, new percentage)], [(ms, limit vibration?)]."""
        t = p.ms
        v = p.setting()[0]
        got = []
        p.buttons = b
        while p.ms - t < ms:
            p.run(3)
            if p.setting()[0] != v:
                v = p.setting()[0]
                got.append((p.ms - t, v))
        p.buttons = 0
        f = [(x - t, l) for x, l in felt(p, t)]
        p.run(400)
        return got, f

    ok(p.setting()[0] == 100, "start")
    for b, at, name_ in ((UP, 100, "above 100"), (DOWN, 50, "below 50")):
        if b == DOWN:
            c, f = hold(DOWN, 3500)
            print("down held from 100:", c, "vibration:", f)
        if b == DOWN:
            ok(
                [v for _, v in c] == list(range(95, 45, -5))
                and c[0][0] <= 40
                and 450 <= c[1][0] - c[0][0] <= 560
                and all(180 <= y[0] - x[0] <= 240 for x, y in zip(c[1:], c[2:])),
                f"held down: {c}",
            )
            ok(f and all(l for _, l in f) and f[0][0] > c[-1][0], f"at 50 while held: {f} {c[-1]}")
        for ms in (40, 80, 200):
            c, f = hold(b, ms)
            ok(
                not c and [l for _, l in f] == [True] and f[0][0] <= 40,
                f"{name_}, one press of {ms} ms: {c} {f}",
            )
        c, f = hold(b, 3000)
        g = [y[0] - x[0] for x, y in zip(f, f[1:])]
        ok(
            not c and len(f) == 5 and all(l for _, l in f) and all(600 <= x <= 650 for x in g),
            f"{name_}, held 3 s: {c} {f}",
        )
        print(name_, "held for 3 s, vibrates at", [x for x, _ in f])
        ok(p.setting()[0] == at, "value")
    motor = p.vib[-1]
    ok(
        200 <= motor[1] - motor[0] <= 260,
        f"motor on for {motor[1] - motor[0]} ms (the company's: about 240)",
    )
    c, f = hold(UP, 3500)
    ok(
        [v for _, v in c] == list(range(55, 105, 5))
        and f
        and f[0][0] > c[-1][0]
        and all(l for _, l in f),
        f"held up {c} {f}",
    )
    c, f = hold(DOWN, 1000)
    ok(len(c) == 4 and not f, f"no vibration in between {c} {f}")
    p.buttons = DOWN
    p.run(300)
    p.buttons = DOWN | UP
    p.run(60)
    v = p.setting()[0]
    p.buttons = UP
    p.run(330)
    ok(p.setting()[0] == v, "changing the direction starts a new press")
    p.run(300)
    ok(p.setting()[0] == v + 5, f"{v} {p.setting()}")
    p.buttons = 0
    p.run(200)
    k = p.setting()
    t = p.ms
    p.buttons = UP
    p.run(200)
    p.buttons = UP | RIGHT
    p.run(1500)
    ok(
        p.b(0x11) == 2 and p.setting() == (k[0] + 5, 3),
        f"going to page 2 with up held changes nothing there: {p.setting()} page {p.b(0x11)}",
    )
    p.buttons = 0
    p.run(100)
    ok(not felt(p, t), "no vibration")
    c = p.setting()
    p.press((DOWN, 1500))
    p.run(100)
    ok(
        p.setting() == (c[0], 2) and not felt(p, t),
        f"page 2: held counts once, no vibration {p.setting()}",
    )
    p.press((RIGHT, 60))
    p.run(100)
    ok(p.b(0x11) == 3, "page 3")
    t = p.ms
    for b in (UP, DOWN):
        q = p.ms
        p.press((b, 1500))
        p.run(400)
        ok(
            [l for _, l in felt(p, q)] == [True] and p.setting()[1] == 2 and p.look() == DARK,
            f"page 3 while the red light is off: {felt(p, q)} {p.setting()}",
        )
    p.press((LEFT, 60))
    p.run(100)
    p.press((UP, 60))
    p.run(100)
    p.press((RIGHT, 60))
    p.run(100)
    t = p.ms
    p.press((UP, 60))
    p.run(100)
    p.press((UP, 60))
    p.run(100)
    p.press((DOWN, 60))
    p.run(100)
    ok(
        p.setting()[1] == 1 and not felt(p, t),
        f"page 3 while the red light is on: {p.setting()} {felt(p, t)}",
    )
    t = p.ms
    p.press((LEFT, 60), (0, 60), (LEFT, 60))
    p.run(100)
    p.buttons = UP
    p.run(100)
    v = p.setting()[0]
    p.buttons = UP | BOTH | PAIR
    p.run(300)
    p.buttons = UP
    p.run(1500)
    ok(
        p.b(0x11) == 0 and p.setting()[0] == v,
        f"left the settings with up held: {p.b(0x11)} {p.setting()} {v}",
    )
    p.buttons = 0
    p.run(300)
    q = again(p)
    ok(q.setting() == (v, 1), f"kept {q.setting()}")
    settings(p)
    v = p.setting()[0]
    p.buttons = UP
    p.run(200)
    p.buttons = 0
    p.run(100)
    ok(p.setting()[0] == min(100, v + 5), "in again")
    settings(p)
    health(p, "limit")
elif name == "SetFlags":  # page 2 / 3 in every combination at low battery and in every light mode
    for mode in ((2, 3, 4, 8)[num],):
        for f in (3, 1, 2, 0):
            p = SimPad(dump, img, mode=mode, pct=15)
            settings(p)
            p.press((RIGHT, 60))
            p.run(100)
            if f in (1, 0):
                p.press((RIGHT, 60))
                p.run(90)
                p.press((UP, 60))
                p.run(90)
                p.press((LEFT, 60))
                p.run(90)
            if f in (2, 0):
                p.press((UP, 60))
                p.run(90)
            settings(p)
            ok(p.setting()[1] == f, f"flags {p.setting()} instead of {f}")
            p.run(1500)
            fr = {ring(x) for x in p.run(6100)} or {p.look()}
            c = set("".join(fr)) - {" "}
            want = (
                {2: {"."}, 3: {"R", "."}, 4: {"R"}, 8: {"R", "."} if f == 3 else {"."}}[mode]
                if f & 1
                else None
            )
            if want:
                ok(c == want, f"mode {mode} flags {f}: {sorted(fr)[:3]}")
            else:
                s = main_chip.Pad(dump, None, config=p.config)
                s.run(1500)
                ref = {ring(x) for x in s.run(6100)} or {DARK}
                ok(
                    len(fr ^ ref) <= (4 if mode == 3 else 0),
                    f"mode {mode} flags {f}: not as the original {sorted(fr)[:2]} "
                    f"{sorted(ref)[:2]}",
                )
    print("all combinations of the two switches looked right" if not fails else "")
elif name == "SetSave":
    p = SimPad(dump, img, mode=4, pct=64)
    rnd = random.Random(2)
    p.press((STAR, 60), (STAR | DOWN, 300))
    p.run(200)
    light = ours(p)
    settings(p)
    for _ in range(4):
        p.press((DOWN, 60))
        p.run(90)
    settings(p)
    q = again(p)
    ok(
        q.setting() == (80, 3) and ours(q) == light,
        f"{q.setting()} light settings kept {ours(q) == light}",
    )
    q.press((STAR, 60), (STAR | UP, 100))
    q.run(200)
    q = again(q)
    ok(q.setting() == (80, 3) and ours(q) != light, "a light change keeps the settings")
    old = bytearray(b"\xff" * 0x8000)
    rec = bytearray(p.pages[0x4000:0x4020])
    rec[0x1C:] = b"\xff" * 4
    old[0x4000:0x4020] = rec
    q = SimPad(dump, img, mode=4, pages=bytes(old))
    ok(q.setting() == (100, 3) and ours(q) == light, f"a record of version 7: {q.setting()}")
    for how in ("home", "dock", "empty", "cable off"):  # leaving without the combination
        p = SimPad(dump, img, mode=2, real=True, mv=3900)
        settings(p)
        p.press((DOWN, 60))
        p.run(100)
        ok(not p.m.spi.writes, "not yet")
        if how == "home":
            p.press((HOME, 4000))
            ok(p.off, "Home held must switch off")
        elif how == "dock":
            p.dock = 1
            p.run(1500)
            ok(p.state == 2 and p.b(0x11) == 0, f"in the dock: state {p.state} page {p.b(0x11)}")
        elif how == "empty":
            p.mv = 3250
            p.run(34000)
            ok(p.off, "must switch off when empty")
        else:
            p.mv = 3900
            p.m.ram[0x6034] = 0
            p.run(200)
        q = again(p, dock=0, mv=3900, state=1)
        ok(q.setting() == (95, 3), f"{how}: {q.setting()}")
        ok(q.mode == 2 or how == "home" and q.mode == 2, f"{how}: light mode {q.mode}")
        health(p, how)
    keep = p.pages
    for c in range(0, 33):  # power lost while the settings are written
        x = bytearray(keep)
        x[0x4020:0x4020 + c] = (keep[0x4000:0x401C] + bytes((70, 1, 0xFF ^ 70, 0xFE)))[:c]
        q = SimPad(dump, img, mode=4, pages=bytes(x), settle=0)
        ok(q.setting() == ((70, 1) if c == 32 else (95, 3)), f"cut at {c}: {q.setting()}")
    for i in range(12):
        q = SimPad(dump, img, mode=4, pages=rnd.randbytes(0x8000), settle=0)
        ok(
            q.setting() == (100, 3) and q.rec == 1 and not q.m.ram[R + 0x15],
            f"random pages: {q.setting()} {q.rec}",
        )
        settings(q)
        ok(is_(q, 100, "G"), "works")
    p = SimPad(dump, img, mode=8, pct=64)
    w = p.m.spi
    for i in range(135):
        p.press((BOTH | PAIR, 90))
        p.run(130)
        p.press((DOWN if i // 5 % 2 == 0 else UP, 40))
        p.run(60)
        p.press((BOTH | PAIR, 90))
        p.run(130)
    a = p.setting()
    ok(
        len(w.writes) >= 100 and len(w.erases) == (len(w.writes) - 1) // 128,
        f"{len(w.writes)} writes, {len(w.erases)} erases",
    )
    q = again(p)
    ok(q.setting() == a, f"kept over a full page {q.setting()} {a}")
    print("writes", len(w.writes), "erases", len(w.erases))
    health(p, "save")
elif name == "Perm":
    mode = (2, 3, 4, 8)[num]
    p = SimPad(dump, img, mode=mode, pct=64)
    p.run(1500)
    before = {ring(f) for f in p.run(1500)} or {p.look()}
    s0 = p.s.saves
    v = len(p.vib)
    always(p)
    ok(p.b(0x10) == 1 and is_(p, 64) and len(p.vib) == v + 1, f"on {p.look()} {p.vib}")
    for v_ in (63, 50, 49, 21, 20, 8, 1, 100, 99):
        p.pct = v_
        p.run(250)
        ok(is_(p, v_), f"live {v_}: {p.look()}")
    k = len(p.game)
    p.sticks = (0x10002000, 0xF000E000)
    rnd = random.Random(3)
    for x in (5, 1, 9, 7, 21, 30, 10):
        p.press((1 << x, 60))
        p.run(60)
        ok(
            {ring(f) for f in p.s.frames[-1:]} == {ring(gauge(99))} and is_(p, 99),
            f"button {x} disturbs the picture",
        )
    ref = SimPad(dump, img, mode=mode, pct=99)
    ref.sticks = p.sticks
    j = len(ref.game)
    for x in (5, 1, 9, 7, 21, 30, 10):
        ref.press((1 << x, 60))
        ref.run(60)
    ok(
        [g[1:] for g in p.game[k:]] == [g[1:] for g in ref.game[j:]],
        "the game must get everything as always",
    )
    for t in (60, 90, 200):
        p.press((STAR, t))
        p.run(400)
        ok(is_(p, 99) and p.b(0x10), "a Star tap changes nothing")
    w = ours(p)
    p.press((STAR, 60), (STAR | UP, 500))
    p.run(300)
    p.press((STAR, 8200))
    p.run(300)
    ok(ours(p) == w and is_(p, 99), "Star + D-pad or a long Star changes nothing")
    p.press((BOTH, 600))
    p.run(300)
    ok(is_(p, 99) and p.b(0x10), "Square + Star alone keeps it")
    settings(p)
    ok(p.b(0x11) == 1 and is_(p, 100, "G"), "settings from here")
    settings(p)
    ok(is_(p, 99) and p.b(0x10), "and back")
    q = again(p)
    ok(q.b(0x10) == 0 and q.mode == mode, f"normal lights after power-on, mode {q.mode}")
    q.run(1500)
    fr = {ring(f) for f in q.run(1500)} or {q.look()}
    ok(
        len(fr ^ before) <= (4 if mode == 3 else 0),
        f"normal look {sorted(fr)[:2]} {sorted(before)[:2]}",
    )
    p.pct = 64
    v = len(p.vib)
    always(p)
    p.run(1500)
    fr = {ring(f) for f in p.run(1500)} or {p.look()}
    ok(
        p.b(0x10) == 0
        and p.mode == mode
        and len(p.vib) == v + 1
        and len(fr ^ before) <= (4 if mode == 3 else 0),
        f"off again: mode {p.mode} {sorted(fr)[:2]} {sorted(before)[:2]}",
    )
    print("light mode", mode, "| saves of the light chip:", p.s.saves - s0)
    ok(p.s.saves - s0 <= (2 if mode in (2, 3) else 2), "saves")
    health(p, "perm")
elif name == "Alert":  # reminder on the cable: mode num % 10; 0x: switched on, 1x: switched off
    mode = (2, 3, 4, 8)[num % 10]
    off = num // 10
    p = SimPad(dump, img, mode=mode, real=True, mv=3950, state=1)
    settings(p)
    for _ in range(4):
        p.press((DOWN, 60))
        p.run(90)
    settings(p)
    p.run(900)
    p.cable = 1
    p.m.ram[0x6034] = 0 if off else 1
    p.run(9000)
    before = {ring(f) for f in p.run(1500)} or {p.look()}
    mode0 = p.mode
    v = len(p.vib)
    s0 = p.s.saves
    ok(p.shown < 80, f"start {p.shown}")
    p.mv = 3990
    t0 = p.ms
    while len(p.vib) == v and p.ms - t0 < 40000:
        p.run(30)
    ok(p.shown >= 80, f"reminder at {p.shown}")
    p.run(1600)
    vib = p.vib[v:]
    ok(
        len(vib) == 3
        and all(180 <= b - a <= 260 for a, b in vib)
        and all(150 <= b[0] - a[1] <= 350 for a, b in zip(vib, vib[1:])),
        f"three vibrations: {vib}",
    )
    ok(p.look() == ALLG and seen(p) == [(0, 90, 0)] * 24, f"both rings green: {p.look()}")
    p.run(2500)
    ok(p.look() == ALLG, "still green after 4 s")
    p.run(1900)
    fr = {ring(f) for f in p.run(1500)} or {p.look()}
    ok(
        len(fr ^ before) <= (4 if mode == 3 else 0) and p.mode == mode0,
        f"afterwards {sorted(fr)[:2]} before {sorted(before)[:2]} mode {p.mode}",
    )
    ok(p.s.saves - s0 <= 2, f"saves {p.s.saves - s0}")
    print(
        "mode", mode, "switched off" if off else "on", "| vibrations", vib, "| shown at", p.shown,
        "| saves", p.s.saves - s0
    )
    k = len(p.vib)
    p.seconds(285)
    p.run(1500)
    ok(len(p.vib) == k, "too early again")
    p.seconds(12)
    p.run(2500)
    ok(
        len(p.vib) == k + 3 and p.look() == ALLG,
        f"again after 5 minutes: {len(p.vib) - k} {p.look()}",
    )
    p.run(5000)
    p.done = 1
    p.mv = 4200
    p.seconds(290)
    p.run(6500)
    k = len(p.vib)
    p.cable = 0
    p.done = 0
    p.m.ram[0x6034] = 1
    p.run(1000)
    p.seconds(900)
    p.run(1500)
    ok(len(p.vib) == k, "unplugged: silence")
    p.cable = 1
    p.run(9500)
    ok(len(p.vib) == k + 3, "plugged in again above the limit: reminder again")
    health(p, "alert")
elif name == "AlertNone":  # chosen 100: never anything
    p = SimPad(dump, img, mode=4, real=True, mv=4000, cable=num % 2, dock=1 - num % 2)
    p.seconds(100)
    p.run(1000)
    p.mv = 4200
    p.done = 1
    p.seconds(200)
    p.run(3000)
    p.seconds(700)
    p.run(3000)
    ok(p.shown == 100 and not p.vib and p.b(0x12) == 0, f"{p.shown} {p.vib}")
    print("chosen 100, charged:", p.shown, "vibrations", len(p.vib))
elif name == "Dock":
    mode = (2, 3, 4, 8)[num]
    p = SimPad(dump, img, mode=mode, real=True, mv=3950)
    settings(p)
    for _ in range(4):
        p.press((DOWN, 60))
        p.run(90)
    settings(p)
    p.run(900)
    before = {ring(f) for f in p.run(1500)} or {p.look()}
    p.dock = 1
    p.run(6000)
    ok(
        p.state == 2 and p.docklight == 100,
        f"in the dock: state {p.state}, its light {p.docklight}",
    )
    dark = p.look()
    v = len(p.vib)
    p.mv = 3990
    t0 = p.ms
    while len(p.vib) == v and p.ms - t0 < 40000:
        p.run(30)
    p.run(1600)
    ok(len(p.vib) - v == 3 and p.look() == ALLG, f"reminder in the dock: {p.vib[v:]} {p.look()}")
    p.run(4500)
    ok(p.docklight == 0, f"dock light {p.docklight}")
    p.run(1500)
    ok(p.look() == dark == DARK, f"rings dark again {p.look()} {dark}")
    k = len(p.vib)
    p.seconds(1500, mv=4100)
    p.run(3000)
    ok(len(p.vib) == k and p.docklight == 0 and p.look() == DARK, "in the dock only once")
    for ms in (90, 300, 500):
        p.dock = 0
        p.run(ms)
        p.dock = 1
        p.run(2500)
    p.seconds(400)
    p.run(2500)
    ok(
        len(p.vib) == k and p.docklight == 0,
        f"short dropouts of the dock line: {len(p.vib) - k} light {p.docklight}",
    )
    p.dock = 0
    p.run(5000)
    fr = {ring(f) for f in p.run(1500)} or {p.look()}
    ok(
        p.state == 1 and p.mode == mode and len(fr ^ before) <= (4 if mode == 3 else 0),
        f"taken out: state {p.state} mode {p.mode} {sorted(fr)[:2]} {sorted(before)[:2]}",
    )
    p.dock = 1
    p.run(15000)
    ok(
        len(p.vib) == k + 3 and p.docklight == 0,
        f"put back above the limit: {len(p.vib) - k} light {p.docklight}",
    )
    print("mode", mode, "dock: light out at the limit, one reminder each time it is put in")
    health(p, "dock")
elif name == "DockFull":  # chosen 100: the light goes out only when the charger itself has finished
    p = SimPad(dump, img, mode=4, real=True, mv=4000, dock=1)
    p.run(6000)
    ok(p.docklight == 100, f"{p.docklight}")
    p.seconds(600, mv=4190)
    p.run(3000)
    ok(
        p.docklight == 100 and p.shown == 99,
        f"4190 mV, not finished: light {p.docklight} shown {p.shown}",
    )
    p.done = 1
    p.seconds(5)
    p.done = 0
    p.seconds(20)
    p.run(3000)
    ok(p.docklight == 100 and p.shown == 99, "a short flicker of the line does not count")
    p.done = 1
    p.seconds(14)
    p.run(6000)
    ok(p.docklight == 0 and p.shown == 100, f"finished: light {p.docklight} shown {p.shown}")
    p.done = 0
    p.seconds(60, mv=4150)
    p.run(500)
    ok(p.shown == 100, "stays 100 while it is topped up")
    p.dock = 0
    p.done = 0
    p.run(9000)
    ok(p.shown == 100, f"in the hand {p.shown}")
    p.dock = 1
    p.run(5000)
    ok(p.docklight == 100 and p.shown == 99, f"put back: {p.docklight} {p.shown}")
    health(p, "full")
    p = SimPad(dump, img, mode=4, real=True, mv=3990, cable=1)
    p.seconds(500, mv=4190)
    ok(p.shown == 99, f"cable {p.shown}")
    p.done = 1
    p.seconds(25)
    ok(p.shown == 100, f"cable finished {p.shown}")
    p = SimPad(dump, img, mode=4, real=True, mv=3700, cable=1, done=1)
    p.seconds(200)
    ok(p.shown < 60, f"the line alone at 3700 mV does not count: {p.shown}")
elif name == "Fuzz":
    # anything at any time: buttons, sticks, cable, dock, charger line, voltage,
    # being switched off and on, lost messages
    rnd = random.Random(num)
    t0 = time.process_time()
    rounds = 0
    while time.process_time() - t0 < 48:
        rounds += 1
        p = SimPad(
            dump,
            img,
            mode=rnd.choice((2, 3, 4, 8)),
            real=True,
            mv=rnd.choice((3480, 3560, 3700, 3990, 4150)),
            seed=rnd.randrange(1 << 30),
        )
        hist = []
        starts = 0
        if rounds % 3 == 0:
            p.drop = lambda: rnd.random() < .2
        for _ in range(rnd.randrange(10, 40)):
            k = rnd.random()
            if k < .10:
                p.cable, p.dock = rnd.choice(((0, 0), (1, 0), (0, 1), (0, 0), (1, 1)))
            elif k < .14:
                p.done = 1 - p.done
            elif k < .20:
                p.mv = max(3250, min(4210, p.mv + rnd.randrange(-150, 150)))
            elif k < .23:
                p.m.ram[0x6034] = rnd.choice((0, 1))
            elif k < .26:
                p.seconds(rnd.randrange(1, 400))
            elif k < .28:
                p.switch_off()
            if p.off:
                starts += 1
                keep = p.setting()
                st = p.rec
                s_ = p.shown
                p = again(p, drop=None) if 0 else again(p)
                ok(p.setting() == keep, f"settings lost {keep} {p.setting()}")
                ok(
                    p.mode in (2, 3, 4, 8, 0x12, 0x13, 0x14),
                    f"light mode after power-on {p.mode:#x}",
                )
            b = rnd.choice(
                (
                    0, 0, STAR, SQUARE, BOTH, BOTH | PAIR, BOTH | PAIR, BOTH | L4 | R4,
                    BOTH | L4 | R4, UP, DOWN, LEFT, RIGHT, STAR | UP, HOME, PAIR, PROF,
                    rnd.getrandbits(31)
                )
            )
            p.buttons = b
            p.sticks = rnd.getrandbits(32), rnd.getrandbits(32)
            p.trig = rnd.getrandbits(16)
            ms = rnd.choice((12, 40, 90, 200, 600))
            hist.append((hex(b), ms, p.cable, p.dock, p.state))
            p.run(ms, rnd.choice((1, 3, 3)))
        tag = f"round {rounds} {hist[-5:]}"
        p.drop = None
        if p.off:
            p = again(p)
        p.buttons = 0
        p.trig = 0
        p.sticks = FREE
        p.cable = p.dock = p.done = 0
        p.run(1500)
        p.m.ram[0x6034] = 1
        p.mv = max(p.mv, 3500)
        p.run(1000)
        if p.b(0x11):
            settings(p)
        if p.b(0x10):
            always(p)
        ok(p.b(0x11) == p.b(0x10) == 0, tag + ": could not leave")
        p.run(9000)
        m = p.mode
        fr = {ring(f) for f in p.run(1500)} or {p.look()}
        red = p.shown <= 20 and p.setting()[1] & 1
        ok(m in (2, 3, 4, 8), f"{tag}: mode {m:#x}")
        if m != 8 and not red:
            s = main_chip.Pad(dump, None, config=p.config)
            ref = {ring(f) for f in s.run(1500)}
            ok(
                len(fr ^ ref) <= (4 if m == 3 else 0),
                f"{tag}: mode {m} shown {p.shown} looks {sorted(fr)[:2]} instead of "
                f"{sorted(ref)[:2]}",
            )
        if m == 8 and not red:
            ok(fr == {DARK}, f"{tag}: off looks {sorted(fr)[:2]}")
        if m == 4 and red:
            ok(fr == {ALLR}, f"{tag}: red solid {sorted(fr)[:2]}")
        p.buttons = BOTH
        p.run(400)
        ok(is_(p, p.shown), f"{tag}: Square + Star shows {p.look()} at {p.shown}")
        p.buttons = 0
        p.run(300)
        health(p, tag)
    print("random rounds:", rounds)
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
