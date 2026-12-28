"""Buttons as keyboard and mouse, and macros, without a cable: controller, dongle and PC together.

usage: test_pc_keys_wireless.py <controller backup> <program> <dongle backup> <dongle program>
<group>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import struct
import pathlib

from locations import DONGLE, old_version
from radio_sim import *
import radio_sim

PD, PI, DD, DI, group = sys.argv[1:6]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
V9 = old_version("v9")
fails = []
n = 0
rnd = random.Random(num * 7 + 5)
lows = [1 << 32] * 3
T0 = time.time()


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", str(text)[:420])


def new(body=None, pi=None, di=0, **kw):
    return Pair(PD, pi or PI, DD, DI if di == 0 else di, body, **{**dict(seed=num + 1), **kw})


def done(q, held=False):
    ok(
        not q.h.bad and not [e for e in q.d.early if e[0] == 2],
        f"reports {q.h.bad[:3]} written too early {q.d.early[:3]}",
    )
    held or ok(not q.h.held(), f"still held on the PC: {q.h.held()}")
    ok(q.d.patches in ([], PATCH), f"the dongle's program in the RAM: {q.d.patches}")
    for i, v in enumerate((q.p.m.minsp, q.d.minsp, q.d.irqlow)):
        lows[i] = min(lows[i], v)


def clear(q):
    q.h.seen.clear()
    q.h.pads.clear()
    q.h.x = q.h.y = 0


def games(q):
    return [b for _, b in q.h.pads]


def quick(seen, what):
    return [
        s
        for _, w, v in seen
        for s in (
            [1]
            if (w, v) == ("down", what) or (w, v) == ("press", what)
            else [0]
            if (w, v) in (("up", what), ("let go", what))
            else []
        )
    ]


XB = dict(A=0x1000, B=0x2000, X=0x4000, Y=0x8000, LB=0x100, RB=0x200)
ALL = list(BIT)
import importlib.util

_s = importlib.util.spec_from_file_location("dbuild", DONGLE / "build.py")
_b = importlib.util.module_from_spec(_s)
_s.loader.exec_module(_b)
_st = open(DD, "rb").read()[0x5000:0xEE00]
_img, _asm = _b.build(_st)
assert _img == open(DI, "rb").read(), "image and source differ"
_w = bytearray(_st[:0x2700])
_w[0x1CC2:0x1CC6] = b"".join(
    struct.pack("<H", h)
    for h in _b.Asm(0x1CC2, _b.SYMBOLS).one(f"bl {_asm.labels['d_usb']:#x}", 0x1CC2, {})
)
_w[0x1966:0x1968] = struct.pack("<H", _b.Asm(0x1966, _b.SYMBOLS).one("mov r0, #0", 0x1966, {})[0])
# the only bytes that may change while it runs
PATCH = [(hex(i), _img[i], _w[i]) for i in range(0x2700) if _w[i] != _st[i]]

if name == "Btn":  # every button with every kind of job: the PC gets it, the game does not
    jobs = (
        (KEY, 0, 26, [("down", 26), ("up", 26)]),
        (
            KEY,
            5,
            6,
            [("down", 0xE0), ("down", 0xE2), ("down", 6), ("up", 0xE0), ("up", 0xE2), ("up", 6)],
        ),
        (MEDIA, 0, 0xCD, [("media", 0xCD), ("media", 0)]),
        (MOUSE, 0, 2, [("press", 1), ("let go", 1)]),
        (WHEEL, 0, 1, [("wheel", -1)]),
        (WHEEL, 0, 2, [("side wheel", -1)]),
        (KEY, 0x22, 0, [("down", 0xE1), ("down", 0xE5), ("up", 0xE1), ("up", 0xE5)]),
        (WHEEL, 0, 3, [("side wheel", 1)]),
    )
    for i, b in enumerate(ALL[num::5]):
        for j in range(3):
            kind, mods, code, want = jobs[(i * 3 + j + num) % len(jobs)]
            q = new(body9({"Game": {b: (kind, mods, code)}}), settle=450)
            ok(q.linked(), "connected")
            clear(q)
            q.press(b)
            ok(q.h.what() == want, f"{b} {kind} {mods} {code}: {q.h.what()}")
            ok(not q.h.pads, f"{b}: the game saw {games(q)}")
            k = "A" if b != "A" else "B"
            clear(q)
            q.press(k)
            ok(
                q.h.what() == []
                and len(q.h.pads) == 2
                and struct.unpack_from("<H", q.h.pads[0][1], 2)[0] == XB[k],
                f"{k} next to {b}: {games(q)} {q.h.what()}",
            )
            done(q)
elif name == "Fast":  # quick fingers with a bad connection: nothing lost, nothing doubled
    jobs = {
        "A": (KEY, 0, 4), "B": (KEY, 2, 5), "X": (MOUSE, 0, 1), "Y": (MOUSE, 0, 2),
        "LB": (KEY, 0, 7), "R4": (KEY, 1, 0), "RT": (KEY, 0, 9), "L4": (KEY, 0, 11)
    }
    ev = {"A": 4, "B": 5, "X": 0, "Y": 1, "LB": 7, "R4": 0xE0, "RT": 9, "L4": 11}
    loss = (0, .05, .15, .3, .45)[num % 5]
    q = new(body9({"Game": jobs}), settle=500, keyboard=(8, 8, 8, 8, 8, 1, 4)[num % 7])
    q.loss = loss
    clear(q)
    plan = []
    fire = q.d.fine = (0xF000, 0xF300)
    for b in jobs:
        t = rnd.randrange(60)
        while t < 5000:
            d = rnd.choice((20, 30, 40, 60, 120))
            plan += [(t, b, 1), (t + d, b, 0)]
            t += d + rnd.choice((60, 90, 150, 300))
    plan.sort(key=lambda x: x[0])
    t0 = q.p.t
    i = 0
    free = {}
    while q.p.t - t0 < 5600:
        while i < len(plan) and plan[i][0] <= q.p.t - t0:
            (q.p.hold if plan[i][2] else q.p.free)(plan[i][1])
            i += 1
        q.run(1)
    worst, total = 0, []
    for b in jobs:
        want = [(t, s) for t, x, s in plan if x == b]
        e = ev[b]
        mouse = b in "XY"
        got = [
            (t - t0, int(w in ("down", "press")))
            for t, w, v in q.h.seen
            if v == e and w in (("press", "let go") if mouse else ("down", "up"))
        ]
        ok(
            [s for _, s in got] == [s for _, s in want],
            f"{b}: {len(want)} changes, the PC saw {len(got)}",
        )
        late = [g[0] - w[0] for g, w in zip(got, want)]
        total += late
        worst = max([worst] + late)
    ok(not q.h.pads, f"the game saw {q.h.pads[:3]}")
    total.sort()
    ok(total[len(total) // 2] <= (14 if loss <= .15 else 40), "usual delay")
    done(q)
    inside = sum(0xF000 <= a < 0xF300 for a in q.d.inside)
    ok(inside > 200, f"interrupts inside our part: {inside}")
    print(
        f"loss {loss:.0%}, PC asks every {q.h.keyboard} ms: {len(plan)} changes, delay usual "
        f"{total[len(total) // 2]} ms, 95 % under {total[len(total) * 95 // 100]} ms, longest "
        f"{worst} ms | interrupts inside our part {inside} | packets {q.sent} lost {q.lost}"
    )
elif name == "Mac":  # random macros: right order, movement exact, moments right
    loss = (0, .1, .3)[num % 3]
    for k in range(3):
        steps, want, t, down, mx, my = [], [], 0, [], 0, 0
        for _ in range(rnd.randrange(5, 40)):
            w = rnd.choice((8, 10, 25, 40, 100, 333))
            steps.append((WAIT, w))
            t += w
            r = rnd.random()
            if r < .4 or (down and r < .6):
                if down and rnd.random() < .6:
                    kind, code = down.pop(rnd.randrange(len(down)))
                    up = 1
                else:
                    kind = rnd.choice("kkm")
                    code = rnd.choice(
                        [
                            c
                            for c in ((4, 5, 6, 7, 40, 44) if kind == "k" else (0, 1, 2))
                            if (kind, c) not in down
                        ]
                        or [None]
                    )
                    up = 0
                    if code is None:
                        continue
                    down.append((kind, code))
                steps.append(
                    (KUP if up else KDOWN, 0, code)
                    if kind == "k"
                    else (MUP if up else MDOWN, 1 << code)
                )
                want.append(
                    (
                        t,
                        ("up", "down")[not up] if kind == "k" else ("let go", "press")[not up],
                        code,
                    )
                )
            elif r < .7:
                d = rnd.randrange(4)
                steps.append((WH, d))
                want.append((t, "wheel" if d < 2 else "side wheel", (1, -1, -1, 1)[d]))
            else:
                for _ in range(rnd.randrange(1, 40)):
                    v = (
                        (rnd.randrange(-128, 128), rnd.randrange(-128, 128))
                        if rnd.random() < .7
                        else (rnd.randrange(-3000, 3000), rnd.randrange(-3000, 3000))
                    )
                    steps.append(
                        (
                            MOVE
                            if abs(v[0]) < 129
                            and abs(v[1]) < 129
                            and -128 <= v[0] < 128
                            and -128 <= v[1] < 128
                            else FAR,
                            *v,
                        )
                    )
                    mx += v[0]
                    my += v[1]
                    t += 8
        for kind, code in down:
            steps.append((WAIT, 8))
            t += 8
            steps.append((KUP, 0, code) if kind == "k" else (MUP, 1 << code))
            want.append((t, "up" if kind == "k" else "let go", code))
        q = new(
            body9({"Game": {"R4": (MACRO, 0, 0)}}, [(0, steps)]), settle=450, seed=k + num * 9 + 1
        )
        q.d.fine = (0xF000, 0xF300)
        q.loss = loss
        clear(q)
        t0 = q.p.t
        q.press("R4", ms=30, after=t + 500)
        got = [(a - t0, *e) for a, *e in q.h.seen if e[0] != "move"]
        ok(
            [g[1:] for g in got] == [w[1:] for w in want],
            f"macro {k}: wanted {want[:8]} got {got[:8]}",
        )
        off = [g[0] - w[0] for g, w in zip(got, want)] or [0]
        ok(
            min(off) >= 0 and max(off) <= (45 if loss < .2 else 160),
            f"macro {k}: moments {min(off)}..{max(off)} ms late",
        )
        ok((q.h.x, q.h.y) == (mx, my), f"macro {k}: movement {q.h.x, q.h.y} wanted {mx, my}")
        done(q)
        print(
            f"loss {loss:.0%}, macro {k}: {len(steps)} steps, {t} ms, late by "
            f"{min(off)}..{max(off)} ms, movement {mx, my}"
        )
elif name == "Both":  # the PC asks and saves while buttons are pressed and a macro moves the mouse
    M = [(2, [(MOVE, 2, 1)] * 5 + [(KDOWN, 0, 8), (WAIT, 40), (KUP, 0, 8), (WAIT, 40)])]
    A_ = body9({"Game": {"R4": (MACRO, 0, 0), "L4": (KEY, 0, 5)}}, M)
    q = new(A_, settle=500)
    q.loss = (0, .1, .25)[num % 3]
    q.d.fine = (0xF000, 0xF300)
    clear(q)
    q.press("R4", ms=30)
    asked = lost = 0
    press = 0
    for k in range(60):
        if k % 3 == 0:
            q.p.hold("L4")
            press += 1
        else:
            q.p.free("L4")
        a = q.ask(0) if k % 2 else q.ask(3, 0, count=32, choice=1)
        asked += 1
        lost += a is None
        if a:
            ok(a[0] == 0 and (a[1][0] == 11 if k % 2 else a[1] == bank9(A_)[:32]), f"answer {a}")
        q.run(rnd.randrange(25, 60))
    # (it is still running: the last one may be down); ok(abs(q.h.x - 2 * q.h.y) ==
    # 0 and q.h.x > 200, f"movement {q.h.x, q.h.y}")
    q.p.free("L4")
    q.run(200)
    ok(lost <= 1, f"{lost} of {asked} questions without an answer")
    ok(quick(q.h.seen, 5) == [1, 0] * press, f"button {press} times: {quick(q.h.seen, 5)}")
    ups = quick(q.h.seen, 8)
    ok(ups == ([1, 0] * len(ups))[:len(ups)] and len(ups) > 40, f"macro {len(ups)}: {ups}")
    # saving, the same steps as the add-on
    B_ = body9(
        {"Game": {"L4": (KEY, 0, 30)}, "Work": {"A": (KEY, 0, 4)}}, [(0, [(MOVE, 1, 1)] * 200)]
    )
    s = q.ask(0)[1]
    b = bank9(B_, struct.unpack_from("<I", s, 16)[0] + 1)

    def go(*a, **k):
        for _ in range(4):
            v = q.ask(*a, **k)
            if v:
                break
        ok(v and v[0] == 0, f"saving {a[:2]}: {v}")
        return v[1]

    for p in range((len(b) + 4095) // 4096):
        go(1, p)
    for o in list(range(32, len(b), 32)) + [0]:
        ok(go(2, o, b[o:o + 32]) == b[o:o + 32], "written")
    go(4)
    q.run(300)
    clear(q)
    q.press("L4", after=200)
    ok(q.h.what() == [("down", 30), ("up", 30)], f"the new choice works at once: {q.h.what()}")
    ok(q.p.store[0x5000:0x5000 + len(b)] == b or q.p.store[:len(b)] == b, "saved")
    done(q)
elif name == "Lost":  # the connection breaks for a while, at any moment
    M = [
        (
            2,
            [
                (KDOWN, 1, 4), (WAIT, 33), (MDOWN, 2), (MOVE, 3, 3), (WAIT, 20), (KUP, 1, 4),
                (WAIT, 10), (MUP, 2), (MED, 0xE9), (WAIT, 20), (MED, 0)
            ],
        )
    ]
    for k in range(5):
        q = new(
            body9({"Game": {"R4": (MACRO, 0, 0), "L4": (KEY, 2, 5), "A": (MOUSE, 0, 1)}}, M),
            settle=450,
            seed=k + 10 * num + 1,
        )
        q.press("R4", ms=30, after=rnd.randrange(200))
        [q.p.hold(b) for b in ("L4", "A")]
        q.run(rnd.randrange(20, 200))
        ways = ({0, 1}, {0}, {1})[k % 3]
        dead = rnd.choice((120, 300, 700, 1500, 4000))
        q.block = lambda way, s=ways: way in s
        t0 = q.p.t
        q.run(dead)
        if dead >= 700:
            ok(not q.h.held(), f"connection gone for {dead} ms: {q.h.held()}")
            last = max((t for t, *_ in q.h.seen), default=0) - t0
            ok(last < 650, f"let go after {last} ms")
        q.block = None
        [q.p.free(b) for b in ("L4", "A")]
        q.run(3000 if dead > 900 else 300)
        # (it switches itself off without a dongle, as the original does: the user
        # switches it on again)
        if q.p.off:
            q.p = q.radio(again9(q.p, cable_pc=0, settle=0))
            q.run(1500)
        if q.h.x:
            x = q.h.x
        if dead < 1000:  # the macro was still running: off
            q.press("R4", ms=30, after=300)
        ok(q.linked(), "connected again")
        ok(not q.h.held(), f"after {dead} ms: {q.h.held()}")
        clear(q)
        q.run(200)
        ok(q.h.what() == [], f"macro stopped: {q.h.what()[:5]}")
        q.press("L4")
        ok(
            q.h.what() == [("down", 0xE1), ("down", 5), ("up", 0xE1), ("up", 5)],
            f"works again after {dead} ms, {ways}: {q.h.what()}",
        )
        done(q)
    # the controller is switched off (or its battery is empty) while keys are held, and on again
    q = new(body9({"Game": {"L4": (KEY, 2, 5), "A": (MOUSE, 0, 1)}}), settle=450)
    [q.p.hold(b) for b in ("L4", "A")]
    q.run(100)
    ok(len(q.h.held()) == 3, f"held {q.h.held()}")
    p0 = q.p
    q.off = True
    q.run(700)
    ok(not q.h.held(), f"controller off: {q.h.held()}")
    q.run(1500)
    ok(q.d.mode == 4, f"empty dongle again, mode {q.d.mode}")
    q.p = q.radio(again9(p0, cable_pc=0, settle=0))
    q.off = False
    q.run(1200)
    ok(q.linked(), "connected again")
    clear(q)
    q.press("L4", "A")
    ok(
        sorted(map(str, q.h.what()))
        == sorted(
            map(
                str,
                [("down", 0xE1), ("down", 5), ("press", 0), ("up", 0xE1), ("up", 5), ("let go", 0)],
            )
        ),
        f"works again: {q.h.what()}",
    )
    done(q)
    # the dongle is pulled out and put in again
    [q.p.hold(b) for b in ("L4", "A")]
    q.run(60)
    old = q.h.finds
    q.d = Dongle(DD, DI, 77)
    q.h = Host(q.d)
    q.base = q.d.clk - q.ms * MS
    q.h.ms = q.ms
    q.h.at = q.ms + 50
    [q.p.free(b) for b in ("L4", "A")]
    q.run(4000)
    ok(q.linked(), "another start of the dongle")
    clear(q)
    q.press("L4")
    ok(
        q.h.what() == [("down", 0xE1), ("down", 5), ("up", 0xE1), ("up", 5)],
        f"after plugging in again: {q.h.what()}",
    )
    done(q)
elif name == "Sleep":  # a PC that sleeps, or never asks for the keyboard
    q = new(
        body9({"Game": {"L4": (KEY, 0, 5), "R4": (MACRO, 0, 0)}}, [(2, [(MOVE, 1, 1)] * 10)]),
        settle=450,
    )
    q.p.hold("L4")
    q.run(100)
    q.h.asleep = 1
    q.run(50)
    q.p.free("L4")
    q.run(400)
    for _ in range(12):
        q.press("L4", ms=30, after=30)
    q.run(1500)
    ok(
        q.d.ram[0x3C08] - q.d.ram[0x3C09] & 255 <= 4,
        f"messages that wait: {q.d.ram[0x3C08] - q.d.ram[0x3C09] & 255}",
    )
    q.h.asleep = 0
    q.run(300)
    ok(not q.h.held(), f"awake again: {q.h.held()}")
    s = quick(q.h.seen, 5)
    ok(s == [1, 0] * (len(s) // 2) and len(s) <= 10, f"at most a few old ones: {s}")
    clear(q)
    q.press("L4")
    ok(q.h.what() == [("down", 5), ("up", 5)], f"works again: {q.h.what()}")
    done(q)
    q = new(
        body9({"Game": {"L4": (KEY, 0, 5), "R4": (MACRO, 0, 0)}}, [(2, [(MOVE, 1, 1)] * 10)]),
        settle=450,
        keyboard=0,
    )
    q.press("R4")
    q.press("L4")
    clear(q)
    q.press("A")
    ok(len(q.h.pads) == 2, "the game goes on")
    a = q.ask(0)
    ok(a and a[0] == 0, "answers go on")
    q.h.keyboard = 8
    q.run(100)
    q.press("R4")
    q.run(200)
    clear(q)
    q.run(100)
    ok(q.h.what() == [], f"{q.h.what()[:4]}")
    q.press("L4")
    ok(q.h.what() == [("down", 5), ("up", 5)], f"{q.h.what()}")
    done(q)
elif name == "Mix":
    # every other combination of old and new parts: the buttons keep their game function
    J = body9({"Game": {b: (KEY, 0, 4) for b in ("A", "L4", "R4", "RT")}})

    def play(q, k=140):
        g = random.Random(num + 3)
        q.run(100)
        clear(q)
        t0 = q.ms
        for _ in range(k):
            v = g.choice(
                (
                    0,
                    0,
                    1 << g.choice([x for b, x in BIT.items() if b != "HOME"]),
                    g.getrandbits(32) & sum(1 << x for b, x in BIT.items() if b != "HOME"),
                )
            )
            q.p.buttons, q.p.trig = v, g.choice((0, 0, 0xFF, 0x3080))
            q.run(g.choice((5, 20, 60)))
        q.p.buttons = q.p.trig = 0
        q.run(100)
        return [(t, b) for t, b in q.h.pads]

    stock = play(new(J, V9, None, settle=450))
    a = play(new(J, V9, settle=450))
    ok(
        len(stock) > 40 and [b for _, b in a] == [b for _, b in stock],
        f"version 9 with the new dongle: {len(a)} {len(stock)}",
    )
    q = new(J, None, None, settle=450)
    a = play(q)
    ok([b for _, b in a] == [b for _, b in stock], f"version 10 with a stock dongle {len(a)}")
    ok(q.h.seen == [], f"{q.h.seen[:3]}")
    s = q.ask(0)
    ok(s and s[1][20] == 0 and s[1][21] == 0, f"status: no way to the PC {s}")
    done(q)
    q = new(None, settle=450)
    a = play(q)
    ok([b for _, b in a] == [b for _, b in stock], f"both new, nothing chosen {len(a)}")
    ok(q.h.seen == [] and 0x800122 not in q.d.regs or not q.h.seen, "keyboard never used")
    df = sorted(x[0] - y[0] for x, y in zip(a, stock))
    print("moments compared with the original:", df[0], df[len(df) // 2], df[-1])
    ok(-8 <= df[0] and df[-1] <= 8 and abs(df[len(df) // 2]) <= 1, f"at the same moments {df}")
    ok(q.ask(0)[1][20:22] == bytes([0, 0]), "status: no greeting")
    ok(
        q.d.patches == [] and not any(a[0] == 0xBF for a in q.heard[:200]),
        "the dongle was left alone",
    )
    done(q)
    q = new(J, settle=450)
    a = play(q)
    ok([b for _, b in a] != [b for _, b in stock] and q.h.seen, "both new with choices")
    ok(
        q.ask(0)[1][20:22] == bytes([2, 0x39]) and q.d.patches == PATCH,
        f"status: dongle {q.d.patches}",
    )
    done(q)
elif name == "Junk":
    # marked messages with any content, and other ones that only look a little like ours
    q = new(body9({"Game": {"L4": (KEY, 0, 5)}}), settle=450)
    q.d.fine = (0xF000, 0xF300)
    m = q.p.m
    for k in range(400):
        z = bytes(rnd.getrandbits(8) for _ in range(63))
        b = struct.pack("<I", 0x4D4B4339) + z if rnd.random() < .8 else z
        L = rnd.choice((24, 24, 24, 23, 25, 1, 0, 63))
        if m.ram[0x61D8:0x61DC] == m.ram[0x61DC:0x61E0]:
            m.ram[0x4100:0x4140] = b[:64].ljust(64, b"\0")
            m.call(0x143C, L, 0x844100)
            m.call(0x1360, 4, 0, 0, 0)
        q.run(rnd.randrange(1, 12))
    q.run(1500)
    q.h.bad.clear()
    ok(not q.h.held(), f"let go in the end: {q.h.held()}")
    ok(q.linked(), "still connected")
    clear(q)
    q.press("L4")
    ok(q.h.what() == [("down", 5), ("up", 5)], f"works: {q.h.what()}")
    q.press("A")
    ok(len(q.h.pads) == 2, "game")
    a = q.ask(0)
    ok(a and a[1][0] == 11, "answers")
    done(q)
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stacks", *map(hex, lows), "| s",
    round(time.time() - T0, 1)
)
