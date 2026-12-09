"""Draw one benchmark route on the real game grid and save docs/route.png.

Run:  python demo.py
"""
import random
import sys
from collections import namedtuple
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "bench"))  # so the bench imports below work

from astar import optimised  # noqa: E402
from benchmark import SEED, make_routes  # noqa: E402
from grid import HEIGHT, WIDTH, build_grid  # noqa: E402

Point = namedtuple("Point", "x y")  # a_star reads .x and .y, like the game's Vector2D

ROUTE = 16  # index into the benchmark's routes: a short hop blocked by a barricade


def main():
    grid = build_grid()
    routes, _ = make_routes(grid, 20, random.Random(SEED))
    start, goal, length = routes[ROUTE]
    path = optimised.a_star(Point(*start), Point(*goal), grid)
    assert len(path) == length, "A* path is not the BFS shortest length"

    straight = abs(goal[0] - start[0]) + abs(goal[1] - start[1])
    print(f"route {ROUTE}: {start} -> {goal}, {straight} steps straight, "
          f"{len(path)} round the barricade")

    # 650 rows (y) of 900 values (x): 1 = barricade, 0 = open ground
    image = [[int(not grid[(x, y)]["walkable"]) for x in range(WIDTH)]
             for y in range(HEIGHT)]

    fig, ax = plt.subplots(figsize=(9, 6.5))
    ax.imshow(image, cmap="Greys", vmin=0, vmax=1.6, origin="lower")  # y up, like pyglet

    xs, ys = zip(*([start] + path))  # path leaves out the start tile, so add it
    ax.plot(xs, ys, color="tab:red", linewidth=2, label="A* path")
    ax.plot(*start, "o", color="tab:blue", markersize=9, label="Start")
    ax.plot(*goal, "s", color="tab:green", markersize=9, label="Goal")

    ax.set_title(f"{straight} steps as the crow flies, {len(path):,} round the barricade "
                 f"(benchmark route {ROUTE}, seed {SEED})")
    ax.set_xlabel("x (px)")
    ax.set_ylabel("y (px)")
    ax.legend(loc="upper right")

    out = ROOT / "docs" / "route.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    print(f"wrote {out.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
