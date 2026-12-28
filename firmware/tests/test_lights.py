"""The light rings: percentage, colours, the red warning and the original light settings.

usage: test_lights.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import collections

import locations
from controller_sim import *
from light_chip import profile

dump, img, group, STOCK = sys.argv[1:5]
fails = []
n = 0
NAME = {2: "tracing", 3: "rotating", 4: "solid", 8: "off"}


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", text)


def pat(p):
    c = "R" if p <= 20 else "Y" if p <= 50 else "G"
    t, u = divmod(p, 10)
    # lamp 0 is at the bottom: count clockwise from the top
    top = lambda k: "".join(c if (i - 6) % 12 < k else "o" for i in range(12))
    half_up = lambda q: int(q + .5)  # the rule of the picture
    return (
        "G" * 12 + " " + "G" * 12
        if p >= 100
        else top(min(11, max(1, half_up(p * 12 / 100)))) + " " + top(half_up(u * 12 / 10))
    )


# what is really drawn
COL = {"R": ((100, 0, 0), (5, 7, 7)), "Y": ((100, 55, 0), (4, 5, 7)), "G": ((0, 90, 0), (7, 5, 7))}


def exact(p, v):
    want = pat(v).replace(" ", "")
    a, b = COL["R" if v <= 20 else "Y" if v <= 50 else "G"]
    return [tuple(x) for x in p.s.frames[-1]] == [b if c == "o" else a for c in want]


ALLR, DARK = "R" * 12 + " " + "R" * 12, "." * 12 + " " + "." * 12
SPOT = {UP: (5, 6, 7), RIGHT: (8, 9, 10), DOWN: (0, 1, 11), LEFT: (2, 3, 4)}


def low_ok(p, tag):
    """The agreed look at 20 % and below, whatever happened before."""
    m = p.mode
    fr = p.run(6200 if m == 8 else 1600)
    r = set(map(ring, fr)) or {p.look()}
    if m == 2:
        ok(r == {DARK}, f"{tag}: tracing, nothing touched: {sorted(r)[:3]}")
        for b, lamps in SPOT.items():
            p.buttons = b
            p.run(150)
            f = ring(p.s.frames[-1])
            p.buttons = 0
            p.run(150)
            ok(
                "R" in f
                and set(f) <= {"R", ".", " "}
                and {i for i, c in enumerate(f[:12]) if c == "R"} <= set(lamps),
                f"{tag}: tracing D-pad {b:#x}: {f}",
            )
    elif m == 3:
        ok(
            all(set(x) == {"R", ".", " "} and 1 <= x[:12].count("R") <= 6 for x in r)
            and len(r) > 6,
            f"{tag}: rotating {sorted(r)[:3]}",
        )
    elif m == 4:
        ok(
            r == {ALLR} and len({f[0] for f in map(tuple, fr)}) == 1,
            f"{tag}: one colour {sorted(r)[:3]}",
        )
    elif m == 8:
        ok(
            r == ({ALLR, DARK} if p.setting()[1] & 2 else {DARK}),
            f"{tag}: off, red breathing {sorted(r)[:3]}",
        )


def health(p, name):
    ok(not p.m.lost, f"{name}: message collision {p.m.lost[:2]}")
    t = [ms for ms, c, _ in p.sentlog if c == 4]
    gaps = [b - a for a, b in zip(t, t[1:])]
    ok(not gaps or max(gaps) <= 36, f"{name}: status message late, {max(gaps or [0])} ms")
    lows.append(p.m.minsp)


lows = []
uniq = lambda fr: list(dict.fromkeys(ring(f) for f in fr))
combos = {
    "Sq>St, St first": ((SQUARE,), (SQUARE,)),
    "Sq>St, Sq first": ((SQUARE,), (STAR,)),
    "St>Sq, St first": ((STAR,), (SQUARE,)),
    "St>Sq, Sq first": ((STAR,), (STAR,)),
    "together": ((), ()),
}

if group.startswith("combo"):  # shown exactly as long as both buttons are held
    mode = int(group[5:])
    slow = []
    first = []
    for name, (pre, post) in combos.items():
        for pct, hold in ((33, 1200), (12, 7000)):
            p = Pad(dump, img, mode=mode, pct=pct)
            p.run(1700)
            before = set(uniq(p.run(1500))) | {p.look()}
            p.s.saves = 0
            for b in pre:
                p.buttons = b
                p.run(90)
            p.buttons = BOTH
            t = 0
            while p.look() != pat(pct) and t < 600:
                p.run(15)
                t += 15
            first.append(t)
            seen = uniq(p.run(hold))
            ok(
                seen in ([pat(pct)], []) and p.look() == pat(pct) and exact(p, pct),
                f"{NAME[mode]} {name} {pct}%: shows {seen[:3]}",
            )
            p.pct = pct - 1
            p.run(250)
            ok(p.look() == pat(pct - 1), f"{name}: percentage changes while held: {p.look()}")
            p.pct = pct
            p.run(250)
            t = 0
            for b in post or (0,):
                p.buttons = b
                p.run(30)
                t += 30
            while p.look() == pat(pct) and t < 1500:
                p.run(15)
                t += 15
            slow.append(t)
            ok(t <= 300, f"{NAME[mode]} {name}: still shown {t} ms after letting go")
            p.run(200)
            p.buttons = 0
            p.run(900)
            after = set(uniq(p.run(1500))) | {p.look()}
            ok(p.mode == mode, f"{NAME[mode]} {name} {pct}%: ended in {p.mode}")
            ok(
                after <= before or mode in (3, 8) and len(after) <= 4,
                f"{NAME[mode]} {name} {pct}%: before {before} after {after}",
            )
            ok(
                p.s.saves == (2 if mode in (2, 3) else 0),
                f"{NAME[mode]} {name} {pct}%: {p.s.saves} saves",
            )
            health(p, f"{mode} {name}")
    print(
        NAME[mode], "| appears after at most", max(first), "ms | gone at most", max(slow),
        "ms after letting go"
    )
elif group.startswith("keep"):
    # long hold, extra buttons, one button let go and pressed again, bouncing, very short taps
    mode = int(group[4:])
    p = Pad(dump, img, mode=mode, pct=64)
    p.run(1500)
    w = ours(p), theirs(p)[1:]
    p.s.saves = 0
    p.buttons = BOTH
    p.run(300)
    a = len(p.sentlog)
    for extra in (0, BTN, UP, LEFT, 1 << 10, 0):
        p.buttons = BOTH | extra
        ok(
            set(uniq(p.run(3300))) <= {pat(64)} and p.look() == pat(64),
            f"held with {extra:#x}: {p.look()}",
        )
    ok(
        not any(c in (0x12, 0x19) for _, c, _ in p.sentlog[a:]) and (ours(p), theirs(p)[1:]) == w,
        "20 s of holding must change nothing",
    )
    print(NAME[mode], "held 20 s: still", p.look(), "| saves", p.s.saves)
    if mode not in (2, 3):  # the shortest bounce: never disappears
        for _ in range(6):
            p.buttons = SQUARE
            p.run(12)
            p.buttons = BOTH
            ok(set(uniq(p.run(90))) <= {pat(64)} and p.look() == pat(64), "bounce")
    for keep, tap in ((SQUARE, STAR), (STAR, SQUARE)):
        for _ in range(3):
            p.buttons = keep
            p.run(600)
            ok(p.look() != pat(64), f"one button only: {p.look()}")
            p.buttons = keep | tap
            p.run(400)
            ok(p.look() == pat(64), f"pressed again: {p.look()}")
        p.buttons = 0
        p.run(600)
        ok(p.mode == mode, f"mode {p.mode}")
    for ms in (6, 15, 30, 45, 60, 90, 120) * 2:
        p.buttons = BOTH
        p.run(ms)
        p.buttons = 0
        p.run(180)
    p.run(1500)
    ok(p.mode == mode and p.look() != pat(64), f"short taps: mode {p.mode} {p.look()}")
    ok((ours(p), theirs(p)[1:]) == w, "settings")
    health(p, "keep")
elif group.startswith("low"):
    for mode in (int(group[3:]),):
        for pct in (21, 20, 5):
            p = Pad(dump, img, mode=mode, pct=pct)
            p.run(1000)
            fr = [ring(f) for f in p.run(4000)]
            c = collections.Counter(fr)
            print(
                f"{NAME[mode]:9} {pct:3}%  idle:",
                ", ".join(f"{k} x{v}" for k, v in c.most_common(4)),
                "| last",
                p.look(),
            )
            if mode == 2:
                p.buttons = UP
                p.run(200)
                a = p.look()
                p.buttons = BTN
                p.run(200)
                print("            D-pad up:", a, "| face button:", p.look())
                p.buttons = 0
                p.run(200)
            if mode == 8:
                print(
                    "            blink timeline (every 31 ms picture change):",
                    [(ms, "on" if any(d) else "off") for ms, c_, d in p.sentlog if c_ == 5][-14:],
                )
            if pct <= 20:
                low_ok(p, f"{pct}%")
            p.pct = 60
            p.run(1500)
            print(
                "            after charging to 60%:",
                uniq(p.run(1500))[:3] or [p.look()],
                "| saves",
                p.s.saves,
            )
            health(p, f"low {mode}")
elif group.startswith("fuzz"):
    import random
    R = random.Random(int(group[4:]))
    base = {}

    def settled(p, tag):
        p.drop = p.inject = None
        p.buttons = 0
        p.power = 1
        p.b(0x11) and p.press((0, 200), (BOTH | PAIR, 300))
        p.b(0x10) and p.press((0, 200), (BOTH | L4 | R4, 300))
        ok(p.b(0x11) == p.b(0x10) == 0, tag + ': could not leave')
        p.run(8200)
        fr = set(uniq(p.run(1500))) or {p.look()}
        low = p.pct <= 20 and p.setting()[1] & 1
        m = p.mode
        al = set("".join(fr)) - {" "}
        ok(m in (2, 3, 4, 8), f"{tag}: ended in mode {m:#x}")
        ref = set()
        # must look exactly like the ORIGINAL firmware started with the same saved light settings
        if m in (2, 3, 4) and not low:
            s = Pad(dump, None, config=bytes(p.s.flash[0xF000:0xF800]))
            ref = set(uniq(s.run(1500)))
        if low:
            low_ok(p, tag)
        else:
            ok(
                {2: fr == ref, 3: len(fr ^ ref) <= 4, 4: fr == ref, 8: al == {"."}}.get(m, False),
                f"{tag}: mode {m} at {p.pct}% looks {sorted(fr)[:3]}",
            )
        ok(
            not p.m.spi.bad
            and all(0x2D000 <= a < 0x2E000 for a, _ in p.m.spi.writes)
            and not p.m.spi.erases,
            f"{tag}: flash {p.m.spi.writes} {p.m.spi.erases}",
        )

    t0 = time.process_time()
    rounds = 0
    while time.process_time() - t0 < 50:
        p = Pad(dump, img, mode=R.choice((2, 3, 4, 8)), pct=R.choice((8, 20, 21, 70)))
        hard = rounds % 2
        rounds += 1
        trace = []
        if hard:
            p.drop = lambda: R.random() < .25

        def inj(p):
            if R.random() < .06:
                p.m.call(0xDAB4)
            elif R.random() < .06:
                p.m.call(0x14C8, 0x1B, 0, 0)

        p.inject = inj
        for _ in range(R.randint(5, 25)):
            k = R.random()
            if k < .08:
                p.pct = R.choice((3, 19, 20, 21, 22, 55, 100))
            elif k < .13:
                p.power = R.choice((0, 2))
                p.run(R.randint(30, 300), R.choice((1, 3)))
                p.power = 1
            b = (
                R.choice(
                    (
                        0,
                        0,
                        STAR,
                        STAR,
                        SQUARE,
                        SQUARE | STAR,
                        SQUARE | STAR,
                        STAR | R.choice((UP, DOWN, LEFT, RIGHT)),
                        STAR | BTN,
                        BTN,
                        BOTH | PAIR,
                        BOTH | L4 | R4,
                        BOTH | R.getrandbits(31),
                        UP,
                        DOWN,
                        LEFT,
                        RIGHT,
                        R.getrandbits(28),
                    )
                )
                & ~HOME
            )
            p.buttons = b
            ms = R.choice((9, 30, 60, 120, 400, 1500 if b == SQUARE | STAR else 60))
            trace.append((hex(b), ms))
            p.run(ms, R.choice((1, 3)))
        ok(not p.m.lost, f"collision {p.m.lost[:2]}")
        settled(p, f"round {rounds} {'with lost messages' if hard else ''} {trace[-6:]}")
        lows.append(p.m.minsp)
    print("random rounds:", rounds)
elif group.startswith("prof"):  # a profile saved by the PC software, with its own colours and speed
    M_ = 0x20200911
    d = bytearray(0x640)
    struct.pack_into("<III", d, 0, M_, M_, M_)
    d[0x12] = 1
    i = 1
    struct.pack_into("<III", d, 0x4B8 + 12 * i, M_, 0x0000FF, 0x00C800)
    struct.pack_into("<IIII", d, 0x4DC + 16 * i, M_, 0x0000FF, 0x00C800, 3)
    struct.pack_into(
        "<I24I", d, 0x50C + 100 * i, M_, *(0x0000F0 if k % 2 else 0x00F000 for k in range(24))
    )
    mode = int(group[4:])
    s = Pad(dump, None, mode=mode, profile=d)
    q = Pad(dump, img, mode=mode, profile=d)
    a, b = set(uniq(s.run(1500))), set(uniq(q.run(1500)))
    print("PC profile, mode", mode, "| stock", sorted(a)[:2], "| ours", sorted(b)[:2])
    ok(len(a ^ b) <= (2 if mode == 3 else 0), f"looks differ {sorted(a ^ b)}")
    q.buttons = STAR
    q.run(60)
    q.buttons = STAR | SQUARE
    q.run(400)
    ok(q.look() == pat(80) and exact(q, 80), "percentage with a PC profile " + q.look())
    q.buttons = 0
    q.run(1200)
    c = set(uniq(q.run(4500)))
    full = set(uniq(s.run(4500)))
    print("    pictures in whole turns: original", len(full), "| after the percentage", len(c))
    ok(c == full, f"after percentage {sorted(c ^ full)}")
    q.pct = 15
    q.run(700)
    low_ok(q, "PC profile")
    w = ours(q)
    q.press((STAR, 60), (STAR | DOWN, 400))
    q.run(300)
    ok(
        ours(q) == w and theirs(q) == theirs(Pad(dump, None)) and not q.m.spi.writes,
        "Star + D-pad with a PC profile must change nothing",
    )
    print("    low:", q.look())
    k = [x for _, c_, x in q.sentlog if c_ == 0x10]
    print("    speed kept:", k[-1][0x3C], "| messages 0x10:", len(k))
    ok(k[-1][0x3C] == 8, "speed at low battery is not the one saved for use without a profile")
    ok(k[-1][:0x24] == k[0][:0x24], "non-light part of the profile changed")
    q.pct = 30
    q.run(700)
    ok([x for _, c_, x in q.sentlog if c_ == 0x10][-1] == k[0], "profile not restored exactly")
    health(q, "prof")
elif group == "same":
    import random
    for mode in (2, 3, 4):
        for seed in range(3):
            logs = []
            for image in (STOCK, img):
                R = random.Random(seed)
                p = Pad(dump, image, mode=mode, pct=70)
                for _ in range(40):
                    p.buttons = (
                        R.getrandbits(31) & ~(STAR | SQUARE | HOME | PROF) if R.random() < .6 else 0
                    )
                    p.sticks = R.getrandbits(32), R.getrandbits(32)
                    p.trig = R.getrandbits(16)
                    p.run(90)
                p.m.call(0xDAB4)
                p.deliver()
                p.run(100)
                L = [(c, d[:0x18] if c == 0x10 else d) for _, c, d in p.sentlog]
                logs.append(
                    (
                        [x for i, x in enumerate(L) if not i or x != L[i - 1]],
                        len(L),
                        p.s.frames[-1],
                        p.game,
                        p.notes,
                    )
                )
                health(p, "same")
            ok(logs[0][0] == logs[1][0], f"messages differ from stock, mode {mode}")
            ok(abs(logs[0][1] - logs[1][1]) <= 2, f"message count {logs[0][1]} {logs[1][1]}")
            ok(mode == 3 or logs[0][2] == logs[1][2], "picture differs")
            ok(
                logs[0][3:] == logs[1][3:] and len(logs[0][3]) > 40,
                f"the game gets something else than with the original: "
                f"{[(x, y) for x, y in zip(logs[0][3], logs[1][3]) if x != y][:2]}",
            )
    print(
        "normal play sends exactly what the original sends:",
        not fails,
        "| messages",
        logs[0][1],
        logs[1][1],
    )
    for pct in (80, 10):  # first loop passes happen before the profile is sent
        p = Pad(dump, img, mode=4, pct=pct, early=150)
        k = [d for _, c, d in p.sentlog if c == 0x10]
        ok(len(k) >= 1 and all(d[:0x24] == k[-1][:0x24] for d in k), "early profile")
        print("early start at", pct, "%: 0x10 messages", len(k), p.look())
        p = Pad(dump, img, mode=4, pct=pct, early=150)
        ok(
            not any(c == 0x10 and t < 150 for t, c, _ in p.sentlog),
            "sent a profile before one existed",
        )
    for v, want in (
        (2, 2), (3, 3), (4, 4), (5, 5), (6, 6), (7, 6), (8, 6), (0x12, 2), (0x13, 3), (0x16, 6)
    ):
        m = p.m
        m.ram[0x100] = v
        m.r[4], m.r[5], m.r[14] = 0x840200, 0x840100, m.RET
        pc = 0x11400
        m.r[13] = 0x847D00
        while pc != 0x11404:
            m.pc = pc
            pc = m.one(pc)
        ok(
            m.ram[0x211] == want and m.r[4:6] == [0x840200, 0x840100],
            f"PC software sees {m.ram[0x211]} for {v:#x}",
        )
    # a transmitter that never finishes must not freeze the controller
    p = Pad(dump, img, mode=8, pct=10)
    p.m.busy_until = 1 << 60
    p.run(300)
    print("transmitter stuck: still running")
    p.m.busy_until = 0
    p.m.lost.clear()
    p.run(1500)
    ok(p.mode == 8, "after stuck transmitter")
elif group == "cycle":
    for pct in (80, 10):
        p = Pad(dump, img, mode=2, pct=pct)
        got = []
        for _ in range(6):
            p.press((STAR, 100))
            p.run(3000)
            got.append(p.mode)
        ok(got == [3, 4, 8, 2, 3, 4], f"cycle {got}")
        print("cycle at", pct, "%:", got, "saves", p.s.saves)
        health(p, "cycle")
    p = Pad(dump, img, mode=7)
    p.run(600)
    ok(p.mode == 8 and p.look() == DARK, f"version 7's fifth mode must become off: {p.mode}")
    print("version 7's fifth mode becomes", p.mode)
    p = Pad(dump, img, mode=2)
    for _ in range(5):
        p.press((STAR, 60))
        p.run(60)
    p.run(1500)
    ok(p.mode == 3, f"5 very fast taps end in {p.mode}")
    print("5 fast taps:", p.mode, "saves", p.s.saves)
    for theme, want in ((0, 2), (1, 2), (5, 3), (6, 2), (9, 2), (15, 2)):
        p = Pad(dump, img, mode=theme)
        p.press((STAR, 100))
        p.run(600)
        ok(p.mode == want, f"tap from {theme}: {p.mode}")
        print("tap from unusual mode", theme, "->", p.mode)
    for b in (BTN, UP | BTN, 1 << 10, SQUARE | BTN):
        for mode in (2, 4, 8):
            p = Pad(dump, img, mode=mode)
            p.press((STAR, 90), (STAR | b, 90), (STAR, 90))
            p.run(400)
            ok(p.mode == mode and p.s.saves == 0, f"Star + other {b:#x} in {mode} -> {p.mode}")
            p.press((b, 90), (STAR | b, 90), (b, 90))
            p.run(400)
            ok(p.mode == mode and p.s.saves == 0, f"other {b:#x} + Star in {mode} -> {p.mode}")
elif group.startswith("adjust"):
    for mode in (int(group[6]),):
        for d, nm, pct in (
            (d, n_, q)
            for d, n_ in ((UP, "up"), (DOWN, "down"), (LEFT, "left"), (RIGHT, "right"))
            for q in (80, 10)
            if (q == 80) == (group[7] == "a")
        ):
            res = []
            for image in (None, img):
                p = Pad(dump, image, mode=mode, pct=pct)
                p.run(300)
                p.press((STAR, 90), (STAR | d, 600), (STAR, 60))
                p.run(600)
                ok(
                    image is None
                    or ours(p)[0] == theirs(p)[0]
                    and all(
                        abs(x - y) <= 1
                        for u, w in zip(ours(p)[1:], theirs(p)[1:])
                        for x, y in zip(u, w)
                    ),
                    f"ours {ours(p)} theirs {theirs(p)}",
                )
                p.pct = 80
                p.run(600)
                fr = uniq(p.run(1200))
                res.append(
                    (
                        p.mode,
                        p.s.saves,
                        bytes(p.s.flash[0xF500:0xF650]),
                        [f for f in p.s.frames[-1:]] if mode == 4 else fr[:0],
                    )
                )
            ok(
                res[0][0] == res[1][0] and res[0][1:] == res[1][1:],
                f"mode {mode} Star+{nm}: stock {res[0][:2]} ours {res[1][:2]} settings equal "
                f"{res[0][2] == res[1][2]}",
            )
            print(
                "Star +", nm, "in", NAME[mode], "| stock mode/saves", res[0][:2], "| ours",
                res[1][:2], "| same settings", res[0][2] == res[1][2], res[0][3] == res[1][3]
            )
elif group == "fixed":
    # the percentage never depends on brightness or speed settings, mode, profile or connection
    for mode in (2, 3, 4, 8):
        for v in (12, 34, 73, 100):
            p = Pad(dump, img, mode=mode, pct=v)
            if mode in (2, 3, 4):
                p.press((STAR, 60), (STAR | DOWN, 1500))
                p.run(300)
            p.buttons = SQUARE | STAR
            p.run(400)
            ok(
                p.look() == pat(v) and exact(p, v),
                f"{NAME[mode]} {v}% with the lowest brightness: {p.look()} {p.s.frames[-1][:8]}",
            )
        print(
            NAME[mode],
            "at lowest brightness:",
            p.look(),
            p.s.frames[-1][6],
            "others",
            p.s.frames[-1][0] if v < 100 else p.s.frames[-1][-1],
        )
elif group.startswith("pref"):
    # the red look follows the brightness / speed the user set with Star + D-pad
    mode = int(group[4])
    peak = lambda p, ms=1500: max(f[0] for px in p.run(ms) for f in px)

    def speed(p):
        fr = [ring(f)[:12] for f in p.run(4000)]
        return sum(a != b for a, b in zip(fr, fr[1:]))

    if mode in (2, 4):
        for pre in (int(group[5]),):
            for d, ms in ((0, 0), (DOWN, 180), (DOWN, 2500), (UP, 2500)):
                p = Pad(dump, img, mode=mode, pct=60)
                for _ in range(pre):
                    p.press((STAR, 60), (STAR | RIGHT, 90))
                    p.run(150)
                if d:
                    p.press((STAR, 60), (STAR | d, ms))
                p.run(400)
                p.buttons = UP if mode == 2 else 0
                hi_ = max(max(f) for px in p.run(700) for f in px)
                p.buttons = 0
                q = Pad(dump, img, mode=mode, pct=10, page=page(p)) if d or pre else p
                q.pct = 10
                q.run(700)
                if mode == 2:
                    q.buttons = UP
                got = peak(q, 700)
                ok(
                    abs(got - max(hi_, 5)) <= 3,
                    f"preset {pre} {d:#x} {ms} ms: normal light {hi_}, red after a restart {got}",
                )
                print(
                    f"preset {pre}, Star+{ {0: 'nothing', UP: 'up', DOWN: 'down'}[d]} {ms} ms: "
                    f"brightest lamp normally {hi_}, red at low battery {got}"
                )
        p = Pad(dump, img, mode=mode, pct=10)
        p.run(500)
        base = p.buttons = UP if mode == 2 else 0
        a = peak(p, 400)
        p.buttons = 0
        p.press((STAR, 60), (STAR | DOWN, 300))
        p.run(100)
        p.buttons = base
        b = peak(p, 300)
        ok(5 <= b < a, f"live change {a} -> {b}")
        print("changed while low, at once:", a, "->", b)
        p = Pad(dump, img, mode=8, pct=10, page=page(p))
        p.run(500)
        print("breathing peak", peak(p, 6000))
    else:
        for d, ms in ((0, 0), (DOWN, 900), (UP, 900)):
            p = Pad(dump, img, mode=3, pct=60)
            if d:
                p.press((STAR, 60), (STAR | d, ms))
                p.run(300)
            a = speed(p)
            p.pct = 10
            p.run(600)
            b = speed(p)
            q = Pad(dump, img, mode=3, pct=10, page=page(p))
            q.run(600)
            c = speed(q)
            ok(abs(a - b) <= 4 and abs(b - c) <= 4, f"speed {a} {b} {c}")
            print(
                "lamp changes in 4 s: normal", a, "| red", b, "| red after a restart", c,
                "| speed setting", ours(p)[2][0]
            )
elif group == "breath":  # same rhythm as the original idle light
    s = Second(dump)
    s.uart(4, struct.pack("<IBBBBB", 0, 6, 1, 1, 1, 0))
    s.uart(0x10, profile())
    s.uart(0x19, b"\4")
    s.call(0x20001074)
    s.frames.clear()
    s.st(0x20001B44, 0x26AC, 4)
    a = []
    for _ in range(640):
        s.uart(4, struct.pack("<IBBBBB", 0, 6, 1, 1, 1, 0))
        s.call(0x20001074)
        a.append(max(s.frames[-1][0]))
    p = Pad(dump, img, mode=8, pct=10)
    p.run(3000)
    b = []
    for _ in range(640):
        p.run(30, 3)
        b.append(p.s.frames[-1][0][0])

    def shape(v):
        top = max(v)
        w = [x > top * .97 for x in v]
        z = [x == 0 for x in v]
        f = lambda q: [
            n for k, n in __import__("itertools").groupby(q) if k for n in [sum(1 for _ in n)]
        ][1:-1]
        return top, f(w), f(z)

    x, y = shape(a), shape(b)
    print("original idle light: peak, rounds fully lit, rounds dark:", x)
    print("our red breathing:                                       ", y)
    ok(
        x[1]
        and y[1]
        and abs(sum(x[1]) / len(x[1]) - sum(y[1]) / len(y[1])) <= 3
        and abs(sum(x[2]) / len(x[2]) - sum(y[2]) / len(y[2])) <= 3,
        "rhythm differs",
    )
    i = b.index(0)
    j = next(k for k in range(i, 640) if b[k])
    print("getting brighter:", b[j - 1:j + 22])
elif group == "save1":
    p = Pad(dump, img, mode=4, pct=80)
    w = p.m.spi
    for k in range(300):
        p.buttons = STAR
        p.run(36)
        p.buttons = STAR | (LEFT if k // 4 % 2 else RIGHT)
        p.run(66)
        p.buttons = 0
        p.run(66)
    ok(
        len(w.erases) == 2
        and 295 <= len(w.writes) <= 300
        and not w.bad
        and all(n == 32 for _, n in w.writes),
        f"{len(w.writes)} writes {len(w.erases)} erases {w.bad}",
    )
    print("300 changes:", len(w.writes), "small writes,", len(w.erases), "erases of the page")
    q = Pad(dump, img, page=page(p))
    ok(ours(q) == ours(p) == theirs(p), "kept over a full page")
    ok(q.m.ram[0x7F18] == len(w.writes) - 256, f"next place {q.m.ram[0x7F18]}")
elif group == "save2":
    p = Pad(dump, img, mode=4, pct=80)
    for d in (DOWN, RIGHT, DOWN, LEFT):
        p.press((STAR, 60), (STAR | d, 150))
        p.run(150)
    q = Pad(dump, img, page=page(p))
    keep = page(p)
    n = q.m.ram[0x7F18]
    good = ours(p)
    ok(n == 4 and good != ours(Pad(dump, img)), f"{n} records")
    import random
    R = random.Random(3)
    for cut in range(0, 32):  # power lost while writing: only part of the record arrived
        x = bytearray(keep)
        x[(n - 1) * 32:n * 32] = x[(n - 1) * 32:n * 32]
        rec = bytes(R.randrange(5) for _ in range(24)) + struct.pack("<I", 0x32504238) + b"\xff" * 4
        x[n * 32:n * 32 + cut] = rec[:cut]
        q = Pad(dump, img, page=x)
        ok(ours(q) == good, f"damaged record cut at {cut}: {ours(q)}")
    for _ in range(20):
        q = Pad(dump, img, page=R.randbytes(4096))
        ok(ours(q) == theirs(Pad(dump, None)), "random page must give the default settings")
        q.press((STAR, 60), (STAR | DOWN, 200))
        q.run(200)
        ok(q.mode == 2, "still working")
    p = Pad(dump, img, mode=4, pct=80)
    p.press((STAR, 60), (STAR | DOWN, 400))
    p.run(200)
    a = ours(p)
    p.m.call(0x1045C, 0x12, 0, 0, 0)
    p.deliver()
    p.run(300)
    ok(a != ours(p) == theirs(p), "default light settings from the PC software")
    ok(ours(Pad(dump, img, page=page(p))) == ours(p), "kept")
    print("PC software resets the lights: both chips agree", ours(p) == theirs(p))
    p = Pad(dump, img, mode=4, pct=80)
    p.press((SQUARE | STAR, 100))
    p.run(6000)
    for _ in range(12):
        p.press((STAR, 90))
        p.run(500)
    ok(not p.m.spi.writes, "the percentage or a mode change must not write")
    print("percentage + 12 mode changes: writes on the main chip", len(p.m.spi.writes))
elif group == "hold":
    for image in (None, img):
        p = Pad(dump, image, mode=4)
        p.press((STAR, 90), (STAR | UP, 600))
        p.run(500)
        a = bytes(p.s.flash[0xF500:0xF700])
        p.buttons = STAR
        fr = p.run(9800)
        p.buttons = 0
        p.run(4000)
        print(
            "Star held 7.6 s", "stock" if image is None else "ours", "| mode", p.mode,
            "| settings changed", a != bytes(p.s.flash[0xF500:0xF700]), "| saves", p.s.saves,
            p.look()
        )
        ok(image is None or ours(p) == theirs(p), f"after the long hold {ours(p)} {theirs(p)}")
elif group == "power":
    for mode in (2, 3, 4, 8):
        for t in range(0, 420, 60):
            p = Pad(dump, img, mode=mode, pct=45)
            p.run(1700)
            p.buttons = SQUARE | STAR
            p.run(60 + t)
            p.buttons = 0
            p.run(t // 3)
            f = bytes(p.s.flash[0xF000:0xF800])
            q = Pad(dump, img, config=f, pct=45)
            q.run(1500)
            ok(
                q.mode == mode,
                f"power lost {t} ms after the combo in {mode}: came back as {q.mode}",
            )
    print("power loss while the percentage shows: checked")
    for theme in (2, 3, 4, 6, 7, 8):
        p = Pad(dump, img, mode=theme, pct=10)
        f = bytes(p.s.flash[0xF000:0xF800])
        q = Pad(dump, img, config=f, pct=10)
        q.run(1500)
        s = Pad(dump, None, config=f)
        s.run(1500)
        a = s.mode, s.look()
        s.press((STAR, 90))
        s.run(500)
        print(
            "saved mode", theme, "| ours after restart:", q.mode,
            uniq(q.run(1400))[:3] or q.look(), "| back on ORIGINAL firmware:", a, "-> Star tap ->",
            s.mode
        )
    for mode in (2, 4, 8):
        p = Pad(dump, img, mode=mode, pct=10)
        p.run(600)
        k = len(p.sentlog)
        p.power = 2
        p.run(60)
        k = len(p.sentlog)
        p.press((SQUARE, 60), (SQUARE | STAR, 200))
        p.run(2000)
        ok(
            {c for _, c, _ in p.sentlog[k:]} <= {4},
            f"charging while off in {mode}: sent {({c for _, c, _ in p.sentlog[k:]})}",
        )
        p.power = 1
        p.run(1500)
        ok(p.mode == mode, f"after power on again {p.mode}")
        p.test = 1
        p.run(60)
        k = len(p.sentlog)
        p.run(1000)
        ok({c for _, c, _ in p.sentlog[k:]} <= {4}, "test mode")
        health(p, f"power {mode}")
        p = Pad(dump, img, mode=mode)
        p.buttons = SQUARE
        p.run(60)
        p.buttons = SQUARE | STAR
        p.run(300)
        p.power = 0
        p.run(500)
        p.buttons = 0
        p.power = 1
        p.run(1500)
        ok(p.mode == mode, f"switched off during the percentage, mode {mode}: back as {p.mode}")
elif group == "pct":
    p = Pad(dump, img, mode=4)
    for v in range(1, 101):
        p.pct = v
        p.buttons = SQUARE
        p.run(60)
        p.buttons = SQUARE | STAR
        p.run(270)
        ok(p.look() == pat(v) and exact(p, v), f"{v}%: {p.look()} instead of {pat(v)}")
        if v in (1, 9, 15, 25, 42, 50, 55, 70, 75, 99, 100):
            print(f"{v:4}% ", p.look(), p.s.frames[-1][0])
    q = Pad(dump, img, mode=8)
    for v in range(1, 101):
        q.pct = v
        q.buttons = SQUARE
        q.run(60)
        q.buttons = SQUARE | STAR
        q.run(270)
        ok(q.look() == pat(v) and exact(q, v), f"off {v}%: {q.look()} instead of {pat(v)}")
    print("brightness in off mode", q.s.frames[-1][0], "| saves", p.s.saves, q.s.saves)
    health(p, "pct")
    health(q, "pct7")
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
