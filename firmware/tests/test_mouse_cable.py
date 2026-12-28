"""Mouse mode and its combination, over the cable.

usage: test_mouse_cable.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import struct
import math
import itertools

from locations import old_version
from usb_sim import *
import usb_sim

dump, img, group = sys.argv[1:4]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
V10 = old_version("v10")
fails = []
n = 0
lows = []
rnd = random.Random(num * 17 + 3)
vlog = []
FREE = (0x7FFF7FFF, 0x7FFF7FFF)
PR, PL = 1 << 25, 1 << 26
MOUSE4 = BOTH | PR | PL
LIMIT, BUZZ = (25, 25, 20), (0x3C, 0x3C, 0x14)
W_ = 0x7EA0
SPEEDS = [round(1400 * 1.2 ** (i - 5)) for i in range(12)]


def _v(m, pc):
    vlog.append((m.pad, m.pad.ms, tuple(m.r[i] & 255 for i in range(3))))
    m.r[13] -= 8
    m.st(m.r[13], m.r[4], 4)
    m.st(m.r[13] + 4, m.r[14], 4)
    return 0x12222


HOOKS[0x12220] = _v


def felt(p, since=0):
    return [v for q, t, v in vlog if q is p and t >= since and v != (0, 0, 0)]


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", str(text)[:420])


def done(p):
    ok(not p.bad and not p.m.early, f"reports {p.bad[:3]} written too early {p.m.early[:3]}")
    lows.append(p.m.minsp)
    ok(not p.held(), f"still held on the PC: {p.held()}")


def on(p):
    return p.b(0x0A)


def raw(x, y):  # x to the right, y down, -1..1
    f = lambda v: max(0, min(0xFFFF, 0x7FFF + round(v * 32768)))
    return f(-x) | f(y) << 16


def left(p, x, y):
    p.sticks = (raw(x, y), p.sticks[1])


def right(p, x, y):
    p.sticks = (p.sticks[0], raw(x, y))


def combo(p, bits=MOUSE4, ms=150, after=150):
    p.buttons = bits
    p.run(ms)
    p.buttons = 0
    p.run(after)


def mouse(body=None, **kw):
    p = UsbPad(dump, img, body, **{**dict(settle=60), **kw})
    combo(p)
    assert on(p) == 1, "mouse mode did not start"
    p.seen.clear()
    p.game.clear()
    p.x = p.y = 0
    return p


def curve(r):
    return max(0, (min(r, 1) - .0997) / .9003) ** 2


def wait_all(p):
    p.run(30)


# every button: the right job on the PC, nothing for the game; with and without a
# profile that has its own jobs
if name == "Job":
    want = dict(
        A=[("press", 0), ("let go", 0)],
        RT=[("press", 0), ("let go", 0)],
        X=[("press", 1), ("let go", 1)],
        LT=[("press", 1), ("let go", 1)],
        L3=[("press", 2), ("let go", 2)],
        B=[("down", 0x29), ("up", 0x29)],
        Y=[
            ("down", 0xE0), ("down", 0xE3), ("down", 0x12), ("up", 0xE0), ("up", 0xE3), ("up", 0x12)
        ],
        UP=[("down", 0x52), ("up", 0x52)],
        DOWN=[("down", 0x51), ("up", 0x51)],
        LEFT=[("down", 0x50), ("up", 0x50)],
        RIGHT=[("down", 0x4F), ("up", 0x4F)],
        MENU=[("down", 0xE3), ("up", 0xE3)],
        VIEW=[("down", 0xE3), ("down", 0x2B), ("up", 0xE3), ("up", 0x2B)],
        L4=[("media", 0x224), ("media", 0)],
        R4=[("media", 0x225), ("media", 0)],
        LB=[],
        RB=[],
        R3=[],
        PR=[],
        PL=[],
    )
    J = body9({"Game": {b: (KEY, 0, 4) for b in BIT}})
    for body in (None, J):
        p = mouse(body)
        for b, w in want.items():
            p.seen.clear()
            p.press9(b)
            ok(p.what() == w, f"{b}: {p.what()}")
            ok(not p.game, f"{b}: the game saw {p.game[:2]}")
        p.press9("HOME")
        ok([g[1] for g in p.game] == ([1 << 17, 0]), f"Home stays Home: {p.game}")
        p.game.clear()
        p.trig = 0x3030
        p.run(20)
        left(p, .5, .5)
        right(p, -1, 0)
        p.run(40)
        p.sticks = FREE
        p.trig = 0
        p.run(20)
        ok(not p.game, f"sticks and triggers are not for the game: {p.game[:3]}")
        done(p)
        combo(p)
        ok(on(p) == 0, "off")
        p.seen.clear()
        p.game.clear()
        p.press9("A")
        left(p, .5, 0)
        p.run(30)
        p.sticks = FREE
        p.run(30)
        ok(
            p.what() == ([] if body is None else [("down", 4), ("up", 4)]),
            f"after the mouse the profile's own jobs are back: {p.what()}",
        )
        ok(
            [g[1] for g in p.game if g[1]] == ([1 << 13] if body is None else [])
            and any(g[2] != FREE[0] for g in p.game),
            f"after the mouse the game gets everything again: {p.game}",
        )
        done(p)
    # the profile is changed while the mouse is on, then off: the jobs of the new
    # profile must be right
    p = mouse(body9({"Game": {"A": (KEY, 0, 4)}, "Work": {"B": (KEY, 0, 30)}}))
    p.slot = 1
    p.run(100)
    p.press9("A")
    ok(p.what() == [("press", 0), ("let go", 0)], f"another profile, mouse on: {p.what()}")
    combo(p)
    p.seen.clear()
    p.game.clear()
    p.press9("A")
    p.press9("B")
    ok(
        p.what() == [("down", 30), ("up", 30)] and [g[1] for g in p.game] == [1 << 13, 0],
        f"new profile after the mouse: {p.what()} {p.game}",
    )
    done(p)
elif name == "Fast":  # quick fingers: nothing lost, nothing doubled, while the cursor moves
    ev = dict(A=("m", 0), X=("m", 1), L3=("m", 2), B=0x29, UP=0x52, RIGHT=0x4F, L4=("media",))
    for polls in (8, 1, 4):
        p = mouse(polls=polls)
        plan = []
        for b in ev:
            t = rnd.randrange(60)
            while t < 3000:
                d = rnd.choice((10, 14, 20, 30, 60, 120))
                plan += [(t, b, 1), (t + d, b, 0)]
                t += d + rnd.choice((45, 60, 100, 250))
        plan.sort(key=lambda x: x[0])
        t0 = p.t
        i = 0
        left(p, -.6, .4)
        while p.t - t0 < 3400:
            while i < len(plan) and plan[i][0] <= p.t - t0:
                (p.hold if plan[i][2] else p.free)(plan[i][1])
                i += 1
            p.run(1)
        p.sticks = FREE
        worst = 0
        for b, e in ev.items():
            want = [(t, s) for t, x, s in plan if x == b]
            got = (
                [(t - t0, int(v != 0)) for t, w, v in p.seen if w == "media"]
                if e == ("media",)
                else [
                    (t - t0, int(w == "press"))
                    for t, w, v in p.seen
                    if w in ("press", "let go") and v == e[1]
                ]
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
        ok(p.x < -1200 and p.y > 700, f"cursor moved on {p.x, p.y}")
        p.run(60)
        done(p)
        print(
            f"PC asks every {polls} ms: {len(plan)} changes, longest delay {worst} ms, cursor "
            f"{p.x, p.y}"
        )
elif name == "Move":  # speed of the cursor: every direction, every distance, slow and fast
    p = mouse()
    rows = []
    for k in range(48):
        r = rnd.choice((.05, .09, .12, .2, .35, .5, .7, .9, 1, 1))
        a = rnd.uniform(0, 2 * math.pi) if k % 3 else k * math.pi / 12
        f, b = rnd.choice(((1, ()), (1, ()), (.3008, ("LB",)), (1.8008, ("RB",))))
        T = rnd.choice((400, 800))
        for x in b:
            p.hold(x)
        p.run(40)
        p.x = p.y = 0
        t0 = p.m.clk
        left(p, r * math.cos(a), r * math.sin(a))
        p.run(T)
        p.sticks = FREE
        t = (p.m.clk - t0) / 16e6
        p.run(40)
        for x in b:
            p.free(x)
        v = 1400 * f * curve(r)
        wx, wy = v * math.cos(a) * t, v * math.sin(a) * t
        tol = 2.5 + .02 * v * t
        ok(
            abs(p.x - wx) <= tol and abs(p.y - wy) <= tol,
            f"push {r}, {math.degrees(a):.0f} degrees, x{f}: {p.x, p.y} wanted {wx:.0f}, {wy:.0f}",
        )
        rows.append((r, f, round(math.hypot(p.x, p.y) / t)))
    print("push, factor, steps for one second:", sorted(set(rows))[::4])
    ok(not p.game, "game")
    # resting sticks tremble a little: the cursor and the wheel must stand still
    p.x = p.y = 0
    p.seen.clear()
    for _ in range(1500):
        left(p, rnd.uniform(-.06, .06), rnd.uniform(-.06, .06))
        right(p, rnd.uniform(-.06, .06), rnd.uniform(-.06, .06))
        p.run(1)
    p.sticks = FREE
    p.run(20)
    ok(p.what() == [], f"resting sticks: {p.what()[:5]}")
    # a real hand never holds the stick exactly straight: pushed one way, it
    # trembles a little to both sides
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, -.7), (-.7, -.7), (-.4, 0), (0, -.4)):
        p.x = p.y = 0
        t0 = p.m.clk
        far = 0
        for _ in range(400):
            ax, ay = p.x, p.y
            left(p, x + rnd.uniform(-.02, .02), y + rnd.uniform(-.02, .02))
            p.run(1)
            far = max(far, abs(p.x - ax), abs(p.y - ay))
        p.sticks = FREE
        t = (p.m.clk - t0) / 16e6
        p.run(30)
        v = 1400 * curve(math.hypot(x, y)) * t / math.hypot(x, y)
        ok(
            abs(p.x - v * x) <= 12 + .03 * v and abs(p.y - v * y) <= 12 + .03 * v and far <= 14,
            f"trembling {x, y}: {p.x, p.y} wanted {v * x:.0f}, {v * y:.0f}, longest jump {far}",
        )
    # there and back the same way: no drift
    p.x = p.y = 0
    for _ in range(12):
        for s in (1, -1):
            left(p, .43 * s, -.31 * s)
            p.run(150)
            p.sticks = FREE
            p.run(20)
    ok(abs(p.x) <= 4 and abs(p.y) <= 4, f"there and back: {p.x, p.y}")
    done(p)
    # a corner: a stick that gives full values on both axes is not faster than straight ahead
    p.x = p.y = 0
    t0 = p.m.clk
    p.sticks = (0xFFFF0000, FREE[1])
    p.run(500)
    p.sticks = FREE
    t = (p.m.clk - t0) / 16e6
    p.run(30)
    ok(
        abs(math.hypot(p.x, p.y) - 1400 * t) < 30 and abs(p.x - p.y) <= 3 and p.x > 0,
        f"corner {p.x, p.y} in {t:.2f} s",
    )
    p.x = p.y = 0
    for s in (0x00000000, 0xFFFFFFFF, 0x0000FFFF, 0xFFFF0000):
        p.sticks = (s, s)
        p.run(50)
        p.sticks = FREE
        p.run(20)
    # drag: button down, move, button up, in this order for the PC
    p.seen.clear()
    p.hold("A")
    p.run(50)
    left(p, .8, 0)
    p.run(200)
    p.sticks = FREE
    p.run(40)
    p.free("A")
    p.run(40)
    w = p.what()
    ok(
        w[0] == ("press", 0)
        and w[-1] == ("let go", 0)
        and all(x[0] == "move" for x in w[1:-1])
        and len(w) > 10,
        f"drag {w[:3]} {w[-2:]}",
    )
    done(p)
elif name == "Wheel":
    p = mouse()
    tab = []
    for y in (.15, .3, .5, .75, 1, -.15, -.5, -1):
        p.seen.clear()
        t0 = p.t
        right(p, 0, y)
        p.run(3000)
        p.sticks = FREE
        p.run(60)
        w = [v for _, k, v in p.seen if k == "wheel"]
        s = sum(w)
        want = 10 * curve(abs(y)) * 3 + .75
        ok(
            abs(abs(s) - want) <= 1.05 and s * y <= 0,
            f"push {y}: {s} steps, wanted about {want:.1f}",
        )
        ok(
            all(a[1] == "wheel" for a in p.seen) and all(abs(v) == 1 for v in w),
            f"one step at a time {w[:9]}",
        )
        tab.append((y, s, p.seen[0][0] - t0 if p.seen else None))
    print("push (+ down), steps in 3 s, first after ms:", tab)
    ok(tab[4][2] < 45, "the first step comes early")
    p.seen.clear()
    right(p, 1, 0)
    p.run(1000)
    p.sticks = FREE
    p.run(40)
    ok(p.what() == [], f"sideways only: {p.what()[:4]}")
    p.seen.clear()
    right(p, 0, 1)
    left(p, 1, 0)
    p.run(1000)
    p.sticks = FREE
    p.run(40)
    ok(
        9 <= -sum(v for _, k, v in p.seen if k == "wheel") <= 12 and p.x > 1200,
        f"both sticks: {p.x}",
    )
    done(p)
elif name == "Combo":
    # the four in every order: once on, once off, one vibration each, no percentage
    # from the same press, nothing changed for the game
    orders = [
        o for i, o in enumerate(itertools.permutations((SQUARE, STAR, PR, PL))) if i % 4 == num
    ]
    for o in orders:
        for fast in (1, 0):
            p = UsbPad(dump, img, mode=8, pct=64, settle=100)
            v0 = 0
            for turn in (1, 0):
                b = 0
                p.game.clear()
                t0 = p.ms
                for x in o:
                    b |= x
                    p.buttons = b
                    p.run(rnd.randrange(1, 12) if fast else rnd.randrange(12, 90))
                p.run(rnd.randrange(60, 200))
                ok(on(p) == turn, f"{[hex(x) for x in o]}: state {on(p)} instead of {turn}")
                f = felt(p, t0)
                ok(f == [BUZZ], f"vibration {f}")
                q = [PR, PL]
                rnd.shuffle(q)
                for x in q:
                    b &= ~x
                    p.buttons = b
                    p.run(rnd.randrange(1, 60))
                p.run(90)
                looks = {ring(f) for f in p.run(400)}
                ok(
                    looks <= {" ".join(["." * 12] * 2)},
                    f"Square + Star still down after the combination: no percentage {looks}",
                )
                q = [SQUARE, STAR]
                rnd.shuffle(q)
                b &= ~q[0]
                p.buttons = b
                p.run(rnd.randrange(35, 90))
                b |= q[0]
                p.buttons = b
                p.run(150)
                ok(
                    ring(p.s.frames[-1]) != " ".join(["." * 12] * 2),
                    "pressed anew: the percentage shows",
                )
                p.buttons = q[1] if rnd.random() < .5 else 0
                p.run(40)
                p.buttons = 0
                p.run(200)
                ok(on(p) == turn, "stays")
                ok(p.mode == 8, f"light mode {p.mode}")
                late = {x[1] for x in p.game if x[1] & (PR | PL | STAR)}
                ok(
                    not late
                    or o.index(SQUARE) + o.index(STAR) > 1
                    or late == {STAR} and o[0] == STAR,
                    f"the game got {[hex(x) for x in late]}",
                )
            p.press9("A")
            ok([g[1] for g in p.game][-2:] == [1 << 13, 0], "game again")
            done(p)
            ok(not p.notes, f"{p.notes}")
elif name == "After":
    # the corrected thing: after the permanent percentage and after the settings,
    # the same press never shows the percentage
    DARK = " ".join(["." * 12] * 2)
    for mode in ((8, 2, 3, 4)[num],):
        for extra, flag, third in ((L4 | R4, 0x10, (L4, R4)), (PAIR, 0x11, (PAIR,))):
            for pct in (64, 9):
                # b: the same mode where nothing is pressed
                a, b = (
                    UsbPad(dump, img, mode=mode, pct=pct, settle=300),
                    UsbPad(dump, img, mode=mode, pct=pct, settle=300),
                )
                combo(a, BOTH | extra, 200, 300)
                ok(a.b(flag) == 1, "inside")
                a.buttons = BOTH | extra
                a.run(150)
                ok(a.b(flag) == 0, "left")
                q = list(third)
                rnd.shuffle(q)
                k = BOTH | extra
                for x in q:
                    k &= ~x
                    a.buttons = k
                    a.run(rnd.randrange(1, 70))
                a.run(700)
                f = a.run(2500)
                b.run(6500)
                ga, gb = (
                    {tuple(map(tuple, x)) for x in f}, {tuple(map(tuple, x)) for x in b.s.frames}
                )
                new = ga - gb
                ok(
                    len(new) <= (6 if mode == 3 else 0),
                    f"mode {mode} at {pct}, {hex(extra)}: Square + Star still down, new pictures "
                    f"{[ring(x) for x in list(new)[:3]]}",
                )
                ok(a.mode == mode, f"mode {a.mode}")
                a.buttons = STAR
                a.run(80)
                a.buttons = BOTH
                a.run(200)
                ok(
                    ring(a.s.frames[-1]) not in {ring(x) for x in b.s.frames[-90:]}
                    and a.m.ram[0x7F0C],
                    "pressed anew: percentage",
                )
                a.buttons = 0
                a.run(400)
                ok(a.mode == mode, "and gone")
                done(a)
elif name == "Page":
    # page 2 is a switch, the profile lights count the pages, page 1 at 100 looks different
    lit = {}
    S0 = controller_sim.Second

    class S2(S0):
        def st(self, a, v, n_):
            port, off = a & ~0xFF, a & 0xFF
            if port in (0x40010C00, 0x40011000) and off in (0x10, 0x14, 0x20):
                for b in (11, 14, 15):
                    if v >> b & 1:
                        lit[(id(self), port, b)] = off != 0x14
            return super().st(a, v, n_)

    controller_sim.Second = S2
    on_ = lambda p: sum(v for k, v in lit.items() if k[0] == id(p.s))
    RED, GRN, DR, DG = (100, 0, 0), (0, 90, 0), (5, 7, 7), (7, 5, 7)
    for mode in (2, 3, 4, 8):
        for prof in (False, True):
            p = UsbPad(dump, img, mode=mode, pct=64, settle=200)
            p.flags = (1, 1, 1) if prof else (0, 0, 0)
            p.slot = rnd.randrange(3)
            p.run(200)
            base = p.slot + 1 if prof else 0
            ok(on_(p) == base, f"profile lights before: {on_(p)}")
            combo(p, BOTH | PAIR, 150, 200)
            see = lambda: [tuple(x) for x in p.s.frames[-1]]
            page1 = see()
            ok(page1 == [GRN] * 24 and on_(p) == 1, f"page 1 at 100: {on_(p)} {page1[:2]}")
            p.press9("RIGHT", ms=60, after=200)
            ok(
                see() == [DR] * 12 + [RED] * 12 and on_(p) == 2,
                f"page 2 on: {on_(p)} {see()[::12]}",
            )
            p.press9("UP", ms=60, after=200)
            ok(
                see() == [GRN] * 12 + [DG] * 12 and on_(p) == 2,
                f"page 2 off: {on_(p)} {see()[::12]}",
            )
            ok(see() != page1, "differs from page 1")
            p.press9("RIGHT", ms=60, after=200)
            ok(set(see()) == {(0, 0, 0)} and on_(p) == 3, f"page 3 locked: {on_(p)}")
            p.press9("RIGHT", ms=60, after=200)
            ok(on_(p) == 1 and see() == page1, "page 1 again")
            p.press9("LEFT", ms=60, after=100)
            p.press9("LEFT", ms=60, after=200)
            p.press9("DOWN", ms=60, after=200)
            ok(see() == [DR] * 12 + [RED] * 12 and on_(p) == 2, "switched on again")
            combo(p, BOTH | PAIR, 150, 500)
            ok(on_(p) == base, f"profile lights afterwards: {on_(p)}")
            ok(p.mode == mode, "light mode")
            done(p)
elif name == "Speed":
    # LB + RB + D-pad: 12 speeds, limits can be felt, kept after switching off, old
    # records mean the middle one
    p = mouse()
    ok(p.b(0x0D) == 5, "middle")
    p.hold("LB")
    p.hold("RB")
    p.run(40)
    t0 = p.ms
    for i in range(6, 12):
        p.press9("UP", ms=60, after=60)
        ok(p.b(0x0D) == i, f"{p.b(0x0D)}")
    ok(felt(p, t0) == [], "no vibration on the way")
    p.press9("UP", ms=60, after=60)
    ok(p.b(0x0D) == 11 and felt(p, t0) == [LIMIT], f"limit {felt(p, t0)}")
    ok(p.what() == [], f"no arrow keys meanwhile {p.what()}")
    p.hold("DOWN")
    p.run(60)
    p.free("LB")
    p.run(100)
    ok(p.what() == [], f"an arrow that was held does not start afterwards {p.what()}")
    p.free("DOWN")
    p.free("RB")
    p.run(60)
    ok(p.b(0x0D) == 10, "one down")

    def speed(p):
        p.x = 0
        t = p.m.clk
        left(p, 1, 0)
        p.run(500)
        p.sticks = FREE
        t = (p.m.clk - t) / 16e6
        p.run(40)
        return p.x / t

    ok(abs(speed(p) - SPEEDS[10]) < SPEEDS[10] * .02, f"{speed(p)}")
    w = len(p.m.spi.writes)
    combo(p)
    ok(len(p.m.spi.writes) == w + 1, "saved once when the mouse goes off")
    q = again9(p, settle=60)
    ok(
        q.b(0x0D) == 10 and q.setting() == (100, 3) and on(q) == 0,
        f"after switching on again: speed {q.b(0x0D)} settings {q.setting()} mouse {on(q)}",
    )
    combo(q)
    q.hold("LB")
    q.hold("RB")
    q.run(40)
    t0 = q.ms
    for i in range(9, -1, -1):
        q.press9("DOWN", ms=60, after=60)
        ok(q.b(0x0D) == i, f"{q.b(0x0D)}")
    q.press9("DOWN", ms=60, after=60)
    ok(q.b(0x0D) == 0 and felt(q, t0) == [LIMIT], "lower limit")
    q.free("LB")
    q.free("RB")
    q.run(40)
    ok(abs(speed(q) - SPEEDS[0]) < 25, f"{speed(q)}")
    q.power = 3
    q.run(100)
    ok(on(q) == 0, "off when switched off")
    r = again9(q, settle=60, power=1) if False else again9(q, settle=60)
    ok(r.b(0x0D) == 0, f"kept when it was switched off with the mouse on: {r.b(0x0D)}")
    # a settings record of version 10: middle speed, settings kept; and version
    # 11's record with the middle speed is the same as version 10's
    a = UsbPad(dump, V10, settle=60)
    combo(a, BOTH | PAIR)
    a.press9("DOWN", ms=60)
    a.press9("RIGHT", ms=60)
    a.press9("UP", ms=60)
    combo(a, BOTH | PAIR)
    b = again9(a, settle=60)
    b.image = img
    b = again9(b, settle=60)
    ok(
        b.b(0x0D) == 5 and b.setting() == a.setting() == (95, 2),
        f"record of version 10: {b.b(0x0D)} {b.setting()} {a.setting()}",
    )
    c = UsbPad(dump, img, settle=60)
    combo(c, BOTH | PAIR)
    c.press9("DOWN", ms=60)
    c.press9("RIGHT", ms=60)
    c.press9("UP", ms=60)
    combo(c, BOTH | PAIR)
    ok(c.pages[0x4000:0x5000] == a.pages[0x4000:0x5000], "same record as version 10")
elif name == "Lost":  # no PC, a PC that goes away, dock, switched off, test mode, settings pages
    p = UsbPad(dump, img, cable_pc=0, settle=60)
    t0 = p.ms
    combo(p)
    ok(on(p) == 1 and felt(p, t0) == [BUZZ], "goes on first")
    p.run(3300)
    ok(
        on(p) == 0 and felt(p, t0) == [BUZZ, LIMIT],
        f"no PC: off by itself, can be felt {felt(p, t0)}",
    )
    p.game.clear()
    p.press9("A")
    left(p, 1, 0)
    p.run(30)
    p.sticks = FREE
    p.run(30)
    ok(len(p.game) >= 4, "the game works again")
    done(p)
    for what in ("cable", "short", "sleep", "power", "test", "dock", "page"):
        p = mouse()
        p.hold("A")
        left(p, .5, .5)
        p.run(100)
        t0 = p.ms
        ok(p.held() == [("mouse", 1)], "held")
        if what in ("cable", "short"):
            p.cable_pc = 0
        elif what == "sleep":
            p.asleep = 1
        elif what == "power":
            p.power = 3
        elif what == "test":
            p.test = 1
        elif what == "dock":
            p.power = 2
        else:
            p.buttons |= BOTH | PAIR
            p.run(80)
            p.buttons &= ~(BOTH | PAIR)
            p.run(200)
            ok(p.b(0x11) == 1 and not p.held(), f"settings: nothing held {p.held()}")
            x = p.x
            p.run(200)
            ok(p.x == x, "settings: the cursor stands still")
            p.game.clear()
            p.press9("UP")
            ok(not p.game and p.setting()[0] == 100, "D-pad belongs to the settings")
            p.buttons |= BOTH | PAIR
            p.run(80)
            p.buttons &= ~(BOTH | PAIR)
            p.run(100)
            ok(p.b(0x11) == 0 and on(p) == 1, "the mouse is still on")
            p.free("A")
            p.sticks = FREE
            p.run(40)
            p.seen.clear()
            p.press9("A")
            ok(p.what() == [("press", 0), ("let go", 0)], f"goes on {p.what()}")
            done(p)
            continue
        p.run(1000 if what == "short" else 3500)
        if what == "short":
            p.cable_pc = 1
            p.now = {1: bytes(8), 2: bytes(2), 3: 0}
            p.run(40)
            ok(on(p) == 1, "a short break: still on")
            ok(not p.held(), "a button held all the time waits")
            p.free("A")
            p.sticks = FREE
            p.run(20)
            p.seen.clear()
            p.press9("A")
            ok(p.what() == [("press", 0), ("let go", 0)], f"{p.what()}")
            done(p)
            continue
        ok(on(p) == 0, f"{what}: off")
        ok(what in ("cable", "sleep") or not p.held(), f"{what}: {p.held()}")
        p.cable_pc, p.asleep, p.power, p.test = 1, 0, 1, 0
        if what in ("cable", "sleep"):
            p.now = {1: bytes(8), 2: bytes(2), 3: 0} if what == "cable" else p.now
        p.run(200)
        p.free("A")
        p.sticks = FREE
        p.run(60)
        p.seen.clear()
        p.game.clear()
        p.press9("A")
        ok(
            p.what() == [] and [g[1] for g in p.game] == [1 << 13, 0],
            f"{what}: a normal controller again {p.what()} {p.game}",
        )
        done(p)
    # permanent percentage and mouse at the same time
    p = mouse(pct=64, mode=8)
    combo(p, BOTH | L4 | R4)
    ok(p.b(0x10) == 1 and on(p) == 1, "both on")
    look = p.look()
    left(p, 1, 0)
    p.run(300)
    p.sticks = FREE
    p.run(40)
    ok(p.x > 200 and p.look() == look and "G" in look, "percentage stays while the cursor moves")
    combo(p)
    ok(p.b(0x10) == 1 and on(p) == 0 and p.look() == look, "mouse off, percentage stays")
    done(p)
    # the time until the controller switches itself off does not run while a stick is pushed
    p = mouse()
    struct.pack_into("<H", p.m.ram, 0x5FE4, 500)
    left(p, .3, 0)
    p.run(5)
    ok(struct.unpack_from("<H", p.m.ram, 0x5FE4)[0] <= 1, "idle time, cursor")
    p.sticks = FREE
    struct.pack_into("<H", p.m.ram, 0x5FE4, 500)
    p.run(5)
    ok(struct.unpack_from("<H", p.m.ram, 0x5FE4)[0] >= 500, "resting: runs on")
    right(p, 0, -.3)
    p.run(5)
    ok(struct.unpack_from("<H", p.m.ram, 0x5FE4)[0] <= 1, "idle time, wheel")
    p.sticks = FREE
    p.run(60)
    done(p)
    # a PC that does not ask for a while: no big jump afterwards
    p = mouse()
    p.polls = 0
    left(p, 1, 0)
    right(p, 0, 1)
    p.run(1500)
    p.sticks = FREE
    p.polls = 8
    p.x = 0
    p.run(100)
    ok(p.x <= 230, f"after 1.5 s without questions: {p.x}")
    ok(-sum(v for _, k, v in p.seen if k == "wheel") <= 5, "wheel")
    done(p)
elif name == "Same":  # mouse never used: for the game, the PC and the vibration exactly version 10
    J = body9(
        {
            "Game": {b: (KEY, 0, 4 + i) for i, b in enumerate(("A", "L4", "PR", "PL", "RT", "LB"))},
            "Work": {"R4": (MACRO, 0, 0)},
        },
        [(2, [(MOVE, 3, 1), (KDOWN, 0, 9), (WAIT, 30), (KUP, 0, 9), (WAIT, 20)])],
    )
    J = J if num % 2 else None
    a, b = UsbPad(dump, V10, J, settle=100), UsbPad(dump, img, J, settle=100)
    for k in range(330):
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
                    BOTH | PR,
                )
            )
            & ~HOME
        )
        t = rnd.choice((0, 0, 0xFF, 0x3080))
        w = rnd.choice((5, 20, 60, 150))
        sl = rnd.randrange(3) if rnd.random() < .1 else a.slot
        s = rnd.choice((FREE, FREE, (rnd.getrandbits(32), rnd.getrandbits(32))))
        if v & MOUSE4 == MOUSE4:
            v &= ~PL
        for p in (a, b):
            p.buttons, p.trig, p.slot, p.sticks = v, t, sl, s
            p.run(w)
    for p in (a, b):
        p.buttons = p.trig = 0
        p.sticks = FREE
        p.run(200)
    ok([g[1:] for g in a.game] == [g[1:] for g in b.game], f"game {len(a.game)} {len(b.game)}")
    ok(max([abs(x[0] - y[0]) for x, y in zip(a.game, b.game)] or [0]) <= 1, "at the same moment")
    ok(a.what() == b.what(), f"PC {len(a.seen)} {len(b.seen)}")
    ok(felt(a) == felt(b), "vibration")
    ok(a.notes == b.notes and a.pages == b.pages and a.mode == b.mode, "notes, settings")
    print(
        "game states", len(a.game), "PC", len(a.seen), "vibrations", len(felt(a)), "pictures",
        len(a.s.frames)
    )
    lows.append(b.m.minsp)
elif name == "Look":
    # everything that shows light, except page 2 and a combination that is only
    # half let go: picture by picture the same as version 10
    mode = (2, 3, 4, 8)[num % 4]
    pct = (64, 100, 17, 5, 50, 33)[num % 6]
    a, b = (
        UsbPad(dump, V10, mode=mode, pct=pct, settle=100),
        UsbPad(dump, img, mode=mode, pct=pct, settle=100),
    )
    acts = {}

    def both(bits, ms, after=0):
        for p in (a, b):
            p.buttons = bits
            p.run(ms)
            p.buttons = 0
            if after:
                p.run(after)

    UP_, DN, LF, RT_ = 1 << 9, 1 << 8, 1 << 7, 1 << 6
    for k in range(60):
        what = rnd.choice(("game", "game", "show", "tap", "adjust", "perm", "set", "pct"))
        acts[what] = acts.get(what, 0) + 1
        if what == "game":
            both(
                rnd.getrandbits(32)
                & sum(1 << x for x in BIT.values())
                & ~(HOME | STAR | SQUARE | PAIR | PROF),
                rnd.choice((20, 100, 400)),
                40,
            )
        elif what == "show":
            both(BOTH, rnd.choice((60, 300, 900)), 250)
        elif what == "tap":
            both(STAR, 60, 350)
        elif what == "adjust":
            both(STAR, 40)
            both(STAR | rnd.choice((UP_, DN, LF, RT_)), rnd.choice((60, 300)), 300)
        elif what == "perm":
            both(BOTH | L4 | R4, 150, rnd.choice((200, 900)))
        elif what == "pct":
            a.pct = b.pct = rnd.choice((100, 88, 51, 50, 21, 20, 9, 3))
            both(0, 300)
        else:
            both(BOTH | PAIR, 150, 200)
            p1 = rnd.random() < .5
            for _ in range(rnd.randrange(1, 5)):
                both(rnd.choice((UP_, DN)), 60, 90)
            if not p1:  # to the left: from page 1 straight to page 3
                both(LF, 60, 200)
                both(rnd.choice((UP_, DN)), 60, 700)
            ok(b.b(0x11) in ((1,) if p1 else (3,)), "page")
            both(BOTH | PAIR, 150, 250)
        if len(a.s.frames) != len(b.s.frames) or a.s.frames != b.s.frames:
            i = next((i for i, (x, y) in enumerate(zip(a.s.frames, b.s.frames)) if x != y), -1)
            ok(
                False,
                f"step {k} {what}: picture {i} of {len(a.s.frames)} {len(b.s.frames)}: "
                f"{ring(a.s.frames[i])} | {ring(b.s.frames[i])}",
            )
            break
    ok(
        a.mode == b.mode and a.setting() == b.setting() and felt(a) == felt(b),
        "mode, settings, vibration",
    )
    print("pictures", len(a.s.frames), "different ones", len({ring(f) for f in a.s.frames}), acts)
    lows.append(b.m.minsp)
elif name == "Fuzz":
    # anything at any time, with the mouse going on and off: never a crash, at the
    # end nothing held and everything works
    J = body9(
        {
            "Game": {b: (KEY, 0, 4 + i) for i, b in enumerate(("A", "L4", "PR", "RT"))},
            "Work": {"R4": (MACRO, 0, 0)},
        },
        [(2, [(MOVE, 3, 1), (KDOWN, 0, 9), (WAIT, 30), (KUP, 0, 9), (WAIT, 20)])],
    )
    p = UsbPad(dump, img, J, settle=100, polls=rnd.choice((1, 4, 8)))
    used = 0
    for k in range(420):
        r = rnd.random()
        if r < .12:
            p.buttons = MOUSE4
        elif r < .2:
            p.buttons = rnd.choice(
                (BOTH, BOTH | PAIR, BOTH | L4 | R4, MOUSE4 | L4 | R4, 0xC00, 0xE00, 0xD00)
            )
        elif r < .24:
            p.cable_pc ^= 1
            p.now = {1: bytes(8), 2: bytes(2), 3: 0}
        elif r < .27:
            p.asleep ^= 1
        elif r < .3:
            p.power = rnd.choice((1, 1, 2, 3))
        elif r < .33:
            p.slot = rnd.randrange(3)
        elif r < .35:
            p.test ^= 1
        else:
            p.buttons = rnd.choice(
                (
                    0,
                    0,
                    rnd.getrandbits(32) & sum(1 << x for x in BIT.values()) & ~HOME,
                    1 << rnd.choice([v for b, v in BIT.items() if b != "HOME"]),
                )
            )
        p.trig = rnd.choice((0, 0, rnd.getrandbits(16)))
        p.sticks = rnd.choice(
            (FREE, (rnd.getrandbits(32), rnd.getrandbits(32)), (raw(1, 0), FREE[0]))
        )
        g = len(p.game)
        m0 = on(p)
        p.run(rnd.choice((3, 20, 60, 150)))
        used += on(p)
        if m0 and on(p):
            ok(
                all(
                    not x[1] & ~(HOME | STAR | SQUARE | PAIR | PROF) and x[2:] == FREE + (0,)
                    for x in p.game[g + 1:]
                ),
                f"mouse on: the game saw {p.game[g + 1:][:2]}",
            )
    p.buttons = p.trig = 0
    p.sticks = FREE
    p.power, p.test, p.asleep, p.cable_pc = 1, 0, 0, 1
    p.run(300)
    if p.b(0x11):
        combo(p, BOTH | PAIR)
    if p.b(0x10):
        combo(p, BOTH | L4 | R4)
    if on(p):
        combo(p)
    p.slot = 0
    p.run(150)
    ok(not p.held() and not p.bad and not p.m.early, f"held {p.held()} {p.bad[:2]} {p.m.early[:2]}")
    p.seen.clear()
    p.game.clear()
    p.press9("A")
    p.press9("B")
    ok(
        p.what() == [("down", 4), ("up", 4)] and [g[1] for g in p.game] == [1 << 12, 0],
        f"normal again {p.what()} {p.game}",
    )
    combo(p)
    p.seen.clear()
    p.press9("A")
    ok(p.what() == [("press", 0), ("let go", 0)], f"mouse again {p.what()}")
    ok(all(0x2C000 <= a < 0x31000 for a, _ in p.m.spi.writes) and not p.m.spi.bad, "flash memory")
    lows.append(p.m.minsp)
    print("mouse on in", used, "of 420 rounds, reports", len(p.seen))
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
