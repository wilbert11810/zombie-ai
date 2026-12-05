# Profiling notes (Phase 1, before any optimisation)

Measured in December 2026 on the original June 2025 code. The game itself is
private (it uses the COS30002 starter framework), so the in-game numbers below
come from a local copy and can't be rerun from this repo. The single-call
numbers can: they use `bench/grid.py` and `astar/original.py` only.

Machine: Windows 11, Intel 12th-gen laptop CPU (Family 6 Model 154),
Python 3.11.1, pyglet 2.1.19.

## 1. The grid

The game makes one node per pixel of its 900 x 650 window: **585,000 nodes**.
Five barricade sprites at scale 0.05 are each **204 x 204 px**, measured from
the running game. A node is unwalkable if it lies inside one (edges included):
**181,281 unwalkable, 403,719 walkable**.

`bench/grid.py` rebuilds this without pyglet. Checked against the running game
two ways: the unwalkable count matches, and a SHA-256 of the sorted list of
unwalkable cells is identical (`7ec92fd3...cfffc7f`), so the two grids agree
cell for cell, not just in total.

## 2. One A* call on the rebuilt grid

`time.perf_counter()`, median of 5 runs, no profiler attached.

| Route | Path length | Median |
|---|---|---|
| Building the two score tables alone | - | 218 ms |
| Short: (50,50) to (55,55) | 10 | 219 ms |
| Medium: (50,50) to (250,450) | 600 | 473 ms |
| Long: (0,0) to (899,649) | 1,548 | 2,079 ms |
| Goal inside a barricade: (50,50) to (400,400) | None | 2,212 ms |

What cProfile shows inside those calls:

- **Score tables (review finding 1): confirmed, and the biggest fixed cost.**
  `g_score` and `f_score` each get 585,000 entries on every call, about 120 ms
  each. For the short route that is essentially the whole 219 ms.
- **`PriorityQueue` (finding 4): confirmed.** On the long route, `put` and `get`
  account for about half the profiled search time, most of it lock
  acquire/release and `notify`, not the heap itself (`heappop` is ~0.25 s of
  ~1.5 s inside `get`).
- **Closed set (finding 3): first guess was wrong.** On the two long routes
  profiled here, every node was popped exactly once, and I concluded stale
  entries barely occur. Counting on all 120 benchmark routes
  (`python bench/count_stale_pops.py`) says otherwise: **1,047,850 of
  8,439,192 pops (12%) are stale**, all in 24 routes, and **all 24 detour
  round a barricade**. Inside those routes 20% of pops are stale, up to 49%
  on the worst one. They are also the big searches (median ~254,000 pops vs
  ~4,500 for the rest).

  Why: a consistent heuristic guarantees a tile's score is best when it is
  first *popped*, not when it is first *pushed*. Round an obstacle A* reaches
  a tile from one side with a worse score, then from the other side with a
  better one, and pushes it twice. The old entry pops later and the tile is
  expanded again for nothing. On open ground this doesn't happen, which is
  why the two routes profiled first showed none. Lesson: two routes were not
  enough to generalise from.
- **No path = search everything.** A goal inside a barricade can't be reached,
  so A* expands all 403,719 walkable cells before returning `None`.
- **Why long routes explore so much.** The corner-to-corner route expands
  396,369 of 403,719 walkable cells. With a Manhattan heuristic on an open
  grid, almost every cell in the bounding box has the same f, and ties are
  broken by smallest `(x, y)`, so A* explores nearly all of them. Changing the
  tie-break would be much faster but returns *different* shortest paths, which
  breaks the "identical to the original" rule. Out of scope for Phase 3;
  possible separate experiment, checked against BFS only.

## 3. The game, profiled

`python -m cProfile` via a wrapper that ends the pyglet loop after 60 s so the
profile saves cleanly. Timings in this section include cProfile overhead.

### Run 1: default game (5 zombies), unseeded

No zombie spotted the soldier.

- `a_star` ran **2 times**, both from the soldier planning its own route
  (`agent.py` `update_goal`), **4.04 s** total: about 2 s each, i.e. two
  visible ~2-second freezes.
- Building the grid at startup (`World.create_grid`): **8.7 s** before the
  window appears.

### Run 2: 15 extra zombies (same as pressing A 15 times), `random.seed(2026)`

- `a_star` ran **27 times, 10.6 s in total**:
  - 25 from zombies spotting the soldier (`handle_state_transitions`),
    6.5 s, about **260 ms per call**, one game hitch each;
  - 2 from the soldier's own route planning, 4.1 s.
- Game logic (`Game.update`) took 18.5 s over 2,955 frames; **A* was 57% of
  it**. The rest of the 60 s is mostly pyglet waiting for the next frame and
  drawing.
- Grid build at startup: 8.5 s.

### Call frequency (review finding 7): not the problem

The code reads as if chasing zombies might re-plan every frame. They don't:
25 spotting calls in 2,955 frames. A zombie that spots the soldier plans once,
sets every zombie to `chase`, and on the next frame the `else` branch of
`handle_state_transitions` puts it back to `patrol` unless it is already in
attack range (`handle_chase_behavior` ran only 25 times). So the cost is
**per call, not call count**: each spot costs ~260 ms because of the score
tables, and each soldier re-route ~2 s because of search plus queue overhead.
The optional "re-plan only when the target moves cell" change from the plan is
not needed. (The chase lasting one frame looks like a gameplay bug of its own;
noted, not in scope.)

## 4. Changes made to the private game copy for profiling

Neither is published; both stay in `game/` (gitignored).

1. `graphics.py` line 6: `from zombie_ai.sample.vector2d import Vector2D` ->
   `from vector2d import Vector2D`, so it runs from its own folder.
2. `agent.py` line 327, `avoid_obstacle`: added the same `in self.world.grid`
   guard that line 316 already has. Without it, a zombie turning away from a
   barricade near the right or top edge looks up an off-map cell
   (e.g. `(907, 513)`) and the game crashes with `KeyError`. Rare with 5
   zombies; with 20 it crashed on the second frame. No pathfinding change.

## 5. What this means for Phase 3

Order of expected impact, to be confirmed by the benchmark:

1. Lazy `g_score`, drop `f_score`: removes ~220 ms from every call. Largest
   win for short routes, which is what zombies ask for.
2. `heapq` instead of `PriorityQueue`: roughly halves search overhead on long
   routes.
3. Closed set: skips the 12% of pops that are stale, all on routes that
   detour round barricades, so it should help long routes and p95 more than
   the median. (Originally listed as "likely near zero"; corrected after
   counting, see section 2.)
4. Single walkability check, append + reverse in path rebuild: small.

## 6. Phase 3: the closed set, measured and not kept

The step table in `results.md` compares each step with the original, and the
machine's speed varied between runs (the original's median was 465 ms in the
step 1 run and 310 ms in the step 2 run). So the closed set's own effect was
measured head-to-head, step 1 code against step 2 code, alternated on the same
120 routes in one run:

```
git show 180227f:astar/optimised.py > step1.py
python bench/benchmark.py --baseline step1.py --candidate optimised
```

| Routes | Step 1 (no closed set) | Step 2 (closed set) | Change |
|---|---|---|---|
| Short | 1.8 ms | 1.9 ms | 0.96x |
| Medium | 8.1 ms | 7.9 ms | 1.03x |
| Long | 994.6 ms | 1,049.7 ms | 0.95x |
| All | 127.8 ms | 133.2 ms | 0.96x |

120/120 identical, shortest and valid. The machine was slow during this run
too, so read it as **no gain, possibly slightly slower**. Not kept.

Why, despite 12% of pops being stale: the closed set only skips the cheap part
of a stale pop, the neighbour loop where every comparison fails and nothing
is pushed. The expensive part, `PriorityQueue.get()` with its locks, still
happens, because a tile has to leave the queue before we know it's stale. And
the closed set adds a set lookup and insert to every one of ~8.4 million pops,
not just the ~1 million stale ones. Counting wasted work showed it existed;
only timing showed that removing it costs about as much as it saves.

To revisit after the `heapq` step: once pops are cheap, the neighbour loop is
a larger share of a stale pop, so the trade may change.

**Revisited after `heapq` (step 3).** Same head-to-head, step 3 code against
step 3 plus the closed set (`continue` on a tile already expanded):

| Routes | Step 3 | Step 3 + closed set | Change |
|---|---|---|---|
| Short | 1.3 ms | 1.2 ms | 1.05x |
| Medium | 3.4 ms | 3.5 ms | 0.98x |
| Long | 586.2 ms | 574.2 ms | 1.02x |
| Long p95 | 2,447.7 ms | 2,337.4 ms | 1.05x |
| All | 90.1 ms | 96.8 ms | 0.93x |

120/120 identical, shortest and valid. With cheap pops the trade moved from
slightly negative to roughly neutral (long routes +2%, slowest routes +5%,
both at or near noise). Still not worth keeping.

## 7. What `heapq` gained on its own

Step 1 code against step 3 code, alternated in one run:

```
git show 180227f:astar/optimised.py > step1.py
python bench/benchmark.py --baseline step1.py --candidate optimised
```

| Routes | Step 1 (PriorityQueue) | Step 3 (heapq) | Speed-up |
|---|---|---|---|
| Short | 3.4 ms | 1.6 ms | 2.16x |
| Medium | 11.8 ms | 7.0 ms | 1.69x |
| Long | 1,313.2 ms | 768.8 ms | 1.71x |
| All | 188.9 ms | 110.8 ms | 1.70x |

120/120 identical, shortest and valid. The machine was slow during this run
(step 1 long routes ~540-600 ms in other runs), so the milliseconds are
inflated; the ratio is fair because both versions alternated.

About 1.7x at every route length, as expected from overhead paid per queue
operation: unlike step 1, which removed a fixed cost per call and so helped
short routes most, this one scales with the amount of search.

## 8. What the step 4 clean-ups gained on their own

Step 3 code against step 4 code, alternated in one run:

```
git show 8b01fb6:astar/optimised.py > step3.py
git show e037262:astar/optimised.py > step4.py
python bench/benchmark.py --baseline step3.py --candidate step4.py
```

| Routes | Step 3 | Step 4 | Speed-up |
|---|---|---|---|
| Short | 1.0 ms | 0.8 ms | 1.29x |
| Medium | 4.3 ms | 3.9 ms | 1.10x |
| Long | 414.0 ms | 388.4 ms | 1.07x |
| Long p95 | 2,274.7 ms | 2,110.4 ms | 1.08x |
| All | 74.1 ms | 66.9 ms | 1.11x |

120/120 identical, shortest and valid. About 10% overall, almost all of it
from dropping the second walkability check, which looked up
`grid[neighbor]["walkable"]` for every neighbour of every popped tile even
though `get_neighbors` had already filtered them. The path rebuild change
(`append` + one `reverse` instead of `insert(0)`) is too small to see: the
rebuild runs once per call and is a fast memory move, next to hundreds of
milliseconds of search. The short-route figure rests on 13 routes and a
0.2 ms difference, so read it loosely.

This also corrects the step table in `results.md`: step 4's row (6.89x) is
well above step 3's (5.83x), but only about 11% of that is step 4. The rest
is the machine running faster during that run (the original's median was
309 ms there, 481 ms in the step 3 run).
