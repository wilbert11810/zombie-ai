"""Benchmark the original A* against a candidate on the real game grid.

For every route it checks three things, and exits non-zero if any fails:
  1. identical  - the candidate returns exactly the same list as the original;
  2. shortest   - len(path) equals the BFS shortest length;
  3. valid      - every step is walkable, moves exactly one cell, and the
                  path ends at the goal.

Usage:
  python bench/benchmark.py                          # original vs astar/optimised.py
  python bench/benchmark.py --candidate original     # baseline, expect ~1.0x
  python bench/benchmark.py --candidate path/to.py   # any file with a_star()
  python bench/benchmark.py --routes 20 --checks-only   # quick check, no timing
  python bench/benchmark.py --label "Lazy g_score"   # also record a row in the
                                                     # step-by-step table
  python bench/benchmark.py --baseline old.py --candidate new.py
                       # head-to-head of any two versions, e.g. one step
                       # against the previous one; prints only, doesn't
                       # touch results.md
"""
import argparse
import importlib.util
import math
import platform
import random
import statistics
import sys
import time
from collections import namedtuple
from pathlib import Path

from bfs import bfs_length
from grid import HEIGHT, WIDTH, build_grid, check_grid

ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(__file__).resolve().parent / "results.md"
SEED = 2026

# a_star() reads .x and .y from its start and goal, like the game's Vector2D
Point = namedtuple("Point", "x y")

SHORT_MAX, MEDIUM_MAX = 200, 600  # route length bands, in steps


def load(name):
    """Load a_star from astar/<name>.py, or from a file path."""
    path = Path(name)
    if path.suffix != ".py":
        path = ROOT / "astar" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"candidate_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.a_star, path


def make_routes(grid, count, rng):
    """Random walkable start/goal pairs; unreachable pairs are redrawn."""
    walkable = [cell for cell, node in grid.items() if node["walkable"]]
    routes, redrawn = [], 0
    while len(routes) < count:
        start, goal = rng.choice(walkable), rng.choice(walkable)
        if start == goal:
            continue
        length = bfs_length(grid, start, goal)
        if length is None:
            redrawn += 1
            continue
        routes.append((start, goal, length))
    return routes, redrawn


def band(length):
    if length <= SHORT_MAX:
        return "short"
    return "medium" if length <= MEDIUM_MAX else "long"


def valid_steps(grid, start, goal, path):
    prev = start
    for cell in path:
        node = grid.get(cell)
        if node is None or not node["walkable"]:
            return False
        if abs(cell[0] - prev[0]) + abs(cell[1] - prev[1]) != 1:
            return False
        prev = cell
    return prev == goal


def timed(fn, *args):
    t0 = time.perf_counter()
    result = fn(*args)
    return time.perf_counter() - t0, result


def p95(values):
    """Nearest-rank 95th percentile."""
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def os_name():
    # Python reports Windows 11 as release "10"; build 22000+ is Windows 11
    if platform.system() == "Windows":
        build = int(platform.version().split(".")[-1])
        return f"Windows {11 if build >= 22000 else platform.release()} (build {build})"
    return f"{platform.system()} {platform.release()}"


def display_name(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name


def ms(seconds):
    return f"{seconds * 1000:,.1f} ms"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", default="optimised",
                    help="name in astar/ or a .py path (default: optimised)")
    ap.add_argument("--routes", type=int, default=120)
    ap.add_argument("--runs", type=int, default=5, help="timed runs per route")
    ap.add_argument("--checks-only", action="store_true",
                    help="no timing, don't write results.md")
    ap.add_argument("--label", help="add/replace this row in the step table")
    ap.add_argument("--baseline", default="original",
                    help="what to compare against (default: original). Anything "
                         "else prints results only and leaves results.md alone")
    args = ap.parse_args()

    original, base_path = load(args.baseline)
    candidate, cand_path = load(args.candidate)
    base_name, cand_name = display_name(base_path), display_name(cand_path)
    write = base_name == "astar/original.py" and not args.checks_only
    if args.label and not write:
        ap.error("--label needs a timed run against the original")

    t_start = time.perf_counter()
    grid = build_grid()
    check_grid(grid)
    routes, redrawn = make_routes(grid, args.routes, random.Random(SEED))
    mix = {b: sum(1 for *_, n in routes if band(n) == b) for b in ("short", "medium", "long")}

    print(f"Grid {WIDTH} x {HEIGHT}, {len(routes)} routes (seed {SEED}, "
          f"{redrawn} unreachable redrawn): {mix['short']} short, "
          f"{mix['medium']} medium, {mix['long']} long")
    print(f"{base_name} vs {cand_name}" + ("  [checks only]" if args.checks_only else
                                        f"  [1 warm-up + median of {args.runs}]"))

    identical = shortest = valid = 0
    failures = []
    t_orig, t_cand, bands = [], [], []
    for i, (s, g, length) in enumerate(routes, 1):
        start, goal = Point(*s), Point(*g)
        want = original(start, goal, grid)
        got = candidate(start, goal, grid)

        ok_same = got == want
        ok_short = got is not None and len(got) == length
        ok_valid = got is not None and valid_steps(grid, s, g, got)
        identical += ok_same
        shortest += ok_short
        valid += ok_valid
        if not (ok_same and ok_short and ok_valid):
            failures.append(f"route {i} {s}->{g}: identical={ok_same} "
                            f"shortest={ok_short} (bfs {length}, got "
                            f"{None if got is None else len(got)}) valid={ok_valid}")

        if not args.checks_only:
            # the calls above were the warm-up; alternate so drift hits both
            o_runs, c_runs = [], []
            for _ in range(args.runs):
                o_runs.append(timed(original, start, goal, grid)[0])
                c_runs.append(timed(candidate, start, goal, grid)[0])
            t_orig.append(statistics.median(o_runs))
            t_cand.append(statistics.median(c_runs))
            bands.append(band(length))

        if i % 10 == 0 or i == len(routes):
            print(f"  {i}/{len(routes)} routes", file=sys.stderr, flush=True)

    n = len(routes)
    checks = (f"{identical}/{n} identical, {shortest}/{n} shortest, "
              f"{valid}/{n} valid steps")
    print(checks)
    for f in failures[:10]:
        print("  FAIL", f)
    if len(failures) > 10:
        print(f"  ... and {len(failures) - 10} more")

    if not args.checks_only:
        args.base_name = base_name
        report = build_report(args, cand_name, routes, redrawn, mix, t_orig,
                              t_cand, bands, checks, failures,
                              time.perf_counter() - t_start)
        print(report["console"])
        if write:
            write_results(report, args.label)
            print(f"wrote {RESULTS.relative_to(ROOT).as_posix()}")
        else:
            print(report["table"])
            print("(baseline is not the original: results.md not written)")

    if failures:
        print(f"FAILED: {len(failures)} of {n} routes")
        return 1
    print("PASSED")
    return 0


def build_report(args, cand_name, routes, redrawn, mix, t_orig, t_cand, bands,
                 checks, failures, elapsed):
    med_o, med_c = statistics.median(t_orig), statistics.median(t_cand)
    speedup = med_o / med_c
    rows = [("All routes", len(routes), t_orig, t_cand)]
    for b in ("short", "medium", "long"):
        idx = [i for i, x in enumerate(bands) if x == b]
        if idx:
            rows.append((b.capitalize(), len(idx), [t_orig[i] for i in idx],
                         [t_cand[i] for i in idx]))

    table = ["| Routes | n | Baseline median | Candidate median | Baseline p95 "
             "| Candidate p95 | Speed-up (median) |",
             "|---|---|---|---|---|---|---|"]
    for name, count, o, c in rows:
        table.append(f"| {name} | {count} | {ms(statistics.median(o))} | "
                     f"{ms(statistics.median(c))} | {ms(p95(o))} | {ms(p95(c))} | "
                     f"{statistics.median(o) / statistics.median(c):.2f}x |")

    verdict = "PASSED" if not failures else f"FAILED ({len(failures)} routes)"
    latest = "\n".join([
        f"Candidate: `{cand_name}` against `{args.base_name}` (baseline)  ",
        f"Date: {time.strftime('%Y-%m-%d')}  ",
        f"Machine: {os_name()}, "
        f"{platform.processor() or platform.machine()}  ",
        f"Python: {platform.python_version()}  ",
        f"Grid: {WIDTH} x {HEIGHT} ({WIDTH * HEIGHT:,} cells)  ",
        f"Routes: {len(routes)}, seed {SEED}, {redrawn} unreachable pairs redrawn; "
        f"{mix['short']} short (<= {SHORT_MAX} steps), {mix['medium']} medium "
        f"(<= {MEDIUM_MAX}), {mix['long']} long  ",
        f"Timing: `time.perf_counter()`, 1 warm-up call, median of {args.runs} "
        f"runs per route, baseline and candidate alternated  ",
        f"Checks: {checks}, **{verdict}**  ",
        f"Run time: {elapsed / 60:.1f} min",
        "",
        *table,
    ])
    step_row = (f"| {args.label} | `{cand_name}` | {ms(med_o)} | {ms(med_c)} | "
                f"{ms(p95(t_orig))} | {ms(p95(t_cand))} | {speedup:.2f}x | "
                f"{checks} |") if args.label else None
    console = (f"median {ms(med_o)} -> {ms(med_c)} ({speedup:.2f}x), "
               f"p95 {ms(p95(t_orig))} -> {ms(p95(t_cand))}")
    return {"latest": latest, "step_row": step_row, "console": console,
            "table": "\n".join(table)}


LATEST = ("<!-- latest:start -->", "<!-- latest:end -->")
STEPS = ("<!-- steps:start -->", "<!-- steps:end -->")
STEP_HEADER = ("| Step | Candidate | Original median | Candidate median | "
               "Original p95 | Candidate p95 | Speed-up (median) | Checks |\n"
               "|---|---|---|---|---|---|---|---|")
SKELETON = f"""# Benchmark results

Generated by `python bench/benchmark.py`; don't edit between the markers by
hand. Every number here comes from a run of that script.

## Latest run

{LATEST[0]}
{LATEST[1]}

## Step by step

Each row is a full run recorded with `--label`, one per optimisation commit.

{STEPS[0]}
{STEP_HEADER}
{STEPS[1]}
"""


def replace_between(text, markers, body):
    head, rest = text.split(markers[0], 1)
    _, tail = rest.split(markers[1], 1)
    return f"{head}{markers[0]}\n{body}\n{markers[1]}{tail}"


def write_results(report, label):
    text = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else SKELETON
    text = replace_between(text, LATEST, report["latest"])
    if report["step_row"]:
        body = text.split(STEPS[0], 1)[1].split(STEPS[1], 1)[0].strip().splitlines()
        rows = [r for r in body[2:] if not r.startswith(f"| {label} |")]
        text = replace_between(text, STEPS,
                               "\n".join([STEP_HEADER, *rows, report["step_row"]]))
    RESULTS.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
