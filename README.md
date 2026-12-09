# Zombie AI: profiling and fixing the A* in a uni game

![tests](https://github.com/wilbert11810/zombie-ai/actions/workflows/tests.yml/badge.svg)

In 2026 I went back to my 2025 university game project, profiled its
pathfinding, and fixed what I found. This repo holds that pathfinding, the
benchmark that measures it, and the checks that prove the faster version
still finds exactly the same paths.

![Zombie Smart Survival: the soldier at the start, zombies on patrol with their vision cones](docs/gameplay.png)

## The game

**Zombie Smart Survival** is a Python + pyglet game I built for Swinburne's
COS30002 *AI for Games* (custom project, June 2025). A soldier has to reach
the finish line. Zombies patrol, spot the soldier inside a vision cone, chase
him with A* pathfinding and attack when in range; the soldier plans his own
route with the same A*.

**Only the pathfinding is published.** The game is built on the unit's
starter framework, which isn't mine to publish, so the rest of the game stays
private. The A* in [`astar/original.py`](astar/original.py) is my own code and
is byte-for-byte what the game shipped with. It needs nothing from the
framework: just a dict of `(x, y) -> {"walkable": bool}` and a start and goal.

## What was slow

The game makes one grid cell per pixel of its 900 x 650 window, **585,000
cells**. Profiling the original A* ([notes](bench/profile-notes.md)) found:

1. **Every call built two score tables with an entry for all 585,000 cells**,
   about 220 ms, even for a ten-step route. One of the two was never read.
2. **`queue.PriorityQueue` takes a thread lock on every push and pop.** The
   game has a single thread, so that is pure overhead; `heapq` gives the same
   order without it.
3. **Walkability was checked twice per neighbour**, and the path was rebuilt
   with `insert(0, ...)`.

In the game that meant a visible ~260 ms hitch every time a zombie spotted
the soldier, and about 2 s every time the soldier re-planned his route.

## What changed

Each change is its own commit in [`astar/optimised.py`](astar/optimised.py),
and each one's effect was measured on its own, head-to-head against the
version before it:

| Change | Effect on its own |
|---|---|
| Fill scores lazily (`dict.get(node, inf)`), drop the unused table | ~4x; removes a fixed ~220 ms per call |
| `heapq` instead of `PriorityQueue` | 1.70x at every route length |
| Single walkability check, append + reverse | 1.11x |
| Closed set (skip tiles already expanded): **tried, not kept** | 0.96x, then 0.93x after `heapq` |

The closed set is the interesting one: 12% of all pops were stale, so it
looked like a clear win, but skipping them saved about as much as checking
every pop cost. Details in [profile-notes.md](bench/profile-notes.md),
sections 6 to 8.

## Results

120 random routes on the real grid, seed 2026; 1 warm-up and the median of 5
timed runs per route, original and optimised alternated. Laptop plugged in,
Best performance power mode. Full run in [results.md](bench/results.md).

| Routes | n | Original | Optimised | Speed-up |
|---|---|---|---|---|
| **All** | 120 | 327.9 ms | **45.8 ms** | **7.17x** |
| Short (<= 200 steps) | 13 | 207.5 ms | 0.7 ms | 296x |
| Medium (<= 600) | 55 | 222.8 ms | 2.3 ms | 97x |
| Long | 52 | 785.7 ms | 320.0 ms | 2.46x |
| Slowest 5% (p95) | 120 | 1,778.3 ms | 909.5 ms | 1.96x |

Short and medium routes, which is what zombies ask for, went from a visible
hitch to about a millisecond. Long routes gained least: with a Manhattan
heuristic and ties broken by `(x, y)`, A* still explores most of the map on
a long route. A different tie-break would fix that but return different
(equally short) paths, which breaks the rule below.

## How I know it's still right

The optimised A* must return **exactly the same path** as the original, not
just *a* shortest path. On every route the benchmark checks three things:

- **identical**: the same list of tiles as the original;
- **shortest**: the same length as a separate breadth-first search
  ([`bench/bfs.py`](bench/bfs.py)), which catches a bug both versions share;
- **valid**: every step is walkable, moves one cell, and ends at the goal.

All 120 routes pass all three. The rebuilt grid
([`bench/grid.py`](bench/grid.py)) was checked cell for cell against the
running game.

[`tests/test_astar.py`](tests/test_astar.py) adds small hand-made cases (a
straight line, a route round a wall, an unreachable goal, start equal to goal)
for both versions, and the real-grid check on 20 routes. GitHub Actions runs
the tests and the benchmark's checks on every push. It doesn't time anything:
shared CI machines are too noisy for speed numbers.

![Benchmark route 16: 296 steps as the crow flies, 1,282 round the barricade](docs/route.png)

*One of the benchmark routes, drawn by [`demo.py`](demo.py): the goal is 296
steps away in a straight line, but barricades force a 1,282-step path.*

## Run it yourself

Python 3.11.

```
pip install -r requirements.txt

pytest -v                                          # tests, ~16 s
python bench/benchmark.py --routes 20 --checks-only    # quick correctness check
python bench/benchmark.py                          # full benchmark, ~10 min
python demo.py                                     # redraws docs/route.png
```

The full benchmark rewrites the latest run in `bench/results.md`. Timings
depend on the machine, so compare the speed-up rather than the milliseconds.
To measure any single change against the version before it:

```
git show <commit>:astar/optimised.py > before.py
python bench/benchmark.py --baseline before.py --candidate optimised
```

## Layout

```
astar/original.py      the A* as submitted in June 2025, unchanged
astar/optimised.py     the optimised version
bench/grid.py          rebuilds the game's 900 x 650 grid without pyglet
bench/bfs.py           breadth-first shortest length, the ground truth
bench/benchmark.py     checks + timing; writes bench/results.md
bench/count_stale_pops.py   counts the stale pops behind the closed-set test
bench/profile-notes.md      what profiling found, and each head-to-head
tests/test_astar.py    pytest
demo.py                draws docs/route.png
```
