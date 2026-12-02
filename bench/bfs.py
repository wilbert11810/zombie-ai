"""Breadth-first search: the ground truth for shortest path length.

Same moves as the game's A* (4 directions, cost 1), so the BFS distance is
the true shortest number of steps. It gives the length only, not a path:
there are usually many different shortest paths, so it can't say which one
A* should return.
"""
from collections import deque


def bfs_length(grid, start, goal):
    """Steps on a shortest path from start to goal ((x, y) tuples), or None."""
    if start == goal:
        return 0
    seen = {start}
    queue = deque([(start, 0)])
    while queue:
        (x, y), dist = queue.popleft()
        for nxt in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if nxt in seen:
                continue
            node = grid.get(nxt)
            if node is None or not node["walkable"]:
                continue
            if nxt == goal:
                return dist + 1
            seen.add(nxt)
            queue.append((nxt, dist + 1))
    return None
