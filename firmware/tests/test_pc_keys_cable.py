"""Buttons as keyboard and mouse, macros, and saving them, over the cable.

usage: test_pc_keys_cable.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import struct
import pathlib

from locations import old_version
from usb_sim import *
import usb_sim

dump, img, group = sys.argv[1:4]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
V8 = old_version("v8")
fails = []
n = 0
lows = []
rnd = random.Random(num + 31)


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", str(text)[:400])


def done(p, quiet=True):
    ok(not p.bad and not p.m.early, f"reports {p.bad[:3]} written too early {p.m.early[:3]}")
    lows.append(p.m.minsp)
    if quiet:
        ok(not p.held(), f"still held on the PC: {p.held()}")


def game(p, since=0):
    return [e[1:] for e in p.game if e[0] >= since]


ALL = list(BIT)
NOTRIG = [b for b in ALL if b not in ("LT", "RT")]

# every button with every kind of job; the game does not see it, all others work as before
if name == "Btn":
    for b in ALL[num::4]:
        for kind, mods, code, want in (
            (KEY, 0, 26, [("down", 26), ("up", 26)]),
            (
                KEY,
                5,
                6,
                [
                    ("down", 0xE0), ("down", 0xE2), ("down", 6), ("up", 0xE0), ("up", 0xE2),
                    ("up", 6)
                ],
            ),
            (KEY, 0x22, 0, [("down", 0xE1), ("down", 0xE5), ("up", 0xE1), ("up", 0xE5)]),
            (MEDIA, 0, 0xCD, [("media", 0xCD), ("media", 0)]),
            (MOUSE, 0, 2, [("press", 1), ("let go", 1)]),
            (WHEEL, 0, 1, [("wheel", -1)]),
            (WHEEL, 0, 2, [("side wheel", -1)]),
            (WHEEL, 0, 3, [("side wheel", 1)]),
        ):
            p = UsbPad(dump, img, body9({"Game": {b: (kind, mods, code)}}), settle=60)
            p.game.clear()
            p.press9(b)
            ok(p.what() == want, f"{b} {kind} {mods} {code}: {p.what()}")
            ok(not p.game, f"{b}: the game saw {p.game}")
            done(p)
        k = "A" if b != "A" else "B"
        p.seen.clear()
        p.press9(k)
        ok(
            p.what() == [] and len(p.game) == 2 and p.game[0][1] == 1 << BIT[k],
            f"{k} next to {b}: {p.game} {p.what()}",
        )
        p.game.clear()
        p.hold(k)
        p.run(20)
        p.press9(b)
        p.free(k)
        p.run(20)
        ok(len(p.game) == 2, f"{k} held while {b} is used: {p.game}")
    if num == 0:  # the triggers: from about a quarter of the way, without trembling
        p = UsbPad(dump, img, body9({"Game": {"LT": (KEY, 0, 4), "RT": (KEY, 0, 5)}}), settle=60)
        p.game.clear()
        for side, key in ((0, 4), (8, 5)):
            p.seen.clear()
            for v in list(range(0, 256, 3)) + [
                255, 200, 100, 55, 60, 45, 58, 41, 59, 39, 45, 59, 20, 0
            ]:
                p.trig = v << side
                p.run(6)
            p.run(20)
            ok(p.what() == [("down", key), ("up", key)], f"trigger {side}: {p.what()}")
        ok(not p.game, f"the game saw {p.game[:4]}")
        p = UsbPad(dump, img, body9({"Game": {"A": (KEY, 0, 4)}}), settle=60)
        p.game.clear()
        p.trig = 0x4433
        p.run(20)
        p.trig = 0
        p.run(20)
        ok([g[3] for g in game(p)] == [0x4433, 0], f"free triggers {p.game}")
elif name == "Fast":  # quick fingers: nothing lost, nothing doubled, right order for each key
    jobs = {
        "A": (KEY, 0, 4), "B": (KEY, 2, 5), "X": (MOUSE, 0, 1), "Y": (MOUSE, 0, 2),
        "LB": (KEY, 0, 7), "RB": (MEDIA, 0, 0xE9), "R4": (KEY, 1, 0), "RT": (KEY, 0, 9)
    }
    ev = {
        "A": 4, "B": 5, "X": ("m", 0), "Y": ("m", 1), "LB": 7, "RB": ("media",), "R4": 0xE0, "RT": 9
    }
    for polls in (8, 1, 4, 8, 8):
        p = UsbPad(dump, img, body9({"Game": jobs}), polls=polls, settle=60)
        plan = []
        p.game.clear()
        for b in jobs:
            t = rnd.randrange(60)
            while t < 4000:
                d = rnd.choice((10, 14, 20, 30, 60, 120))
                plan += [(t, b, 1), (t + d, b, 0)]
                t += d + rnd.choice((45, 60, 100, 250))
        plan.sort(key=lambda x: x[0])
        t0 = p.t
        i = 0
        while p.t - t0 < 4400:
            while i < len(plan) and plan[i][0] <= p.t - t0:
                (p.hold if plan[i][2] else p.free)(plan[i][1])
                i += 1
            p.run(1)
        worst = 0
        for b in jobs:
            want = [(t, s) for t, x, s in plan if x == b]
            e = ev[b]
            got = (
                [
                    (t - t0, int(w == "press"))
                    for t, w, v in p.seen
                    if w in ("press", "let go") and e == ("m", v)
                ]
                if isinstance(e, tuple) and e[0] == "m"
                else [(t - t0, int(v != 0)) for t, w, v in p.seen if w == "media"]
                if isinstance(e, tuple)
                else [
                    (t - t0, int(w == "down"))
                    for t, w, v in p.seen
                    if w in ("down", "up") and v == e
                ]
            )
            ok(
                [s for _, s in got] == [s for _, s in want],
                f"{b} at {polls} ms: {len(want)} changes, the PC saw {len(got)}",
            )
            worst = max([worst] + [g[0] - w[0] for g, w in zip(got, want)])
        ok(worst <= 9 * polls + 4, f"delay {worst} ms")
        ok(not p.game, "the game saw nothing")
        done(p)
        print(f"PC asks every {polls} ms: {len(plan)} changes, longest delay {worst} ms")
elif name == "Many":
    # more keys than a report has room for, the same key on two buttons, keys + modifiers together
    bs = ["A", "B", "X", "Y", "LB", "RB", "L3", "R3"]
    p = UsbPad(
        dump, img, body9({"Game": {b: (KEY, 0, 4 + i) for i, b in enumerate(bs)}}), settle=60
    )
    for i, b in enumerate(bs):
        p.hold(b)
        p.run(20)
        ok(
            sorted(p.held()) == list(range(4, 5 + i))
            if i < 6
            else len(p.held()) == 6 and set(p.held()) <= set(range(4, 5 + i)),
            f"{i + 1} keys: {p.held()}",
        )
    p.free("A")
    p.run(20)
    ok(
        len(p.held()) == 6 and set(p.held()) <= set(range(5, 12)),
        f"room for the seventh: {p.held()}",
    )
    for b in bs:
        p.free(b)
    p.run(40)
    done(p)
    p = UsbPad(
        dump,
        img,
        body9(
            {
                "Game": {
                    "A": (KEY, 1, 4), "B": (KEY, 1, 4), "X": (MOUSE, 0, 1), "Y": (MOUSE, 0, 1),
                    "LB": (MEDIA, 0, 0x29C)
                }
            }
        ),
        settle=60,
    )
    for a, b, h in (("A", "B", [4, 0xE0]), ("X", "Y", [("mouse", 1)])):
        p.hold(a)
        p.hold(b)
        p.run(30)
        p.free(a)
        p.run(30)
        ok(p.held() == h, f"{a} let go, {b} still down: {p.held()}")
        p.free(b)
        p.run(30)
    p.press9("LB")
    ok(p.what()[-2:] == [("media", 0x29C), ("media", 0)], f"{p.what()[-2:]}")
    done(p)
    # wheel: one notch at once, then after a moment again and again
    p = UsbPad(dump, img, body9({"Game": {"UP": (WHEEL, 0, 0)}}), settle=60)
    t0 = p.t
    p.press9("UP", ms=1500, after=300)
    t = [a - t0 for a, *_ in p.seen]
    ok(
        t[0] < 12
        and 390 < t[1] < 420
        and all(40 <= b - a <= 60 for a, b in zip(t[1:], t[2:]))
        and t[-1] < 1540
        and 20 < len(t) < 26,
        f"wheel {t}",
    )
elif name == "Mac":
    # random macros: every step in the right order at the right moment, movement exact
    for k in range(6):
        steps, want, t, down = [], [], 0, []
        mx = my = 0
        for _ in range(rnd.randrange(5, 60)):
            w = rnd.choice((8, 8, 10, 25, 40, 100, 333))
            steps.append((WAIT, w))
            t += w
            r = rnd.random()
            if r < .3 or (down and r < .5):
                if down and rnd.random() < .6:
                    kind, code = down.pop(rnd.randrange(len(down)))
                    up = 1
                else:
                    kind = rnd.choice("kkmc")
                    code = rnd.choice(
                        [
                            c
                            for c in (
                                (4, 5, 6, 7, 40, 44)
                                if kind == "k"
                                else (0, 1, 2)
                                if kind == "m"
                                else (0, 1, 2, 5)
                            )
                            if (kind, c) not in down
                        ]
                        or [None]
                    )
                    up = 0
                if code is None:
                    continue
                if not up:
                    down.append((kind, code))
                if kind == "k":
                    steps.append((KUP if up else KDOWN, 0, code))
                    want.append((t, "up" if up else "down", code))
                elif kind == "c":
                    steps.append((KUP if up else KDOWN, 1 << code, 0))
                    want.append((t, "up" if up else "down", 0xE0 + code))
                else:
                    steps.append((MUP if up else MDOWN, 1 << code))
                    want.append((t, "let go" if up else "press", code))
            elif r < .6:
                d = rnd.randrange(4)
                steps.append((WH, d))
                want.append((t, "wheel" if d < 2 else "side wheel", (1, -1, -1, 1)[d]))
            elif r < .7:
                c = rnd.choice((0xE9, 0xCD, 0xB5))
                steps += [(MED, c), (WAIT, 20), (MED, 0)]
                want += [(t, "media", c), (t + 20, "media", 0)]
                t += 20
            else:
                for _ in range(rnd.randrange(1, 40)):
                    if rnd.random() < .7:
                        v = rnd.randrange(-128, 128), rnd.randrange(-128, 128)
                        steps.append((MOVE, *v))
                    else:
                        v = rnd.randrange(-3000, 3000), rnd.randrange(-3000, 3000)
                        steps.append((FAR, *v))
                    mx += v[0]
                    my += v[1]
                    t += 8
        for kind, code in down:
            steps.append((WAIT, 8))
            t += 8
            steps.append(
                (KUP, 0, code)
                if kind == "k"
                else (KUP, 1 << code, 0)
                if kind == "c"
                else (MUP, 1 << code)
            )
            want.append(
                (
                    t,
                    "up" if kind != "m" else "let go",
                    code if kind == "k" else 0xE0 + code if kind == "c" else code,
                )
            )
        p = UsbPad(
            dump,
            img,
            body9({"Game": {"R4": (MACRO, 0, 1), "L4": (MACRO, 0, 0)}}, [(0, []), (0, steps)]),
            settle=60,
        )
        p.seen.clear()
        t0 = p.t
        p.hold("R4")
        p.run(30)
        p.free("R4")
        p.run(t + 200)
        got = [(a - t0, *e) for a, *e in p.seen if e[0] != "move"]
        ok(
            [g[1:] for g in got] == [w[1:] for w in want],
            f"macro {k}: wanted {want[:8]} got {got[:8]}",
        )
        off = [g[0] - w[0] for g, w in zip(got, want)]
        ok(
            not off or (min(off) >= 0 and max(off) <= 30),
            f"macro {k}: moments {min(off)}..{max(off)} ms late",
        )
        ok((p.x, p.y) == (mx, my), f"macro {k}: movement {p.x, p.y} wanted {mx, my}")
        done(p)
        print(
            f"macro {k}: {len(steps)} steps, {t} ms, late by "
            f"{min(off, default=0)}..{max(off, default=0)} ms"
        )
elif name == "Play":
    M = [
        (
            0,
            [
                (KDOWN, 0, 4), (WAIT, 40), (KUP, 0, 4), (WAIT, 40), (KDOWN, 0, 5), (WAIT, 40),
                (KUP, 0, 5)
            ],
        ),
        (1, [(KDOWN, 0, 6), (WAIT, 30), (KUP, 0, 6), (WAIT, 70)]),
        (2, [(MDOWN, 1), (WAIT, 20), (MUP, 1), (WAIT, 30)]),
        (1, [(KDOWN, 2, 7), (WAIT, 500)]),
        (2, [(MOVE, 3, 1)]),
        (0, [(KDOWN, 0, 8), (WAIT, 60)]),
        (
            0,
            [
                (PDOWN, BIT["A"]), (WAIT, 50), (PUP, BIT["A"]), (WAIT, 50), (PDOWN, 14),
                (WAIT, 30), (PDOWN, 15), (WAIT, 30), (PUP, 14), (WAIT, 30), (PUP, 15), (WAIT, 20),
                (PDOWN, BIT["HOME"]), (WAIT, 40), (PUP, BIT["HOME"])
            ],
        ),
    ]
    B_ = body9(
        {
            "Game": {
                b: (MACRO, 0, i) for i, b in enumerate(("R4", "L4", "PR", "PL", "X", "Y", "UP"))
            }
        },
        M,
    )
    P = lambda: UsbPad(dump, img, B_, settle=60)
    one = [("down", 4), ("up", 4), ("down", 5), ("up", 5)]
    p = P()
    p.press9("R4", ms=20, after=400)
    ok(p.what() == one, f"once, short press: {p.what()}")
    p.seen.clear()
    p.press9("R4", ms=900)
    ok(p.what() == one, f"once, long press: {p.what()}")
    p.seen.clear()
    p.press9("R4", ms=20, after=30)
    p.press9("R4", ms=20, after=500)
    ok(p.what() == one, f"pressed again while it runs: {p.what()}")
    done(p)
    p = P()
    p.press9("L4", ms=1000, after=100)
    c = p.what()
    ok(c.count(("down", 6)) == c.count(("up", 6)) in (10, 11), f"while held: {c}")
    done(p)
    p = P()
    p.press9("PL", ms=300, after=60)
    ok(
        p.what() == [("down", 0xE1), ("down", 7), ("up", 0xE1), ("up", 7)],
        f"held key of a macro follows the button: {p.what()}",
    )
    done(p)
    p = P()
    p.press9("PR", ms=30, after=1000)
    k = len(p.what())
    ok(36 <= k <= 44, f"on / off runs: {k}")
    p.press9("PR", ms=30, after=100)
    k = len(p.what())
    p.run(500)
    ok(len(p.what()) == k, "stopped by the second press")
    done(p)
    p = P()
    p.press9("X", ms=30, after=770)
    ok(97 <= p.x <= 303 and abs(p.x - 3 * p.y) < 3 and 290 <= p.x, f"moving on and on {p.x, p.y}")
    p.press9("X", ms=30, after=60)
    x = p.x
    p.run(300)
    ok(p.x == x, "stands still")
    done(p)
    p = P()
    p.press9("Y", ms=20, after=200)
    ok(
        p.what() == [("down", 8), ("up", 8)],
        f"a key never let go in the macro is let go at its end: {p.what()}",
    )
    done(p)
    p = P()
    p.game.clear()
    p.press9("UP", ms=20, after=500)
    g = game(p)
    ok(
        p.what() == []
        and [(x[0], x[3]) for x in g]
        == [
            (1 << 13, 0), (0, 0), (0, 0xFF), (0, 0xFFFF), (0, 0xFF00), (0, 0), (1 << 17, 0), (0, 0)
        ],
        f"controller buttons in a macro: {g}",
    )
    done(p)
    p = P()
    [p.hold(b) for b in ("PR", "X", "L4", "PL")]
    p.run(600)
    w = p.what()
    ok(
        ("down", 6) in w and ("press", 0) in w and p.x > 100 and ("down", 7) not in w,
        f"three at the same time, the fourth not: {w[:12]}",
    )
    [p.free(b) for b in ("PR", "X", "L4", "PL")]
    p.run(50)
    p.press9("PR")
    p.press9("X")
    p.run(80)
    done(p)
elif name == "Loss":  # anything that ends or interrupts the job, at any moment
    M = [
        (
            2,
            [
                (KDOWN, 1, 4), (WAIT, 33), (MDOWN, 2), (MOVE, 3, 3), (WAIT, 20), (KUP, 1, 4),
                (WAIT, 10), (MUP, 2), (MED, 0xE9), (WAIT, 20), (MED, 0), (PDOWN, 12), (WAIT, 20),
                (PUP, 12)
            ],
        )
    ]
    B_ = body9(
        {
            "Game": {"R4": (MACRO, 0, 0), "L4": (KEY, 2, 5), "A": (MOUSE, 0, 1), "LT": (KEY, 0, 9)},
            "Work": {"L4": (KEY, 0, 30)},
        },
        M,
    )
    for k in range(14):
        what = (
            "cable", "sleep", "power", "test", "page", "combo", "profile", "slot off", "renamed"
        )[(k + num * 14) % 9]
        p = UsbPad(dump, img, B_, settle=60)
        p.press9("R4", ms=30, after=rnd.randrange(300))
        [p.hold(b) for b in ("L4", "A", "LT")]
        p.run(rnd.randrange(1, 60))
        held = p.held()
        p.game.clear()

        def end(on):
            if what == "cable":
                p.cable_pc = int(not on)
            elif what == "sleep":
                p.asleep = int(on)
            elif what == "power":
                p.power = 3 if on else 1
            elif what == "test":
                p.test = int(on)
            elif what == "profile":
                p.slot = int(on)
            elif what == "slot off":
                p.flags = (0, 1, 1) if on else (1, 1, 1)
            elif what == "renamed":
                p.names = ("Other" if on else "Game", "Work", "")

        if what in ("page", "combo"):
            p.buttons |= BOTH | (PAIR if what == "page" else 0)
            p.run(80)
            p.buttons &= ~(BOTH | PAIR)
            p.run(200)
        else:
            end(1)
            p.run(120)
        if what not in ("cable", "sleep", "combo"):
            ok(not p.held(), f"{what}: still held {p.held()}")
        if what in ("cable", "sleep", "slot off", "renamed", "profile"):
            g = game(p)
            want = 1 << 13 | (0 if what == "profile" else 1 << 21)
            ok(
                g and g[-1][0] & (1 << 13 | 1 << 21) == want and g[-1][3] == 0xFF,
                f"{what}: without their job the buttons are for the game again: {g[-2:]}",
            )
        if what in ("cable", "sleep"):
            s = len(p.seen)
            p.run(200)
            ok(len(p.seen) == s, "nothing sent without a PC")
        x = p.x
        p.run(150)
        ok(what == "combo" or p.x == x, f"{what}: macro stopped")
        if what == "page":
            p.press9("L4")
            ok(not p.held(), "nothing on the settings page")
            p.buttons |= BOTH | PAIR
            p.run(80)
            p.buttons &= ~(BOTH | PAIR)
            p.run(300)
        elif what != "combo":
            end(0)
            p.run(120)
        if what in ("page", "combo"):
            [p.free(b) for b in ("L4", "A", "LT")]
            p.run(60)
        else:
            ok(
                not p.held(),
                f"{what}: back, buttons that were held all the time wait until they are let go: "
                f"{p.held()}",
            )
            [p.free(b) for b in ("L4", "A", "LT")]
            p.run(60)
        ok(not p.held(), f"{what}: at the end {p.held()}")
        p.run(300)
        p.seen.clear()
        p.press9("L4")
        ok(
            p.what() == [("down", 0xE1), ("down", 5), ("up", 0xE1), ("up", 5)],
            f"{what}: works again: {p.what()}",
        )
        done(p)
    p = UsbPad(dump, img, B_, slot=1, settle=60)
    p.press9("L4")
    ok(p.what() == [("down", 30), ("up", 30)], "other profile")
    p.slot = 2
    p.run(60)
    p.seen.clear()
    p.press9("L4")
    ok(p.what() == [], "profile without a table")
    p.names = ("", "", "Game")
    p.run(60)
    p.press9("L4")
    ok(
        p.what()[:2] == [("down", 0xE1), ("down", 5)],
        f"found by its name in another place: {p.what()}",
    )
elif name == "Never":
    # a PC that never asks for the keyboard: the controller must not hang, the game
    # and the answers go on
    p = UsbPad(
        dump,
        img,
        body9(
            {"Game": {"R4": (KEY, 0, 4), "L4": (MACRO, 0, 0)}},
            [(2, [(KDOWN, 0, 4), (WAIT, 20), (KUP, 0, 4), (MOVE, 1, 1)])],
        ),
        polls=0,
        settle=60,
    )
    p.press9("R4")
    p.press9("L4", ms=50, after=200)
    p.game.clear()
    p.press9("A")
    ok(len(p.game) == 2, "the game goes on")
    ok(p.m.regs.get(0x800122) == 1, "a report waits")
    a = p.ask(0)
    ok(a and a[0] == 0 and a[1][0] == 11, "answers go on")
    p.polls = 8
    p.run(200)
    ok(p.what()[:1] == [("down", 4)], f"{p.what()[:4]}")
    p.press9("L4")
    p.run(60)
    done(p)
elif name == "Store":
    p = UsbPad(dump, img, settle=60)
    ok(
        p.ask(0)[1][:3] == bytes([11, 0, 255]) and not any(p.ask(0)[1][4:20]),
        f"empty: {p.ask(0)[1].hex()}",
    )
    base = bytes(p.m.flash)
    m = p.m
    big = body9(
        {
            "Game": {"R4": (KEY, 0, 4), "L4": (MACRO, 0, 1)},
            **{f"P{i}": {"A": (KEY, 0, i)} for i in range(15)},
        },
        [(0, [(MOVE, 1, 2)] * 100), (0, [(MOVE, 1, 1)] * 5600)],
    )
    print("largest", len(big))
    big = big[:0x4FF0]
    for i, b in enumerate(
        (
            body9({"Game": {"B": (KEY, 0, 9)}}),
            big[:len(big) & ~3],
            body9({}),
            body9({"Game": {"R4": (KEY, 0, 10)}}),
        )
    ):
        old = p.store
        q = p.save(b)
        s = p.store
        act = struct.unpack_from("<I", m.ram, K + 0x20)[0]
        o = act - 0x56000
        ok(
            act == (0x56000, 0x5B000)[i % 2] and s[o:o + 16 + len(b)] == bank9(b, i + 1),
            f"saved {i} at {act:#x}",
        )
        ok(s[0x5000 - o:0xA000 - o] == old[0x5000 - o:0xA000 - o], "the one before is still there")
        print(f"{len(b)} bytes: {q} messages")
        p.run(60)
        p.seen.clear()
        p.press9("R4")
        p.press9("B")
        ok(
            p.what()
            == [
                [("down", 9), ("up", 9)], [("down", 4), ("up", 4)], [], [("down", 10), ("up", 10)]
            ][i],
            f"works at once {i}: {p.what()}",
        )
        r = again9(p)
        r.press9("R4")
        ok(
            r.what() == [e for e in p.what() if e[1] != 9],
            f"after switching on again {i}: {r.what()}",
        )
        d = b"".join(
            p.ask(3, a, count=32, choice=1)[1] for a in range(0, min(len(b) + 16, 640), 32)
        )
        ok(d[:16 + len(b)] == bank9(b, i + 1)[:len(d)], "read back")
    ok(
        m.flash[:0x56000] == base[:0x56000] and m.flash[0x60000:] == base[0x60000:],
        "nothing outside our place was changed",
    )
    ok(not m.spi.bad, m.spi.bad)
    lows.append(m.minsp)
    act = p.store
    r = p.ask(4)
    ok(r[0] == 1, "the older bank is refused")
    p.ask(1, 0)
    ok(p.ask(4)[0] == 1, "an empty bank is refused")
    b = bytearray(bank9(body9({"Game": {"R4": (KEY, 0, 11)}}), 99))
    b[60] ^= 1
    for o in range(0, len(b), 32):
        p.ask(2, o, bytes(b[o:o + 32]))
    ok(p.ask(4)[0] == 1, "a damaged bank is refused")
    p.seen.clear()
    p.press9("R4")
    ok(p.what() == [("down", 10), ("up", 10)], "the good one stays in use")
elif name == "Wild":  # any message at all: only our 40 KB may change, and only the part not in use
    p = UsbPad(dump, img, body9({"Game": {"R4": (KEY, 0, 4)}}), settle=60)
    m = p.m
    base = bytes(m.flash)
    good = p.store[:0x5000]
    for k in range(1500):
        op = rnd.choice((0, 1, 2, 2, 3, 3, 4, 5, 77, 255))
        cnt = rnd.choice((0, 1, 4, 32, 40, 41, 46, 63, 255, 0x1000, 0xFFFF))
        w = rnd.choice(
            (
                0, 1, 4, 5, 32, 0x4FE0, 0x4FF0, 0x5000, 0x5020, 0x8000, 0xFFFF, 0x10000, 0x10020,
                0xFFFFFFE0, rnd.getrandbits(32), rnd.randrange(0x5100)
            )
        )
        a = p.ask(
            op,
            w,
            bytes(rnd.getrandbits(8) for _ in range(rnd.randrange(46))),
            rnd.choice((0, 1, 2, 255)),
            cnt,
        )
        ok(a is not None and a[0] in (0, 1), f"{op} {w:#x} {cnt}: {a}")
        ok(p.store[:0x5000] == good, f"the part in use was changed by {op} {w:#x} {cnt}")
        if op == 2 and a[0] == 0:
            ok((w & 0xFFFF) + cnt <= 0x5000 and cnt <= 40, f"written {w:#x} {cnt}")
        if op == 3 and a[0] == 0 and cnt:
            o = (
                (
                    0
                    if a[2][13] == 0 and struct.unpack_from("<B", m.ram, 0x4000 + 13)[0] == 1
                    else 0x5000
                )
                + (w & 0xFFFF)
            )
            ok(a[1] == p.store[o:o + cnt], f"read {w:#x} {cnt}")
        if k % 50 == 0:
            p.run(20)
    ok(
        m.flash[:0x56000] == base[:0x56000] and m.flash[0x60000:] == base[0x60000:],
        "outside our place",
    )
    p.press9("R4")
    ok(p.what()[-2:] == [("down", 4), ("up", 4)], "still works")
    done(p)
elif name == "Stock":
    # every other message: the same answer, the same memory and settings as version 8
    P = [UsbPad(dump, i, settle=60) for i in (V8, img)]
    for k in range(700):
        c = rnd.choice(
            (0x101, 0x102, 0x121, 0x122, 0x123, 0x103, 0x120, 0x106, rnd.randrange(0x100, 0x140))
        )
        w = rnd.choice(
            (
                b"\0\0\0\0",
                b"BAT?",
                b"KEY8",
                b"key9",
                b"EY9K",
                bytes(rnd.getrandbits(8) for _ in range(4)),
            )
        )
        q = struct.pack(
            "<HHHB4sBI", c, 0, rnd.choice((0, 6, 16)), rnd.randrange(4), w, 0,
            rnd.choice((0, 16, 0x7A000))
        )
        if c in (0x103, 0x104):
            continue
        r = []
        for p in P:
            p.answers.clear()
            a = 0x4000
            p.m.ram[a:a + 64] = (b"\x81\x04" + q).ljust(64, b"\0")
            p.poke()
            try:
                p.m.call(0x11D8C, 0x840000 + a + 2, 0)
                x = "ok"
            except Exception as e:
                x = type(e).__name__
            p.poke()  # (those two are moments of the clock)
            r.append(
                (
                    x,
                    list(p.answers),
                    bytes(
                        0 if i in (0x63F3, 0x6530) else p.m.ram[i] for i in range(0x6000, 0x6D00)
                    ),
                )
            )
        ok(r[0][:2] == r[1][:2], f"{c:#x} {w}: {r[0][:2]} {r[1][:2]}")
        ok(
            r[0][2] == r[1][2],
            f"{c:#x}: other memory at "
            f"{[hex(0x6000 + i) for i in range(len(r[0][2])) if r[0][2][i] != r[1][2][i]][:12]}",
        )
    ok(P[0].m.flash[0x29000:] == P[1].m.flash[0x29000:], "same flash memory")
elif name == "Cut":
    # power lost at any moment of saving: afterwards the old or the new choices, never anything else
    A, B2 = (
        body9({"Game": {"R4": (KEY, 0, 4)}}),
        body9(
            {"Game": {"R4": (KEY, 0, 5), "B": (KEY, 0, 6)}},
            [(0, [(MOVE, 1, 1)] * (60 if num else 1500))],
        ),
    )
    p = UsbPad(dump, img, A, settle=60)
    total = p.save(B2)
    seen = [0, 0]
    ops = len(p.m.spi.writes) + len(p.m.spi.erases)
    points = (
        range(ops)
        if ops < 60
        else sorted(set(rnd.sample(range(ops), 40)) | set(range(5)) | set(range(ops - 6, ops)))
    )
    for k in points:
        p = UsbPad(dump, img, A, settle=60)
        spi = p.m.spi
        end = spi.end
        left = [k]

        def cut():
            c = spi.tx[0] if spi.tx else None
            if c in (2, 0x20):
                if left[0] == 0:  # half done
                    if c == 2:
                        t = spi.tx
                        a_ = spi.addr()
                        j = rnd.randrange(len(t) - 3)
                        [
                            spi.mem.__setitem__(a_ + i, spi.mem[a_ + i] & x)
                            for i, x in enumerate(t[4:4 + j])
                        ]
                    else:
                        a_ = spi.addr() & ~0xFFF
                        [
                            spi.mem.__setitem__(a_ + i, spi.mem[a_ + i] | rnd.getrandbits(8))
                            for i in range(rnd.randrange(4096))
                        ]
                    raise Off
                left[0] -= 1
            end()

        spi.end = cut
        try:
            p.save(B2)
            ok(False, "was not cut")
        except Off:
            pass
        q = again9(p, settle=60)
        q.press9("R4")
        new = q.what() == [("down", 5), ("up", 5)]
        ok(new or q.what() == [("down", 4), ("up", 4)], f"cut at {k}: {q.what()}")
        seen[new] += 1
        q.save(B2)
        q.run(60)
        q.seen.clear()
        q.press9("R4")
        ok(q.what() == [("down", 5), ("up", 5)], f"saving again after a cut at {k}")
    print("cuts:", len(list(points)), "of", ops, "| old kept", seen[0], "| new", seen[1])
elif name == "Junk":
    # a table that passes its sum but is nonsense: strange keys at worst, never a crash
    for k in range(14):
        size = rnd.choice((8, 200, 1000, 5000, 0x4FF0)) & ~3
        b = bytearray(rnd.getrandbits(8) for _ in range(size))
        if k % 2:
            b[0:4] = struct.pack("<BBH", 1, 200, rnd.choice((180, 0, size, 0xFFFF, 0x4FFF)))
            if size > 60:
                b[4:36] = name9("Game")
                b[36:min(size, 164)] = bytes(
                    rnd.choice((1, 2, 3, 4, 5, 5, 5, 200)) if i % 4 == 0 else rnd.getrandbits(8)
                    for i in range(min(size, 164) - 36)
                )
        p = UsbPad(dump, img, bytes(b), settle=60)
        base = bytes(p.m.flash)
        s0 = p.m.steps
        for _ in range(60):
            p.buttons = rnd.getrandbits(32) & sum(1 << v for v in BIT.values()) & ~(1 << 17)
            p.trig = rnd.choice((0, 0xFF, 0xFFFF))
            p.run(rnd.randrange(30))
        p.buttons = 0
        p.trig = 0
        p.run(30)
        ok(bytes(p.m.flash) == base, "nothing written")
        ok(p.ask(0)[1][0] == 11, "answers")
        p.power = 3
        p.run(60)
        done(p)
        p.save(body9({"Game": {"R4": (KEY, 0, 4)}}))
        p.power = 1
        p.run(80)
        p.seen.clear()
        p.press9("R4")
        ok(p.what() == [("down", 4), ("up", 4)], f"a good table repairs it: {p.what()}")
elif name == "Same":
    # nothing chosen, or no cable: exactly version 8 for the game, the lights, the vibration
    J = body9({"Game": {b: (KEY, 0, 4) for b in ALL}})
    kw = dict(cable_pc=0) if num % 2 else {}
    vlog = []

    def _v(m, pc):
        vlog.append((m.pad, m.pad.ms, tuple(m.r[i] & 255 for i in range(3))))
        m.r[13] -= 8
        m.st(m.r[13], m.r[4], 4)
        m.st(m.r[13] + 4, m.r[14], 4)
        return 0x12222

    HOOKS[0x12220] = _v  # every vibration that is asked for
    a, b = (
        UsbPad(dump, V8, settle=100, **kw),
        UsbPad(dump, img, J if num % 2 else None, settle=100, **kw),
    )
    # version 11 differs on purpose on page 2 and while Square + Star are still down after a
    # combination: there, and 400 ms after it, the lights are not compared
    updown = []
    diff = []
    clean = 0
    since = 0
    new_ = lambda: b.b(0x11) == 2 or b.m.ram[0x7f04] == 4
    for k in range(260):
        v = (
            rnd.choice(
                (
                    0,
                    0,
                    1 << rnd.choice(list(BIT.values())),
                    rnd.getrandbits(32) & sum(1 << x for x in BIT.values()),
                    BOTH,
                    BOTH | L4 | R4,
                    BOTH | PAIR,
                    STAR,
                )
            )
            & ~HOME
        )
        t = rnd.choice((0, 0, 0xFF, 0x3080))
        w = rnd.choice((5, 20, 60, 150))
        sl = rnd.randrange(3) if rnd.random() < .1 else a.slot
        if v & (1 << BIT["UP"] | 1 << BIT["DOWN"]):
            updown.append((b.ms, b.ms + w))
        ia, ib, n0 = len(a.s.frames), len(b.s.frames), new_()
        for p in (a, b):
            p.buttons, p.trig, p.slot = v, t, sl
            p.run(w)
        if n0 or new_():
            since = b.ms
        elif b.ms - w - since > 400 or not since:
            clean += 1
            (a.s.frames[ia:] != b.s.frames[ib:]) and diff.append((k, b.ms))
    ok([g[1:] for g in a.game] == [g[1:] for g in b.game], f"game {len(a.game)} {len(b.game)}")
    ok(max([abs(x[0] - y[0]) for x, y in zip(a.game, b.game)] or [0]) <= 1, "at the same moment")
    ok(not diff and clean > 5, f"lights {diff[:6]}")
    print("steps with compared lights", clean)
    va, vb = [[(t, v) for q, t, v in vlog if q is p and v != (0, 0, 0)] for p in (a, b)]
    more = [x for x in vb if x not in va]
    ok([x for x in vb if x in va] == va, f"vibration {va} {vb}")
    ok(
        all(v == (25, 25, 20) and any(s <= t <= e + 33 for s, e in updown) for t, v in more),
        f"more vibrations than version 8 only at a limit of the settings: {more} {updown[:9]}",
    )
    ok(a.notes == b.notes, "notes")
    ok(b.seen == [] and b.m.ready[2] is None and 0x800122 not in b.m.regs, "keyboard never used")
    print(
        "game states", len(a.game), "pictures", len(a.s.frames), "vibrations", len(a.vib),
        "and at a limit", len(more), "greetings", getattr(b, "greets", 0)
    )
    done(b)
elif name == "Radio":
    # the same messages through the dongle: right length and content for the stock radio sender
    out = []

    def catch(m, pc):
        out.append((m.r[0], bytes(m.ld((m.r[1] + i) & 0xFFFFFFFF, 1) for i in range(0x3F))))
        m.r[0] = 1
        return m.r[14] & ~1

    HOOKS[0x143C] = catch
    p = UsbPad(dump, img, body9({"Game": {"R4": (KEY, 0, 4)}}), settle=60)
    out.clear()
    for args in ((0,), (3, 0, b"", 1, 40), (1, 0), (2, 32, b"0123456789abcdef"), (9,)):
        u = p.ask(*args)
        out.clear()
        p.ask(*args, radio=1)
        ok(
            len(out) == 1
            and out[0][0] == 0x11 + len(u[1])
            and out[0][1][:0x11 + len(u[1])] == u[2][1:0x12 + len(u[1])],
            f"{args}: {out} {u}",
        )
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
