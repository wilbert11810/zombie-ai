"""Does A* ever expand the same tile twice on this grid?

A closed set only saves time if a tile can come out of the queue a second
time (a "stale pop") after it has already been expanded. This counts stale
pops on the same 120 seeded routes the benchmark uses. If the total is 0,
a closed set cannot help here.

Usage: python bench/count_stale_pops.py
"""
import heapq

from benchmark import SEED, make_routes
from grid import build_grid, check_grid
import random


def heuristic(node, goal):
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


def neighbours(node, grid):
    x, y = node
    for move in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
        if move in grid and grid[move]["walkable"]:
            yield move


def count_pops(start, goal, grid):
    """Run A* exactly like astar/original.py, but instead of returning a
    path, return (pops, stale_pops):
      pops       - how many times a tile came out of the queue
      stale_pops - how many of those were a tile already expanded before
    """
    open_set = [(0, start)]
    g_score = {start: 0}
    expanded = set()          # tiles already expanded once
    pops = stale_pops = 0

    while open_set:
        _, current = heapq.heappop(open_set)

        pops += 1                     # every tile that comes out
        if current in expanded:
            stale_pops += 1           # it came out before: stale duplicate
        expanded.add(current)         # note: no 'continue', we still expand it

        if current == goal:
            return pops, stale_pops

        for neighbor in neighbours(current, grid):
            tentative_g = g_score[current] + 1
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                heapq.heappush(open_set, (tentative_g + heuristic(neighbor, goal), neighbor))

    return pops, stale_pops


def main():
    grid = build_grid()
    check_grid(grid)
    routes, _ = make_routes(grid, 120, random.Random(SEED))

    total_pops = total_stale = routes_with_stale = 0
    for i, (start, goal, _length) in enumerate(routes, 1):
        pops, stale = count_pops(start, goal, grid)
        total_pops += pops
        total_stale += stale
        routes_with_stale += stale > 0
        if i % 20 == 0:
            print(f"  {i}/{len(routes)} routes")

    print(f"{len(routes)} routes, seed {SEED}")
    print(f"tiles popped from the queue: {total_pops:,}")
    print(f"stale pops (already expanded): {total_stale:,} "
          f"in {routes_with_stale} of {len(routes)} routes")


if __name__ == "__main__":
    main()
