"""Percentage, charger and recording, with a simulated battery.

usage: test_battery.py <controller backup> <program> <group> <original program>
run_all.py knows all groups and starts them.
"""

import sys
import time
import random
import math
import struct

import locations
from controller_sim import *

dump, img, group, STOCK = sys.argv[1:5]
num = int("".join(c for c in group if c.isdigit()) or 0)
name = group.rstrip("0123456789")
fails = []
n = 0
lows = []
rnd = random.Random(num + 7)


def ok(cond, text):
    global n
    n += 1
    if not cond:
        fails.append(text)
        print("  FAIL", text)


# typical cell, 0..100 % in steps of 5
OCV = [
    3330, 3560, 3640, 3680, 3705, 3725, 3742, 3758, 3775, 3795, 3818, 3845, 3880, 3915, 3950, 3985,
    4020, 4060, 4100, 4145, 4195
]


class Cell:
    """A lithium cell with inner resistance and a real charger (constant current, then constant
    voltage until the current is small)."""

    def __init__(self, soc=1.0, mah=1000, ohm=.16, load=60, charge=480, noise=3, shift=0):
        self.soc, self.mah, self.ohm, self.load, self.cc, self.noise, self.shift = (
            soc, mah, ohm, load, charge, noise, shift
        )
        self.done = 0
        self.v = 0

    def ocv(self, s):
        x = max(0, s * 20)
        i = min(19, int(x))
        return OCV[i] + (OCV[i + 1] - OCV[i]) * (x - i) + self.shift

    def step(self, power, play=True):
        """One second -> millivolts"""
        u = self.ocv(self.soc)
        if self.soc < 0:
            u += self.soc * 20000
        if power:
            use = self.load if play else 8
            i = 0 if self.done else min(self.cc, max(0, (4202 - u) / self.ohm))
            if i < 48:
                self.done = 1
                i = 0
            self.soc += i / 3600 / self.mah
            self.v = u + i * self.ohm
        else:
            self.done = 0
            i = (self.load * rnd.uniform(.6, 1.5) if play else 6)
            self.soc -= i / 3600 / self.mah
            self.v = u - i * self.ohm
        return int(self.v + rnd.uniform(-self.noise, self.noise))


def drive(p, c, power, seconds=150000, until=None, watch=None, play=True, dock=0):
    """Runs the real battery routine second by second until switched off, "until" or the time is
    over."""
    p.cable, p.dock = (0, power) if dock else (power, 0)
    t = 0
    while t < seconds and not p.off:
        p.mv = c.step(power, play)
        p.done = c.done if power else 0
        p.seconds(1)
        t += 1
        if watch:
            watch(p, c, t)
        if until and until(p, c):
            break
        assert t < 149999, (
            f"never reached: shown {p.shown}, state {p.rec}, real charge {c.soc:.2f}, {p.mv} mV"
        )
    return t


def curve(p):
    f = p.pages
    return (
        struct.unpack_from("<I", f, 0x7000)[0] == 0x31564342, struct.unpack_from("<42H", f, 0x7004)
    )


def learned(p):
    return p.m.ram[R + 0x15]


def full(p, c):
    return p.shown == 100


def fresh(c, **kw):
    return SimPad(dump, img, mode=4, real=True, mv=int(c.v or c.ocv(c.soc)), settle=0, **kw)


def whole(p, c, reboots=0, state=0):
    """Charged completely, played until empty, charged completely."""
    drive(p, c, 1, until=lambda p, c: full(p, c) and p.m.ram[R + 0x13])
    ok(p.rec == 1, f"state {p.rec} while waiting for the first full charge")
    drive(p, c, 0, 5)
    ok(p.rec == 2, f"taken off full: state {p.rec}")
    if reboots:
        for _ in range(reboots):
            drive(p, c, 0, rnd.randrange(600, 9000))
            if p.off:
                break
            p.switch_off()
            ok(p.off, 'off')
            p = again(p, settle=0)
            ok(p.rec == 2, f"after power-on during the recording: state {p.rec}")
    drive(p, c, 0)
    ok(p.off, "must switch off when empty")
    q = again(p, settle=0, cable=1, state=state)
    ok(q.rec == 4, f"empty: state {q.rec}")
    drive(q, c, 1, until=lambda p, c: learned(p))
    return q


# a complete recording, with different cells, loads and restarts; afterwards the
# percentage must follow the real charge
if name == "Rec":
    c = [
        Cell(.5),
        Cell(.7, mah=1050, ohm=.22, load=75),
        Cell(.3, mah=900, ohm=.12, load=50, noise=6),
        Cell(.9, mah=980, load=95, shift=-8),
    ][num % 4]
    p = fresh(c)
    t0 = time.process_time()
    q = whole(p, c, reboots=(0, 3, 6, 1)[num % 4])
    good, tab = curve(q)
    ok(good and learned(q) and q.rec == 0, f"curve {good} state {q.rec}")
    d, ch = [x / 8 for x in tab[:21]], [x / 8 for x in tab[21:]]
    print("without power:", [round(x) for x in d])
    print("on the charger:", [round(x) for x in ch])
    print(
        "values:",
        len([1 for i in range(2040) if q.pages[0x5010 + 2 * i:0x5012 + 2 * i] != b"\xff\xff"]),
        len([1 for i in range(2040) if q.pages[0x6010 + 2 * i:0x6012 + 2 * i] != b"\xff\xff"]),
    )
    ok(
        all(a <= b for a, b in zip(d, d[1:])) and all(a <= b for a, b in zip(ch, ch[1:])),
        "tables must rise",
    )
    drive(q, c, 1, 300)
    ok(q.shown == 100, f"full: {q.shown}")
    log = []
    last = [q.shown, 0]
    steps = []
    top = c.soc

    def watch(p, c, t):
        if p.shown != last[0]:
            steps.append(p.shown - last[0])
            last[0] = p.shown
        if t % 60 == 0:
            log.append((100 * max(0, (c.soc - LOW) / (top - LOW)), p.shown, p.cable))

    LOW = 0.0  # where this cell really ends
    probe_c = Cell(1.0, c.mah, c.ohm, c.load, c.cc, c.noise, c.shift)
    s = 1.0
    while probe_c.ocv(s) - c.load * c.ohm > 3300 and s > 0:
        s -= .001
    LOW = s
    log.clear()
    # play down to about half, plug in for an hour, unplug, play to the end, charge completely
    a = drive(q, c, 0, until=lambda p, c: p.shown <= 50, watch=watch)
    before = q.shown
    drive(q, c, 1, 120, watch=watch)
    ok(abs(q.shown - before) <= 4, f"plugged in at {before}: {q.shown} after 2 minutes")
    drive(q, c, 1, 3000, watch=watch)
    before = q.shown
    drive(q, c, 0, 120, watch=watch)
    ok(abs(q.shown - before) <= 4, f"unplugged at {before}: {q.shown} after 2 minutes")
    drive(q, c, 0, watch=watch)
    k = len(log)
    err1 = [b - a for a, b, _ in log]
    end = q.shown
    r = again(q, settle=0, cable=1, state=0)
    last[0] = r.shown
    ok(learned(r) and abs(r.shown - end) <= 3, f"after power-on {r.shown}, before {end}")
    steps.clear() if 0 else None
    drive(r, c, 1, until=lambda p, c: p.shown == 100, watch=watch)
    err2 = [b - a for a, b, _ in log[k:]]
    print(
        "shown minus real, playing and one hour on the cable: from %.0f to %.0f, average %.1f"
        % (min(err1), max(err1), sum(map(abs, err1)) / len(err1))
    )
    print(
        "shown minus real, charging from empty: from %.0f to %.0f, average %.1f"
        % (min(err2), max(err2), sum(map(abs, err2)) / len(err2))
    )
    ok(max(map(abs, steps)) == 1, f"jumps {sorted(set(steps))}")
    ok(
        max(map(abs, err1 + err2)) <= 12,
        f"too far from the real charge: {min(err1 + err2):.0f} {max(err1 + err2):.0f}",
    )
    ok(sum(map(abs, err1 + err2)) / len(err1 + err2) <= 5, "average error")
    lows += [p.m.minsp, q.m.minsp, r.m.minsp]
    ok(
        all(0x2C000 <= a < 0x31000 for a, _ in q.m.spi.writes + r.m.spi.writes)
        and all(0x2C000 <= a < 0x31000 for a in q.m.spi.erases + r.m.spi.erases)
        and not q.m.spi.bad,
        "writes outside our pages",
    )
    print("saves of the last percentage:", [q.pages[0x3010 + 2 * i] for i in range(5)])
elif name == "Break":  # everything that can go wrong while recording
    c = Cell(.8)
    p = fresh(c)
    drive(p, c, 1, until=lambda p, c: p.m.ram[R + 0x13])
    drive(p, c, 0, 4000)
    ok(p.rec == 2, f"{p.rec}")
    drive(p, c, 1, 60)
    drive(p, c, 0, 100)
    ok(p.rec == 2, "one minute on the cable does not matter")
    drive(p, c, 1, 200)
    ok(p.rec == 1 and not learned(p), f"charging in between: starts again, state {p.rec}")
    q = again(p, settle=0)
    ok(q.rec == 1, f"also after power-on {q.rec}")
    drive(q, c, 0, 2000)
    ok(q.rec == 1, "waits for a full charge")
    drive(q, c, 1, until=lambda p, c: p.m.ram[R + 0x13])
    q.dock = 0
    drive(q, c, 0, 10)
    ok(q.rec == 2, f"new recording {q.rec}")
    w = q.pages[0x5000:0x6000]
    ok(w[4:12] == b"\xff" * 8, "fresh page")
    drive(q, c, 0)
    ok(q.off, "empty")
    e = again(q, settle=0, cable=1, state=0)
    ok(e.rec == 4, f"{e.rec}")
    keep = e.pages, c.soc
    drive(e, c, 1, 1500)
    ok(e.rec == 5, f"charging: {e.rec}")
    drive(e, c, 0, 60)
    drive(e, c, 1, 60)
    ok(e.rec == 5, "a short interruption")
    drive(e, c, 0, 200)
    ok(e.rec == 3, f"interrupted for long: {e.rec}")
    e = again(e, settle=0)
    ok(e.rec == 3, f"{e.rec}")
    drive(e, c, 0)
    ok(e.off, "empty again")
    f = again(e, settle=0, cable=1, state=0)
    ok(f.rec == 4, f"empty the second time: {f.rec}")
    drive(f, c, 1, 2000)
    f = again(f, settle=0)
    ok(f.rec == 5, f"restart while charging {f.rec}")
    drive(f, c, 1, until=lambda p, c: learned(p))
    ok(learned(f) and curve(f)[0], "finished after all that")
    lows += [p.m.minsp, q.m.minsp, f.m.minsp]
    # a charge that was not from empty, a discharge that was too short: must not give a curve
    c = Cell(.97)
    p = fresh(c)
    drive(p, c, 1, until=lambda p, c: p.m.ram[R + 0x13])
    drive(p, c, 0, 3000)
    c.soc = .004
    drive(p, c, 0)
    ok(p.off, "off")
    q = again(p, settle=0)
    ok(q.rec == 1, f"too short: {q.rec}")
elif name == "Cut":
    # power lost at any flash write or erase of a whole recording: afterwards it
    # must still work, with or without a curve
    c = Cell(1.0)
    p = fresh(c)
    drive(p, c, 1, until=lambda p, c: p.m.ram[R + 0x13])
    drive(p, c, 0, 5)
    soc = c.soc
    pages = bytearray(p.pages)
    v = [int(c.ocv(1 - i / 480) - 10) for i in range(480)]
    for i in range(470):
        struct.pack_into("<H", pages, 0x5010 + 2 * i, v[i])
    cc = Cell(0.02)
    charge = []
    while not cc.done:
        charge.append(cc.step(1, False))
    up = [sum(charge[i:i + 60]) // 60 for i in range(0, len(charge) - 60, 60)]
    base = bytes(pages)
    cuts = 0

    def finish(pg, tag):
        c = Cell(0.02)
        c.v = 3290
        q = SimPad(dump, img, mode=4, real=True, mv=3600, settle=0, pages=pg, cable=1, state=0)
        return q

    # stop after k bytes of the flash traffic of: end mark + erase C + mark C, then
    # curve erase + write
    class Cutter:
        def __init__(self, k):
            self.left = k

    def limited(q, k):
        spi = q.m.spi
        end = spi.end
        st = [k]

        def cut():
            t = spi.tx
            if t and t[0] in (2, 0x20):
                need = len(t) - 4 if t[0] == 2 else 8
                if st[0] <= 0:
                    raise Off
                if st[0] < need:
                    if t[0] == 2:
                        spi.tx = t[:4 + st[0]]
                        end()
                    else:
                        a = spi.addr() & ~0xFFF
                        q.m.flash[a:a + 0x1000] = bytes(
                            rnd.choice((0xFF, x)) for x in q.m.flash[a:a + 0x1000]
                        )
                    st[0] = 0
                    raise Off
                st[0] -= need
            end()

        spi.end = cut

    # empty: end mark (4), erase (8), then after power-on the mark of the charge page (4)
    for k in range(0, 24):
        q = SimPad(dump, img, mode=4, real=True, mv=3380, settle=0, pages=base)
        limited(q, k)
        q.seconds(200, mv=3380)
        q.seconds(60, mv=3290)
        ok(q.off, "off")
        r = again(q, settle=0, cable=1, state=0, mv=3500)
        limited(r, 3 if k % 2 else 99)
        r.seconds(20, mv=3500)
        r.off = False
        r = again(r, settle=0, cable=1, state=0, mv=3500)
        r.seconds(20, mv=3500)
        ok(r.rec in (1, 2, 3, 4, 5) and not learned(r), f"cut {k}: state {r.rec}")
        cuts += 1
    ready = bytearray(base)
    struct.pack_into("<I", ready, 0x5004, 0)
    struct.pack_into("<I", ready, 0x6000, 0x31434342)
    for i, x in enumerate(up):
        struct.pack_into("<H", ready, 0x6010 + 2 * i, x)
    good = None
    for k in [999] + list(range(0, 110, 3)):
        q = SimPad(
            dump, img, mode=4, real=True, mv=4200, settle=0, pages=bytes(ready), cable=1, done=1,
            state=0
        )
        ok(q.rec == 5, f"{q.rec}")
        limited(q, k)
        q.seconds(40, mv=4200)
        r = again(q, settle=0, mv=4200, done=1)
        g, tab = curve(r)
        if k == 999:
            good = tab
            ok(g and learned(r), "without a cut")
        ok(not learned(r) or tab == good, f"cut {k}: a wrong curve is in use")
        r.seconds(60, mv=4200)
        g, tab = curve(r)
        ok(
            learned(r) and tab == good or r.rec == 1,
            f"cut {k}: must finish or start again, state {r.rec}",
        )
        cuts += 1
    for k in range(0, 3):  # last percentage
        q = SimPad(
            dump,
            img,
            mode=4,
            real=True,
            mv=4100,
            settle=0,
            pages=r.pages if learned(r) else bytes(ready),
        )
        q.seconds(200, mv=3900)
        limited(q, k)
        q.switch_off()
        r2 = again(q, settle=0, mv=3900)
        ok(1 <= r2.shown <= 100, f"{r2.shown}")
    print("cuts tried:", cuts)
elif name == "Bad":  # recordings that make no sense must never give a curve
    for i in range(14):
        pg = bytearray(b"\xff" * 0x8000)
        struct.pack_into("<II", pg, 0x5000, 0x31444342, 0)
        struct.pack_into("<I", pg, 0x6000, 0x31434342)
        nd, nc = rnd.choice((95, 300, 1200, 2039)), rnd.choice((45, 120, 400, 2030))
        kind = i % 7
        dv = {
            0: lambda k: rnd.randrange(65535),
            1: lambda k: 3700,
            2: lambda k: 4100 - k * 400 // nd,
            3: lambda k: 3300 + k * 800 // nd,
            4: lambda k: 0,
            5: lambda k: rnd.choice((3300, 4200)),
            6: lambda k: 4190 - k * 800 // nd,
        }[kind]
        cv = {
            6: lambda k: 3300 + 700 * k // nc, 5: lambda k: 0x1234
        }.get(kind, lambda k: 3500 + 700 * k // nc)
        for k in range(nd):
            struct.pack_into("<H", pg, 0x5010 + 2 * k, dv(k) & 0xFFFF)
        for k in range(nc):
            struct.pack_into("<H", pg, 0x6010 + 2 * k, cv(k) & 0xFFFF)
        q = SimPad(
            dump, img, mode=4, real=True, mv=4200, settle=0, pages=bytes(pg), cable=1, done=1,
            state=0
        )
        q.seconds(60, mv=4200)
        g, tab = curve(q)
        lows.append(q.m.minsp)
        print(
            f"kind {kind}: {nd} + {nc} values ->",
            "curve " + str([x // 8 for x in tab[:21:5]] + [x // 8 for x in tab[21::5]])
            if g
            else "refused",
        )
        ok(kind == 3 or not g, f"kind {kind} accepted")
        ok(1 <= q.shown <= 100, f"{q.shown}")
        q.cable = q.done = 0
        q.seconds(400, mv=3700)
        ok(1 <= q.shown <= 100, f"{q.shown}")
elif name == "Old":
    # without a curve: the same percentage as the original while playing; on power
    # 100 only when finished
    c = Cell(1.0, noise=4)
    a = SimPad(dump, STOCK, mode=4, real=True, mv=4195, settle=0)
    b = SimPad(dump, img, mode=4, real=True, mv=4195, settle=0)
    worst = 0
    k = 0
    while not (a.off or b.off) and k < 90000:
        pw = int(k % 9000 >= 7000 and num % 2 == 0)
        mv = c.step(pw)
        k += 1
        for p in (a, b):
            p.cable = pw
            p.done = 0
            p.mv = mv
            p.seconds(1)
        if not pw:
            worst = (
                max(worst, abs(a.shown - b.shown))
                if a.shown != 100 and b.shown != 99 and k % 9000 > 700
                else worst
            )
        (
            ok(b.shown <= 99 or not pw, "100 on power although not finished")
            if b.shown > 99 and pw
            else None
        )
    ok(worst <= 1, f"differs from the original by {worst}")
    ok(a.off == b.off, "switches off at the same moment")
    ok(a.off or num % 2 == 0, "must reach empty")
    print(
        "seconds", k, "| biggest difference while playing:", worst, "| off", a.off, b.off,
        "| states", b.rec
    )
    n += 1
elif name == "RecLimit":
    # with a finished curve: reminder, dock light and settings at the chosen
    # percentage; num: 0/1 cable, 2/3 dock
    B_ = {0: 80, 1: 95, 2: 65, 3: 90}[num]
    c = Cell(1.0)
    p = fresh(c)
    q = whole(p, c)
    ok(learned(q), "curve")
    drive(q, c, 1, 200)
    ok(q.shown == 100 and not q.vib, f"{q.shown} {q.vib}")
    q.m.ram[B + 0x19] = B_
    d = num > 1
    at = []
    drive(q, c, 0, until=lambda p, c: p.shown <= B_ - 6)
    q.run(6000)
    ok(q.b(0x13) == 0, 'quiet before')
    q.vib.clear()
    q.dock = int(d)
    q.run(6000 if d else 60)

    def watch(p, c, t):
        if p.b(0x13) or t % 120 == 0:
            k = len(p.vib)
            p.run(1250 if p.b(0x13) else 60)
            (at.append((p.shown, p.ms // 1000)) if len(p.vib) > k else None)
        if d and p.docklight < 90 and not dark:
            dark.append(p.shown)

    dark = []
    drive(q, c, 1, watch=watch, dock=d, until=lambda p, c: c.done and p.shown == 100)
    drive(q, c, 1, 800, watch=watch, dock=d)
    q.run(4500 if d else 300)
    first = at[0][0] if at else None
    ok(first == B_, f"first reminder at {first}, chosen {B_}")
    ok(c.done and q.shown == 100, f"charged completely {q.shown}")
    if d:
        ok(
            dark and dark[0] == B_ and q.docklight == 0,
            f"dock light out at {dark}, now {q.docklight}",
        )
        ok(at[-1][1] - at[0][1] < 60, f"only one reminder in the dock: {at}")
    else:
        s = sorted({t for _, t in at})
        g = [b - a for a, b in zip(s, s[1:]) if b - a > 60]
        ok(len(g) > 5 and all(280 <= x <= 330 for x in g), f"every five minutes on the cable: {g}")
    q.run(2500)
    k = len(q.vib)
    drive(q, c, 0, 1200, watch=lambda p, c, t: p.run(60) if t % 100 == 0 else None)
    ok(len(q.vib) == k, f"silent when taken off: {q.vib[k - 1:]} now {q.ms}")
    print(
        "chosen", B_, "first reminder at", first, "dock light out at", dark[:1], "reminders",
        len({t // 60 for _, t in at})
    )
    lows.append(q.m.minsp)
elif name == "Ask":
    # the PC's battery question: the same answer as the original, more only for the word BAT?
    out = []

    def catch(m, pc):
        out.append(bytes(m.ld((m.r[0] + i) & 0xFFFFFFFF, 1) for i in range(0x3F)))
        m.r[0] = 1
        return m.r[14] & ~1

    HOOKS[0x10F68] = catch
    c = Cell(.63)
    P = [SimPad(dump, i, mode=4, real=True, mv=3850, settle=60) for i in (STOCK, img)]

    def ask(p, word):
        for i, b in enumerate(
            struct.pack("<HHH", 0x121, 0, 6) + b"\0" + word.ljust(4, b"\0") + b"\0" * 5
        ):
            p.m.ram[0x4000 + i] = b
        out.clear()
        w = len(p.m.spi.writes)
        p.m.call(0x1190C, 0x844000, 0x844002, 0)
        ok(len(out) == 1 and len(p.m.spi.writes) == w, f"{word}: {len(out)} answers")
        return out[0]

    for _ in range(3):
        for p in P:
            p.seconds(200, mv=3850)
            p.run(300)
        for w in (b"", b"PIN?", b"BAT", b"bat?", b"AT?B", b"\0BAT", b"????"):
            a, b = ask(P[0], w), ask(P[1], w)
            ok(a == b, f"{w}: {a.hex()} {b.hex()}")
    a, b = ask(P[0], b""), ask(P[1], b"BAT?")
    r = bytes(P[1].m.ram[R:R + 24])
    ok(b[0x18:0x34] == bytes([0xB8, 100, 3, P[1].shown]) + r, f"{b.hex()}")
    ok(
        a[:8] == b[:8] and a[12:0x18] == b[12:0x18] and a[0x34:] == b[0x34:],
        f"the rest unchanged {a.hex()} {b.hex()}",
    )
    print(b[0x18:0x34].hex(" "), "| voltage", struct.unpack_from("<H", r, 0)[0], "| state", r[0xE])
    P[1].run(600)
    ok(P[1].shown == P[0].shown, "goes on normally")
else:
    raise SystemExit("unknown group " + group)
print(
    group, ":", n, "checks,", len(fails), "failed | lowest stack", hex(min(lows)) if lows else "-",
    "| s", round(time.process_time(), 1)
)
