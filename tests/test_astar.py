import random
from collections import namedtuple

import pytest

from astar import optimised, original
from benchmark import make_routes
from bfs import bfs_length
from grid import build_grid

Point = namedtuple("Point", "x y")  # a_star reads .x and .y, like the game's Vector2D

VERSIONS = [original.a_star, optimised.a_star]
IDS = ["original", "optimised"]


def make_grid(width, height, walls=()):
    """Small grid in the game's format; walls is a set of (x, y) cells."""
    return {(x, y): {"walkable": (x, y) not in walls}
            for x in range(width) for y in range(height)}


@pytest.mark.parametrize("a_star", VERSIONS, ids=IDS)
def test_straight_line(a_star):
    grid = make_grid(10, 10)
    path = a_star(Point(0, 0), Point(5, 0), grid)
    assert path == [(1, 0), (2, 0), (3, 0), (4, 0), (5, 0)]


@pytest.mark.parametrize("a_star", VERSIONS, ids=IDS)
def test_route_round_wall(a_star):
    walls = {(5, y) for y in range(8)}  # gap at y = 8 and 9
    grid = make_grid(10, 10, walls)
    start, goal = (2, 2), (8, 2)

    path = a_star(Point(*start), Point(*goal), grid)

    assert path[-1] == goal                              # ends at the goal
    assert len(path) == bfs_length(grid, start, goal)    # shortest
    assert all(grid[cell]["walkable"] for cell in path)  # never on a wall
    assert len(path) > 6                                 # really detoured


@pytest.mark.parametrize("a_star", VERSIONS, ids=IDS)
def test_unreachable_goal_returns_none(a_star):
    walls = {(5, y) for y in range(10)}  # no gap: the grid is cut in two
    grid = make_grid(10, 10, walls)
    start, goal = (2, 2), (8, 8)

    path = a_star(Point(*start), Point(*goal), grid)

    assert bfs_length(grid, start, goal) is None  # the setup really is unreachable
    assert path is None


@pytest.mark.parametrize("a_star", VERSIONS, ids=IDS)
def test_start_equals_goal(a_star):
    grid = make_grid(10, 10)
    start = goal = (3, 3)

    path = a_star(Point(*start), Point(*goal), grid)

    assert path == []  # already there: zero steps, not None


@pytest.fixture(scope="module")
def game_grid():
    return build_grid()


def test_optimised_matches_original(game_grid):
    routes, _ = make_routes(game_grid, 20, random.Random(2026))
    for start, goal, length in routes:
        want = original.a_star(Point(*start), Point(*goal), game_grid)
        got = optimised.a_star(Point(*start), Point(*goal), game_grid)
        assert got == want, f"route {start} -> {goal}: differs from original"
        assert len(got) == length, (f"route {start} -> {goal}: {len(got)} steps, "
                                    f"BFS shortest is {length}")
