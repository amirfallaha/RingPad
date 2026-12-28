"""Mouse mode without a cable: controller, dongle and PC together.

usage: test_mouse_wireless.py <controller backup> <program> <dongle backup> <dongle program> <group>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import struct
import math
import pathlib

import locations
from radio_sim import *

PD, PI, DD, DI, group = sys.argv[1:6]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
fails = []
n = 0
rnd = random.Random(num * 13 + 5)
lows = [1 << 32] * 3
T0 = time.time()
vlog = []
FREE = (0x7FFF7FFF, 0x7FFF7FFF)
PR, PL = 1 << 25, 1 << 26
MOUSE4 = BOTH | PR | PL
LIMIT, BUZZ = (25, 25, 20), (0x3C, 0x3C, 0x14)


def _v(m, pc):
    vlog.append(tuple(m.r[i] & 255 for i in range(3)))
    m.r[13] -= 8
    m.st(m.r[13], m.r[4], 4)
    m.st(m.r[13] + 4, m.r[14], 4)
    return 0x12222


HOOKS[0x12220] = _v


def felt():
    return [v for v in vlog if v != (0, 0, 0)]


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", str(text)[:420])


def new(body=None, di=0, **kw):
    return Pair(PD, PI, DD, DI if di == 0 else di, body, **{**dict(seed=num + 1, settle=450), **kw})


def done(q):
    ok(
        not q.h.bad and not [e for e in q.d.early if e[0] == 2],
        f"reports {q.h.bad[:3]} written too early {q.d.early[:3]}",
    )
    ok(not q.h.held(), f"still held on the PC: {q.h.held()}")
    for i, v in enumerate((q.p.m.minsp, q.d.minsp, q.d.irqlow)):
        lows[i] = min(lows[i], v)


def clear(q):
    q.h.seen.clear()
    q.h.pads.clear()
    q.h.x = q.h.y = 0


def on(q):
    return q.p.b(0x0A)


def raw(x, y):
    f = lambda v: max(0, min(0xFFFF, 0x7FFF + round(v * 32768)))
    return f(-x) | f(y) << 16


def left(q, x, y):
    q.p.sticks = (raw(x, y), q.p.sticks[1])


def right(q, x, y):
    q.p.sticks = (q.p.sticks[0], raw(x, y))


def combo(q, bits=MOUSE4, ms=150, after=250):
    q.p.buttons = bits
    q.run(ms)
    q.p.buttons = 0
    q.run(after)


def curve(r):
    return max(0, (min(r, 1) - .0997) / .9003) ** 2


def mouse(*a, **kw):
    q = new(*a, **kw)
    ok(q.linked(), "connected")
    combo(q)
    ok(on(q) == 1, "on")
    clear(q)
    return q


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
    q = mouse(None if num == 0 else body9({"Game": {b: (KEY, 0, 4) for b in BIT}}))
    for b, w in want.items():
        clear(q)
        q.press(b)
        ok(q.h.what() == w, f"{b}: {q.h.what()}")
        ok(not q.h.pads, f"{b}: the game saw {q.h.pads[:2]}")
    clear(q)
    left(q, .5, .5)
    right(q, -1, 0)
    q.p.trig = 0x3030
    q.run(60)
    q.p.sticks = FREE
    q.p.trig = 0
    q.run(60)
    ok(not q.h.pads, f"sticks and triggers are not for the game {q.h.pads[:2]}")
    done(q)
    combo(q)
    ok(on(q) == 0, "off")
    clear(q)
    q.press("A")
    ok(
        q.h.what() == ([] if num == 0 else [("down", 4), ("up", 4)])
        and len(q.h.pads) == (2 if num == 0 else 0),
        f"afterwards {q.h.what()} {len(q.h.pads)}",
    )
    left(q, .9, 0)
    q.run(60)
    q.p.sticks = FREE
    q.run(60)
    ok(q.h.x == 0 and q.h.pads, "the stick belongs to the game again")
    done(q)
elif name == "Ring":  # version 12: the blue ring without a cable, and the cursor really gets faster
    q = mouse()
    LR = 0xC00
    q.p.buttons = LR
    q.run(80)
    st = []
    for i in range(3):
        q.p.buttons = LR | 1 << 9
        q.run(60)
        q.p.buttons = LR
        q.run(140)
        f = [tuple(x) for x in q.p.s.frames[-1]]
        st.append(sum(x == (0, 0, 100) for x in f[:12]))
        ok(
            set(f[:12]) == {(0, 0, 100), (7, 7, 5)} and (0, 0, 100) not in f[12:],
            f"blue ring {f[:12]}",
        )
    ok(st == [7, 8, 9], f"lamps {st}")
    ok(not [w for w in q.h.what() if w[0] in ("down", "up")], "no arrow keys")
    q.p.buttons = 0
    q.run(400)
    ok((0, 0, 100) not in [tuple(x) for x in q.p.s.frames[-1]], "gone")
    clear(q)
    left(q, 1, 0)
    q.run(600)
    q.p.sticks = FREE
    q.run(80)
    ok(1400 * 1.2 ** 3 * .5 < q.h.x < 1400 * 1.2 ** 3 * .68, f"cursor {q.h.x}")
    done(q)
elif name == "Start":
    # how long until the cursor moves, when no button has a PC job (the dongle must
    # be greeted first)
    for k in range(3):
        q = new(seed=k + num * 3 + 1, settle=450 + rnd.randrange(300))
        clear(q)
        left(q, 1, 0)
        q.p.buttons = MOUSE4
        t0 = q.p.t
        q.run(150)
        q.p.buttons = 0
        for _ in range(3000):
            q.run(1)
            if q.h.x:
                break
        t = q.p.t - t0
        ok(q.h.x and t < 1500, f"first movement after {t} ms")
        q.run(3500)
        ok(on(q) == 1, "stays on")
        q.p.sticks = FREE
        q.run(60)
        print("first movement after", t, "ms")
        done(q)
elif name == "Fast":  # quick fingers while the cursor moves, also with a bad connection
    ev = dict(A=("m", 0), X=("m", 1), L3=("m", 2), B=0x29, UP=0x52, RIGHT=0x4F, L4=("media",))
    loss = (0, .05, .15, .3)[num % 4]
    polls = (8, 8, 1, 4)[num % 4]
    q = mouse(keyboard=polls)
    q.loss = loss
    plan = []
    q.d.fine = (0xF000, 0xF300)
    for b in ev:
        t = rnd.randrange(60)
        while t < 5000:
            d = rnd.choice((20, 30, 40, 60, 120))
            plan += [(t, b, 1), (t + d, b, 0)]
            t += d + rnd.choice((60, 90, 150, 300))
    plan.sort(key=lambda x: x[0])
    t0 = q.p.t
    i = 0
    c0 = q.p.m.clk
    left(q, -.6, .4)
    while q.p.t - t0 < 5600:
        while i < len(plan) and plan[i][0] <= q.p.t - t0:
            (q.p.hold if plan[i][2] else q.p.free)(plan[i][1])
            i += 1
        q.run(1)
    q.p.sticks = FREE
    T = (q.p.m.clk - c0) / 16e6
    q.run(200)
    total = []
    for b, e in ev.items():
        want = [(t, s) for t, x, s in plan if x == b]
        got = (
            [(t - t0, int(v != 0)) for t, w, v in q.h.seen if w == "media"]
            if e == ("media",)
            else [
                (t - t0, int(w == "press"))
                for t, w, v in q.h.seen
                if w in ("press", "let go") and v == e[1]
            ]
            if isinstance(e, tuple)
            else [
                (t - t0, int(w == "down")) for t, w, v in q.h.seen if w in ("down", "up") and v == e
            ]
        )
        ok(
            [s for _, s in got] == [s for _, s in want],
            f"{b}: {len(want)} changes, the PC saw {len(got)}",
        )
        total += [g[0] - w[0] for g, w in zip(got, want)]
    total.sort()
    v = 1400 * curve(math.hypot(.6, .4)) * T
    r = math.hypot(.6, .4)
    wx, wy = -v * .6 / r, v * .4 / r
    ok(
        abs(q.h.x - wx) < 6 + .02 * v and abs(q.h.y - wy) < 6 + .02 * v,
        f"cursor {q.h.x, q.h.y} wanted {wx:.0f}, {wy:.0f}",
    )
    ok(total and total[len(total) // 2] <= 35, "usual delay")
    ok(not q.h.pads, f"the game saw {q.h.pads[:3]}")
    done(q)
    print(
        f"loss {loss:.0%}, PC asks every {polls} ms: {len(plan)} changes, delay usual "
        f"{total[len(total) // 2]} ms, 95 % under {total[len(total) * 95 // 100]} ms, longest "
        f"{total[-1]} ms, cursor {q.h.x, q.h.y}"
    )
elif name == "Move":
    loss = (0, .1, .3)[num % 3]
    q = mouse(keyboard=(8, 1, 4)[num % 3])
    q.loss = loss
    gaps = []
    for k in range(20):
        r = rnd.choice((.05, .2, .35, .5, .7, .9, 1, 1))
        a = rnd.uniform(0, 2 * math.pi)
        f, b = rnd.choice(((1, ()), (1, ()), (.3008, ("LB",)), (1.8008, ("RB",))))
        T = rnd.choice((300, 500))
        for x in b:
            q.p.hold(x)
        q.run(50)
        clear(q)
        t0 = q.p.m.clk
        left(q, r * math.cos(a), r * math.sin(a))
        q.run(T)
        q.p.sticks = FREE
        t = (q.p.m.clk - t0) / 16e6
        q.run(120)
        for x in b:
            q.p.free(x)
        v = 1400 * f * curve(r)
        wx, wy = v * math.cos(a) * t, v * math.sin(a) * t
        tol = 3 + .02 * v * t
        ok(
            abs(q.h.x - wx) <= tol and abs(q.h.y - wy) <= tol,
            f"push {r}, {math.degrees(a):.0f} degrees, x{f}: {q.h.x, q.h.y} wanted {wx:.0f}, "
            f"{wy:.0f}",
        )
        m = [e[0] for e in q.h.seen if e[1] == "move"]
        gaps += [y - x for x, y in zip(m, m[1:])] if v > 400 else []
    gaps.sort()
    clear(q)
    right(q, 0, 1)
    q.run(2000)
    q.p.sticks = FREE
    q.run(150)
    w = -sum(e[2] for e in q.h.seen if e[1] == "wheel")
    ok(19 <= w <= 22, f"wheel {w}")
    print(
        f"loss {loss:.0%}: time between two movements usual {gaps[len(gaps) // 2]} ms, 95 % under "
        f"{gaps[len(gaps) * 95 // 100]} ms, longest {gaps[-1]} ms"
    )
    ok(gaps[len(gaps) // 2] <= 12, "smooth")
    done(q)
elif name == "Click":
    # normal use: single clicks and keys while the cursor moves. How late are they?
    q = mouse()
    q.loss = (0, .1)[num % 2]
    out = {}
    for mv in (0, 1):
        late = []
        for k in range(45):
            q.p.sticks = (raw(math.cos(k) * mv, math.sin(k) * mv), FREE[1])
            q.run(rnd.randrange(30, 60))
            b, e = rnd.choice(
                (
                    ("A", ("press", 0)),
                    ("X", ("press", 1)),
                    ("B", ("down", 0x29)),
                    ("L4", ("media", 0x224)),
                )
            )
            clear(q)
            t0 = q.p.t
            q.press(b, ms=50, after=60)
            h = [t for t, *w in q.h.seen if tuple(w) == e]
            ok(len(h) == 1, f"{b}: {q.h.what()[:6]}")
            late += [x - t0 for x in h]
        late.sort()
        out[mv] = late
    q.p.sticks = FREE
    q.run(80)
    print(
        "click delay, cursor at rest: usual", out[0][22], "longest", out[0][-1],
        "ms | cursor moving: usual", out[1][22], "longest", out[1][-1], "ms"
    )
    ok(out[1][22] <= 16 and out[1][-1] <= 60, "delay")
    done(q)
elif name == "Lost":
    # the original dongle: does not take a mouse. Off by itself after three seconds
    q = new(None, None)
    vlog.clear()
    combo(q)
    ok(on(q) == 1 and felt() == [BUZZ], f"goes on first {felt()}")
    q.run(3400)
    ok(on(q) == 0 and felt() == [BUZZ, LIMIT], f"original dongle: off by itself {felt()}")
    clear(q)
    q.press("A")
    ok(len(q.h.pads) == 2 and q.h.what() == [], "the game works")
    done(q)
    # short and long breaks of the connection, any moment
    for k, dead in enumerate((120, 400, 900, 1800, 5000)):
        vlog.clear()
        q = mouse(seed=k + 1 + num)
        q.p.hold("A")
        left(q, 1, .2)
        q.run(300 + rnd.randrange(40))
        ways = ({0, 1}, {0}, {1})[(k + num) % 3]
        q.block = lambda way, s=ways: way in s
        t0 = q.p.t
        q.run(dead)
        if dead >= 900:
            ok(not q.h.held(), f"connection gone for {dead} ms: {q.h.held()}")
            last = max((t for t, *_ in q.h.seen), default=0) - t0
            ok(last < 650, f"nothing more after {last} ms")
        q.p.free("A")
        q.p.sticks = FREE
        x = q.h.x
        q.block = None
        q.run(3500 if dead > 900 else 500)
        if q.p.off:
            q.p = q.radio(again9(q.p, cable_pc=0, settle=0))
            q.run(1500)
            print("(it had switched itself off without a dongle, as the original does)")
        ok(q.linked(), "connected again")
        ok(abs(q.h.x - x) <= 230, f"no jump after the break: {q.h.x - x}")
        ok(not q.h.held(), f"after {dead} ms: {q.h.held()}")
        s = on(q)
        if dead <= 900:
            ok(s == 1, f"still on after {dead} ms")
        if not s:
            combo(q)
        clear(q)
        q.press("A")
        left(q, 1, 0)
        q.run(100)
        q.p.sticks = FREE
        q.run(80)
        ok(
            [e for e in q.h.what() if e[0] != "move"] == [("press", 0), ("let go", 0)]
            and q.h.x > 60,
            f"works again after {dead} ms: {q.h.what()[:4]} {q.h.x}",
        )
        print("break of", dead, "ms, way", ways, ": mouse", "still on" if s else "had gone off")
        done(q)
    # the controller is switched off while a button is held; the PC sleeps
    q = mouse()
    q.p.hold("A")
    left(q, .6, 0)
    q.run(100)
    ok(q.h.held() == [("mouse", 1)], "held")
    q.off = True
    q.run(700)
    ok(not q.h.held(), f"controller gone: {q.h.held()}")
elif name == "Mix":  # with a cable and back, and the profile changes on the way
    q = mouse(body9({"Game": {"A": (KEY, 0, 4)}, "Work": {"B": (KEY, 0, 30)}}))
    q.p.slot = 1
    q.run(300)
    clear(q)
    q.press("A")
    ok(q.h.what() == [("press", 0), ("let go", 0)], f"another profile {q.h.what()}")
    combo(q)
    clear(q)
    q.press("B")
    ok(q.h.what() == [("down", 30), ("up", 30)], f"new profile afterwards {q.h.what()}")
    combo(q, BOTH | L4 | R4)
    combo(q)
    ok(on(q) == 1 and q.p.b(0x10) == 1, "with the permanent percentage")
    clear(q)
    left(q, 1, 0)
    q.run(500)
    q.p.sticks = FREE
    q.run(80)
    ok(500 < q.h.x < 800, f"{q.h.x}")
    a = q.ask(0)
    ok(a and a[1][0] == 11 and a[1][20:22] == bytes([2, 0x39]), f"status {a}")
    done(q)
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stacks", *map(hex, lows), "| s",
    round(time.time() - T0, 1)
)
