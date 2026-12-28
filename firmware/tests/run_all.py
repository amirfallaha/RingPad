#!/usr/bin/env python3
"""Runs the tests: the real programs of both devices, in the simulator. It opens no device.

    run_all.py                          every group, one for each processor core
    run_all.py --only speed_ring mouse_cable
    run_all.py --parallel 14 --limit 3600

Needs the four files in the folder backups and the programs of "build_all.py --history", see
docs/building.md. What each group printed goes to test-results.
"""

import argparse
import os
import pathlib
import re
import subprocess
import sys
import time

from locations import BACKUPS, BUILD, ROOT

HERE = pathlib.Path(__file__).resolve().parent


def numbered(name, count):
    return [f"{name}{i}" for i in range(count)]


# test file -> its groups. Each group is one run of its own.
GROUPS = {
    "lights": [
        "combo2", "combo3", "combo4", "combo8", "keep2", "keep3", "keep4", "keep8", "low2", "low3",
        "low4", "low8", "same", "cycle", "adjust2a", "adjust2b", "adjust3a", "adjust3b", "adjust4a",
        "adjust4b", "fixed", "pref20", "pref21", "pref40", "pref42", "pref3", "breath", "save1",
        "save2", "hold", "power", "pct", "prof2", "prof3", "prof4", "fuzz1", "fuzz2", "fuzz3",
        "fuzz4", "fuzz5", "fuzz6",
    ],
    "battery": [
        *numbered("Rec", 8), *numbered("RecLimit", 4), *numbered("Break", 2), *numbered("Cut", 2),
        *numbered("Bad", 2), *numbered("Old", 2), "Ask0",
    ],
    "settings": [
        *numbered("Alert", 4), "Alert10", "Alert11", "Alert12", "Alert13",
        *numbered("AlertNone", 2), *numbered("Dock", 4), "DockFull",
        "Fuzz101", "Fuzz102", "Fuzz103", "Fuzz104", "Fuzz105", "Fuzz106",
        *numbered("KeysP", 4), *numbered("KeysM", 4), "KeysS", "KeysHold",
        *numbered("KeysGame", 4), *numbered("KeysMap", 3), *numbered("Set", 4),
        *numbered("SetFlags", 4), "SetSave", *numbered("Limit", 4), *numbered("Perm", 4),
    ],
    "pc_keys_cable": [
        *numbered("Same", 4), *numbered("Cut", 2), *numbered("Btn", 4), *numbered("Fast", 3),
        "Many0", *numbered("Mac", 3), "Play0", *numbered("Loss", 2), "Never0", "Store0", "Radio0",
        "Junk0", "Wild0", "Stock0",
    ],
    "pc_keys_wireless": [
        *numbered("Lost", 6), *numbered("Mix", 3), *numbered("Btn", 5), *numbered("Mac", 3),
        *numbered("Fast", 6), *numbered("Both", 3), *numbered("Sleep", 3), *numbered("Junk", 3),
    ],
    "mouse_cable": [
        *numbered("After", 4), "Move", "Lost", "Wheel", *numbered("Same", 4), *numbered("Look", 8),
        *numbered("Combo", 4), "Page", "Fast", "Job", "Speed", *numbered("Fuzz", 6),
    ],
    "mouse_wireless": [
        "Ring", *numbered("Lost", 3), *numbered("Move", 3), "Start", *numbered("Fast", 4),
        *numbered("Click", 2), *numbered("Job", 2), "Mix",
    ],
    "speed_ring": [
        *numbered("Steps", 2), "Old", *numbered("Right", 24), *numbered("First", 8),
        *numbered("Off", 4), *numbered("Loss", 4), *numbered("Prof", 6), *numbered("Fuzz", 12),
    ],
    "interrupted_install": ["all"],
    "dongle_install": ["save", "way", "refuse", "lost", *numbered("cut", 8)],
}


class Job:
    """One group of one test file."""

    def __init__(self, test, group, results, program):
        self.name = f"{test} {group}"
        self.output = results / f"{test}-{group}.txt"
        controller = [BACKUPS / "controller-full.bin", program]
        dongle = [BACKUPS / "dongle-full.bin", BUILD / "ringpad-dongle.bin"]
        if test.endswith("wireless"):
            arguments = [*controller, *dongle, group]
        elif test.startswith("dongle"):
            arguments = [*dongle, group, BACKUPS / "dongle-stock.bin"]
        else:
            arguments = [*controller, group, BACKUPS / "controller-stock.bin"]
        script = HERE / f"test_{test}.py"
        self.command = [sys.executable, "-B", str(script), *map(str, arguments)]
        self.process = None

    def start(self):
        flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        with open(self.output, "w", encoding="utf-8") as out:
            self.process = subprocess.Popen(
                self.command,
                stdout=out,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=flags,
            )

    def running(self):
        return self.process is not None and self.process.poll() is None

    def checks(self):
        """How many checks were made, or None if anything went wrong."""
        if self.process is None or self.process.returncode != 0:
            return None
        lines = self.output.read_text(encoding="utf-8").strip().splitlines()
        found = re.search(r": (\d+) checks, 0 failed", lines[-1]) if lines else None
        return int(found[1]) if found else None


def run(jobs, parallel, limit):
    end = time.time() + limit
    waiting = list(jobs)
    while waiting or any(job.running() for job in jobs):
        if time.time() > end:
            for job in filter(Job.running, jobs):
                job.process.kill()
                job.process.wait()
            return
        while waiting and sum(job.running() for job in jobs) < parallel:
            waiting.pop(0).start()
        time.sleep(0.2)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--only", nargs="+", choices=GROUPS, metavar="TEST", help=", ".join(GROUPS))
    parser.add_argument("--parallel", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--limit", type=int, default=7200, help="seconds, then it stops")
    parser.add_argument("--program", default=str(BUILD / "ringpad-controller-v12.bin"))
    parser.add_argument("--results", default=str(ROOT / "test-results"))
    options = parser.parse_args()

    results = pathlib.Path(options.results)
    results.mkdir(parents=True, exist_ok=True)
    jobs = [
        Job(test, group, results, options.program)
        for test in options.only or GROUPS
        for group in GROUPS[test]
    ]
    started = time.time()
    run(jobs, options.parallel, options.limit)

    counts = [job.checks() for job in jobs]
    for job, count in zip(jobs, counts):
        if count is None:
            text = job.output.read_text(encoding="utf-8") if job.output.exists() else "not started"
            print(f"##### {job.name}\n{text[-1500:]}")
    good = [count for count in counts if count is not None]
    seconds = round(time.time() - started)
    print(f"{len(good)} of {len(jobs)} groups without a failure, {sum(good)} checks, {seconds} s")
    sys.exit(0 if len(good) == len(jobs) else 1)


if __name__ == "__main__":
    main()
