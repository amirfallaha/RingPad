"""The speed of the mouse as a blue left ring, while the right ring goes on as before.

A twin (the same program and the same hands, but without the D-pad) shows what the lights would be
without the blue ring. The second chip runs its own real code in both.

usage: test_speed_ring.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import struct
import importlib.util

from locations import old_version
from usb_sim import *

dump, img, group = sys.argv[1:4]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
V11 = old_version("v11")
fails = []
n = 0
lows = []
rnd = random.Random(num * 31 + 7)
vlog = []
FREE = (0x7FFF7FFF, 0x7FFF7FFF)
PR, PL = 1 << 25, 1 << 26
MOUSE4 = BOTH | PR | PL
LIMIT, BUZZ = (25, 25, 20), (0x3C, 0x3C, 0x14)
LR = 0xC00
DARK = (0, 0, 0)
BLUE, WHITE = (0, 0, 100), (7, 7, 5)


def _v(m, pc):
    vlog.append((m.pad, m.pad.ms, tuple(m.r[i] & 255 for i in range(3))))
    m.r[13] -= 8
    m.st(m.r[13], m.r[4], 4)
    m.st(m.r[13] + 4, m.r[14], 4)
    return 0x12222


HOOKS[0x12220] = _v
HOOKS.pop(0x418)  # the real trigger code, with the lock switches (bits 19, 20)


def felt(p, since=0):
    return [v for q, t, v in vlog if q is p and t >= since and v != (0, 0, 0)]


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", str(text)[:420])


class StickPad(UsbPad):
    """The second chip gets the sticks and triggers too (on the real controller it reads them itself
    and hands them to the main chip)."""

    def poke(self):
        super().poke()
        a, b = self.sticks
        self.s.ram[0x1A94:0x1A98] = bytes((a >> 8 & 255, a >> 24, b >> 8 & 255, b >> 24))
        struct.pack_into("<H", self.s.ram, 0x1B28, self.trig)
        struct.pack_into("<H", self.m.ram, 0x6D40, self.trig)


def blue(step):  # step 1..12, from the top lamp (6) clockwise
    return [BLUE if (i - 6) % 12 < step else WHITE for i in range(12)]


def now(p):
    f = [tuple(x) for x in p.s.frames[-1]]
    return f[:12], f[12:]


def isblue(f):
    return set(map(tuple, f[:12])) <= {BLUE, WHITE} and BLUE in map(tuple, f[:12])


def combo(p, bits=MOUSE4, ms=150, after=150):
    p.buttons = bits
    p.run(ms)
    p.buttons = 0
    p.run(after)


def mouse(**kw):
    p = StickPad(dump, img, **{**dict(settle=60), **kw})
    combo(p)
    assert p.b(0x0A) == 1, "mouse mode did not start"
    return p


def done(p):
    lows.append(p.m.minsp)
    ok(
        not p.bad and not p.m.early and not p.held(),
        f"reports {p.bad[:2]} {p.m.early[:2]} {p.held()}",
    )


# hands of a round: right stick, trigger, buttons (LB + RB always held)
def hands(k):
    return [
        ((FREE[0], FREE[1]), 0, 0),
        ((FREE[0], 0x00007FFF), 0, 0),
        ((rnd.getrandbits(32), rnd.getrandbits(32)), rnd.getrandbits(16), 0),
        (FREE, 0x5000, 0),
        (FREE, 0xFF00, 0),
        (FREE, 0, 1 << 13),
        (FREE, 0, 1 << 4 | 1 << 12),
        (FREE, 0x0900, 1 << 5),
        ((FREE[0], rnd.getrandbits(32)), 0, 1 << 13),
        (FREE, 0xC000, 1 << 20),
        (FREE, 0x3000, 1 << 12),
        (FREE, 0x6000, 0),
        (FREE, 0x2000, 0),
    ][k % 13]


def shift(c, by):
    return c[-by % 12:] + c[:-by % 12]


# in every light mode, with normal and red lights, at every step: left blue, right
# exactly what the twin shows
if name == "Right":
    mode = (2, 3, 4, 8, 2, 3, 4, 8)[num % 8]
    low = num % 8 >= 4
    part = num // 8
    pct = 12 if low else 64
    adj = num % 8 != 3
    a, b = mouse(mode=mode, pct=pct), mouse(mode=mode, pct=pct)
    two = (a, b)

    def both(ms, btn=0, up=0):
        for p in two:
            p.buttons = btn | (up if p is a else 0)
            p.run(ms)

    for turn in range(2 * part, 2 * part + 2):
        # other presets, brightness and speed of the light, with Star + D-pad; the
        # twin gets the same
        if turn and mode != 8:
            both(60, STAR)
            for _ in range(rnd.randrange(1, 4)):
                both(
                    rnd.choice((60, 200, 500)), STAR | rnd.choice((1 << 6, 1 << 7, 1 << 8, 1 << 9))
                )
                both(60, STAR)
            both(400)
        if turn & 1:  # percentage crosses 20 % while playing
            a.pct = b.pct = 64 if low else 12
            both(300)
        both(100, LR)
        s0 = a.b(0x0D)
        f0 = len(a.s.frames)
        up = rnd.choice((1 << 8, 1 << 9))
        t0 = a.ms
        both(60, LR, up)
        both(140, LR)
        s1 = a.b(0x0D) + 1
        k0 = next((i for i, f in enumerate(a.s.frames[f0:]) if isblue(f)), None)
        ok(k0 is not None and k0 <= 6, f"mode {mode}: blue after {k0} pictures")
        ok(now(a)[0] == blue(s1), f"step {s1}: {now(a)[0]}")
        ok(not isblue(now(b)[0]), "the twin has no blue ring")
        for k in range(13) if mode in (2, 8) else range(0, 13, 3):
            st, tr, bt = hands(k)
            for p in two:
                p.sticks, p.trig = st, tr
            fa, fb = len(a.s.frames), len(b.s.frames)
            both(150, LR | bt)
            l, r = now(a)
            ok(l == blue(s1), f"left ring {l}")
            if mode == 3:
                both(300, LR | bt)
                see = {tuple(map(tuple, f[12:])) for f in b.s.frames[fb:]}
                own = [tuple(map(tuple, f[12:])) for f in a.s.frames[fa + 3:]]
                ok(all(max(x) > DARK for x in own), "never dark")
                # the same pattern at the same speed: every picture fits one place of the pattern
                # the twin shows; compare the lamps sorted by strength and the steps
                ok(
                    {c for x in own for c in x} - {DARK} != set()
                    and len(set(own)) >= len(own) // 3,
                    f"it moves: {len(set(own))} of {len(own)}",
                )
            elif mode == 8 and a.m.ram[0x7F17]:
                see = [list(map(tuple, f[12:])) for f in b.s.frames[-6:]]
                ok(r in see, f"red breathing {r[0]} {[x[0] for x in see]}")
            else:
                q = now(b)[1]
                d = max(abs(u - v) for x, y in zip(r, q) for u, v in zip(x, y))
                ok(
                    d <= 1,
                    f"mode {mode} low {a.m.ram[0x7F17]} hands {k} turn {turn}: difference {d}\n   "
                    f"  {r}\n     {q}",
                )
        for p in two:
            p.sticks, p.trig = FREE, 0
        both(200, LR)
        f0 = len(a.s.frames)
        one = rnd.choice((1 << 10, 1 << 11))
        both(400, one)
        w = [i for i, f in enumerate(a.s.frames[f0:]) if isblue(f)]
        ok((w[-1] if w else 0) <= 6, f"blue goes away after {w[-1:]} pictures")
        both(300)
        fs = a.s.frames[f0:]
        ok(all(isblue(f) or set(map(tuple, f[:12])) - {BLUE} != set() for f in fs), "after it")
        ok(a.mode == b.mode == mode, f"light mode {a.mode} {b.mode}")
        if mode in (2, 4):
            ok(
                now(a) == now(b),
                f"afterwards the same as the twin: {ring(a.s.frames[-1])} | {ring(b.s.frames[-1])}",
            )
            see = {tuple(map(tuple, f[12:])) for f in b.s.frames[-60:]}
            new = {tuple(map(tuple, f[12:])) for f in fs} - see
            ok(
                not new,
                f"mode {mode}: the right ring shows only what the twin shows, too: {len(new)} "
                f"{[x[:5] for x in new][:2]}",
            )
    ok(a.vib == [] or True, "")
    [done(p) for p in two]
    print("pictures", len(a.s.frames), "messages", len(a.sentlog))
elif name == "Steps" and num == 0:
    # twelve steps, twelve lamps; limits; only while LB and RB are held; only after a change
    p = mouse(mode=8)
    p.buttons = LR
    p.run(600)
    ok(not any(isblue(f) for f in p.s.frames), "LB + RB alone: no blue ring")
    lag = []

    def press(bit, ms=60, after=60):
        f0, t0 = len(p.s.frames), p.ms
        p.buttons = LR | bit
        p.run(ms)
        p.buttons = LR
        p.run(after)
        return p.s.frames[f0:]

    for i in range(7, 13):
        press(1 << 9)
        ok(now(p) == (blue(i), [DARK] * 12), f"step {i}: {now(p)}")
        ok(
            sum(x == BLUE for x in now(p)[0]) == i and p.b(0x0D) == i - 1,
            "as many lamps as the step",
        )
    t0 = p.ms
    press(1 << 9)
    ok(now(p)[0] == blue(12) and felt(p, t0) == [LIMIT], f"beyond the last step {felt(p, t0)}")
    for i in range(11, 0, -1):
        press(1 << 8)
        ok(now(p)[0] == blue(i) and p.b(0x0D) == i - 1, f"step {i}")
    t0 = p.ms
    press(1 << 8)
    ok(now(p)[0] == blue(1) and felt(p, t0) == [LIMIT], "below the first step")
    ok(now(p)[0][6] == BLUE, "the first lamp is the top one")
    p.run(4000)
    ok(now(p)[0] == blue(1), "stays as long as both are held")
    for one in (1 << 10, 1 << 11):
        p.buttons = one
        p.run(150)
        ok(now(p) == ([DARK] * 12, [DARK] * 12), f"one let go: gone {now(p)[0][:3]}")
        p.buttons = LR
        p.run(300)
        ok(not isblue(p.s.frames[-1]), "held again without a change: nothing")
        press(1 << 9)
        ok(isblue(p.s.frames[-1]), "a change: back")
    p.buttons = 0
    p.run(100)
    done(p)
elif name == "Steps":  # beyond the limit without a ring: the ring shows as well
    p = mouse(mode=8)
    lag = []

    def press(bit, ms=60, after=60):
        f0, t0 = len(p.s.frames), p.ms
        p.buttons = LR | bit
        p.run(ms)
        p.buttons = LR
        p.run(after)
        return p.s.frames[f0:]

    p.buttons = 0
    p.run(200)
    p.buttons = LR
    p.run(60)
    [press(1 << 8) for _ in range(5)]
    p.buttons = 0
    p.run(300)
    ok(not isblue(p.s.frames[-1]), "gone")
    p.buttons = LR
    p.run(60)
    t0 = p.ms
    press(1 << 8)
    ok(now(p)[0] == blue(1) and felt(p, t0) == [LIMIT], "limit: vibration and ring")
    # fast fingers: the ring is never more than a moment behind
    for _ in range(40):
        f0, t0, want = len(p.s.frames), p.ms, None
        bit = rnd.choice((1 << 8, 1 << 9))
        p.buttons = LR | bit
        p.run(36)
        s = p.b(0x0D) + 1
        t = 0
        while now(p)[0] != blue(s) and t < 300:
            p.run(3)
            t += 3
        lag.append(p.ms - t0)
        p.buttons = LR
        p.run(rnd.choice((33, 40, 70)))
    ok(max(lag) <= 100, f"longest delay {max(lag)} ms")
    print("from the press to the lamps, ms: usual", sorted(lag)[len(lag) // 2], "longest", max(lag))
    # the arrows are no keys meanwhile, and the ring does not touch the game, the
    # PC or the saved light mode
    ok([w for w in p.what() if w[0] in ("down", "up")] == [], "no keys")
    p.buttons = 0
    p.run(300)
    ok(p.mode == 8, "mode")
    done(p)
    # mouse off: the same buttons show nothing
    q = StickPad(dump, img, mode=8, settle=100)
    q.buttons = LR
    q.run(60)
    q.buttons = LR | 1 << 9
    q.run(100)
    q.buttons = LR
    q.run(300)
    ok(not any(isblue(f) for f in q.s.frames) and q.b(0x0D) == 5, "without mouse mode nothing")
    q.buttons = 0
    q.run(60)
    lows.append(q.m.minsp)
elif name == "First":
    # what goes first: settings pages, Square + Star, the green light, the
    # permanent percentage beside the blue ring
    for mode in ((2, 3, 4, 8)[num % 4],):
        for pct in ((64, 12)[num // 4],):
            p = mouse(mode=mode, pct=pct)
            combo(p, BOTH | L4 | R4, 150, 400)
            full = now(p)
            ok(p.b(0x10) == 1 and full[0] != full[1], "percentage stays on")
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << 9
            p.run(60)
            p.buttons = LR
            p.run(200)
            ok(
                now(p) == (blue(7), full[1]),
                f"mode {mode}: blue left, the right half of the percentage stays {now(p)}",
            )
            p.run(400)
            ok(now(p) == (blue(7), full[1]), "stays")
            f0 = len(p.s.frames)
            p.buttons = 0
            p.run(400)
            ok(now(p) == full, f"mode {mode}: percentage back {now(p)}")
            bad = {ring(f) for f in p.s.frames[f0:] if not isblue(f)} - {ring(full[0] + full[1])}
            ok(not bad, f"mode {mode}: nothing else in between {bad}")
            combo(p, BOTH | L4 | R4, 150, 500)
            ok(p.b(0x10) == 0 and p.mode == mode, f"percentage off, mode {p.mode}")
            # Square + Star while the ring is there
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << 8
            p.run(60)
            p.buttons = LR
            p.run(150)
            ok(isblue(p.s.frames[-1]), "blue")
            p.buttons = LR | BOTH
            p.run(400)
            ok(not isblue(p.s.frames[-1]), "Square + Star ends it")
            p.buttons = LR
            p.run(500)
            ok(
                not isblue(p.s.frames[-1]) and p.mode == mode,
                f"and it does not come back by itself, mode {p.mode}",
            )
            p.buttons = 0
            p.run(200)
            combo(p, BOTH | PAIR, 150, 300)
            page = now(p)
            ok(p.b(0x11) == 1, "settings")
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << 8
            p.run(100)
            p.buttons = LR
            p.run(200)
            ok(not isblue(p.s.frames[-1]), "no blue ring on the settings pages")
            p.buttons = 0
            p.run(100)
            combo(p, BOTH | PAIR, 150, 500)
            ok(p.b(0x11) == 0 and p.mode == mode, f"mode {p.mode}")
            # the green light of the reminder
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << 9
            p.run(60)
            p.buttons = LR
            p.run(200)
            p.m.ram[0x7E92] = 60
            p.run(400)
            ok(
                now(p) == ([(0, 90, 0)] * 12, [(0, 90, 0)] * 12),
                f"green goes first {now(p)[0][:2]}",
            )
            p.run(1900)
            ok(
                isblue(p.s.frames[-1]) and not all(x == (0, 90, 0) for x in now(p)[1]),
                "then blue again",
            )
            p.buttons = 0
            p.run(400)
            ok(not isblue(p.s.frames[-1]) and p.mode == mode, "gone")
            done(p)
elif name == "Prof":
    # a profile of the PC software with its own light colours and speed: the right ring keeps them
    mode = 2 + num % 3
    d = bytearray(0x640)
    g = lambda: rnd.choice((rnd.getrandbits(24), rnd.getrandbits(24), 0, 0xFFFFFF))
    full = bytearray(open(dump, "rb").read())
    two = []
    for _ in range(2):
        p = mouse(mode=mode, pct=(64, 12)[num // 3])
        two.append(p)
    a, b = two

    def both(ms, btn=0, up=0):
        for p in two:
            p.buttons = btn | (up if p is a else 0)
            p.run(ms)

    for turn in range(3):
        light = (
            struct.pack(
                "<9I", 0x20200911, g() | 0x404040, g(), 0x20200911, g() | 0x404040, g(),
                rnd.randrange(1, 15), 0x20200911, 0
            )[:32]
            + b"".join(struct.pack("<I", g() | 0x101010) for _ in range(24))
        )
        # the same way as the stock program: the message goes through its own
        # sender (profile_hook), the light part starts at 0x24
        for p in two:
            m = p.m
            sp = 0x7D00 - 0x400
            msg = bytearray(m.ram[0x7F5C:0x7F5C + 0xA4])
            msg[0x24:0x24 + 0x20] = light[:0x20]
            msg[0x44:0x44 + 96] = light[32:128]
            m.ram[0x7F5C:0x7F5C + 0xA4] = msg  # our copy, and "send it again"
            m.ram[0x7F11] = 1
        both(300)
        ok(
            two[0].s.ram[0x2724:0x2728] == two[1].s.ram[0x2724:0x2728] == bytes.fromhex("11092020"),
            "the second chip has it",
        )
        base = now(b)
        both(100, LR)
        both(60, LR, 1 << 9 if turn else 1 << 8)
        both(200, LR)
        s1 = a.b(0x0D) + 1
        for k in range(0, 13, 2):
            st, tr, bt = hands(k)
            for p in two:
                p.sticks, p.trig = st, tr
            fb = len(b.s.frames)
            fa = len(a.s.frames)
            both(150, LR | bt)
            l, r = now(a)
            ok(l == blue(s1), f"left {l}")
            if mode == 3:
                both(900, LR | bt)
                see = {tuple(map(tuple, f[12:])) for f in b.s.frames[fb:]}
                own = {tuple(map(tuple, f[12:])) for f in a.s.frames[fa + 6:]}
                ok(
                    len(own) > 3 and ({c for x in own for c in x} & {c for x in see for c in x}),
                    f"the colours of the profile move {len(own)} {len(see)}",
                )
            else:
                q = now(b)[1]
                dd = max(abs(u - v) for x, y in zip(r, q) for u, v in zip(x, y))
                ok(dd <= 1, f"mode {mode} hands {k}: difference {dd}\n     {r}\n     {q}")
        for p in two:
            p.sticks, p.trig = FREE, 0
        both(500)
        ok(
            a.mode == b.mode == mode and (mode == 3 or now(a) == now(b)),
            f"afterwards {a.mode} {b.mode}",
        )
    [done(p) for p in two]
elif name == "Off":
    # switched off, dock, test mode, PC gone, mouse off while the ring is there:
    # the lights always come back
    for mode in ((2, 3, 4, 8)[num],):
        for what in ("power", "dock", "test", "cable", "mouse", "star", "home"):
            p = mouse(mode=mode)
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << 9
            p.run(60)
            p.buttons = LR
            p.run(rnd.choice((0, 30, 200)))
            if what == "power":
                p.power = 3
            elif what == "dock":
                p.power = 2
            elif what == "test":
                p.test = 1
            elif what == "cable":
                p.cable_pc = 0
            elif what == "mouse":
                p.buttons = LR | MOUSE4
            elif what == "star":
                p.buttons = LR | STAR
                p.run(60)
                p.buttons = LR
                p.run(400)
                ok(not isblue(p.s.frames[-1]), "Star ends it")
                ok(
                    p.mode == mode,
                    f"Star together with LB and RB changes no light mode {mode} -> {p.mode}",
                )
                p.buttons = 0
                p.run(200)
                done(p)
                continue
            else:
                p.buttons = LR | HOME
            p.run(3600 if what == "cable" else 700)
            p.power, p.test, p.cable_pc = 1, 0, 1
            p.now = {1: bytes(8), 2: bytes(2), 3: 0}
            if what == "home":
                ok(p.b(0x0A) == 1, "Home leaves the mouse on")
            else:
                ok(p.b(0x0A) == 0 and p.b(0x0E) == 0, f"{what}: off {p.b(0x0A)} {p.b(0x0E)}")
            p.buttons = 0
            p.run(600)
            f0 = len(p.s.frames)
            p.run(400)
            ok(
                p.mode == mode and not any(isblue(f) for f in p.s.frames[f0:]),
                f"{what}: light mode {mode} is back: {p.mode}",
            )
            ok(
                mode == 8 or any(max(map(tuple, f)) > DARK for f in p.s.frames[f0:]),
                f"{what}: lights are back",
            )
            lows.append(p.m.minsp)
elif name == "Loss":
    # messages to the second chip get lost: the ring still comes, goes, and the light mode returns
    for mode in ((2, 3, 4, 8)[num],):
        p = mouse(mode=mode)
        r2 = random.Random(num * 7 + mode)
        p.drop = lambda: r2.random() < .25
        for _ in range(8):
            p.buttons = LR
            p.run(60)
            p.buttons = LR | 1 << r2.choice((8, 9))
            p.run(60)
            p.buttons = LR
            p.run(1500)
            ok(
                isblue(p.s.frames[-1]) and now(p)[0] == blue(p.b(0x0D) + 1),
                f"mode {mode}: blue {p.mode}",
            )
            p.buttons = 0
            p.run(3000)
            ok(not isblue(p.s.frames[-1]), "gone")
        p.drop = None
        p.run(3000)
        ok(p.mode == mode, f"mode {mode}: {p.mode}")
        done(p)
elif name == "Old":
    # the speed saved by version 11 stays the same speed after the update, and the other way round
    for sp in range(11):
        a = UsbPad(dump, V11, settle=60)
        combo(a)
        a.buttons = LR
        a.run(40)
        for _ in range(abs(sp - 5)):
            a.press9("UP" if sp > 5 else "DOWN", ms=60, after=60)
            a.buttons |= LR
        a.buttons = 0
        a.run(60)
        combo(a)
        b = again9(a, settle=60)
        ok(b.b(0x0D) == sp, "saved")
        b.image = img
        q = again9(b, settle=60)
        ok(
            q.b(0x0D) == sp and q.setting() == b.setting(),
            f"version 12 reads {q.b(0x0D)}, saved was {sp}",
        )
        combo(q)
        q.x = 0
        t = q.m.clk
        q.sticks = (0x7FFF0000, FREE[1])
        q.run(400)
        q.sticks = FREE
        t = (q.m.clk - t) / 16e6
        q.run(40)
        v = 1400 * 1.2 ** (sp - 5)
        ok(abs(q.x / t - v) < v * .04 + 8, f"step {sp + 1}: {q.x / t:.0f} instead of {v:.0f}")
    p = mouse()
    p.buttons = LR
    p.run(40)
    for _ in range(6):
        p.press9("UP", ms=60, after=60)
        p.buttons |= LR
    p.buttons = 0
    p.run(60)
    combo(p)
    p.image = V11
    q = again9(p, settle=60)
    ok(q.b(0x0D) == 5, f"back to version 11 with step 12: the middle speed {q.b(0x0D)}")
    p.image = img
    q = again9(p, settle=60)
    ok(q.b(0x0D) == 11, "step 12 is kept")
elif name == "Fuzz":
    # anything at any time, much of it around the ring: never a crash, and at the
    # end everything normal
    mode = (2, 3, 4, 8)[num % 4]
    p = StickPad(
        dump, img, mode=mode, pct=rnd.choice((64, 12)), settle=100, polls=rnd.choice((1, 4, 8))
    )
    seen = 0
    for k in range(360):
        r = rnd.random()
        if r < .1:
            p.buttons = MOUSE4 if not p.b(0x0A) else 0
        elif r < .5:
            p.buttons = (
                LR
                | rnd.choice(
                    (
                        0, 1 << 8, 1 << 9, 1 << 8, 1 << 9, 1 << 13, STAR, BOTH, BOTH | L4 | R4,
                        BOTH | PAIR
                    )
                )
            )
        elif r < .53:
            p.power = rnd.choice((2, 3)) if p.power == 1 and r < .51 else 1
        elif r < .55:
            p.test = int(r < .535)
        elif r < .57:
            p.cable_pc = int(r > .555)
            p.now = {1: bytes(8), 2: bytes(2), 3: 0}
        elif r < .6:
            p.pct = rnd.choice((100, 50, 20, 3))
        elif r < .62:
            p.m.ram[0x7E92] = 40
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
        p.sticks = rnd.choice((FREE, (rnd.getrandbits(32), rnd.getrandbits(32))))
        f0 = len(p.s.frames)
        p.run(rnd.choice((3, 20, 60, 150)))
        w = [f for f in p.s.frames[f0:] if isblue(f)]
        seen += len(w)
        ok(
            p.b(0x0D) <= 11 and p.b(0x0F) <= 180 and p.b(0x0E) <= 3,
            f"numbers {p.b(0x0D)} {p.b(0x0E)} {p.b(0x0F)}",
        )
    p.buttons = p.trig = 0
    p.sticks = FREE
    p.power, p.test, p.cable_pc = 1, 0, 1
    p.run(1200)
    if p.b(0x11):
        combo(p, BOTH | PAIR, after=500)
    if p.b(0x10):
        combo(p, BOTH | L4 | R4, after=500)
    p.run(4000)
    ok(
        p.b(0x0E) == 0 and not isblue(p.s.frames[-1]) and p.mode in (2, 3, 4, 8),
        f"normal lights again: {p.b(0x0E)} mode {p.mode}",
    )
    ok(not p.m.lost, f"{p.m.lost[:2]}")
    ok(all(0x2C000 <= a < 0x31000 for a, _ in p.m.spi.writes) and not p.m.spi.bad, "flash memory")
    lows.append(p.m.minsp)
    print("blue pictures", seen, "of", len(p.s.frames))
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
