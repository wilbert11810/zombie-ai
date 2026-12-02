"""The Zombie Smart Survival game grid, rebuilt without pyglet.

The game builds one node per pixel of its 900 x 650 window and marks a node
unwalkable if it falls inside any of five barricade sprites. Each sprite is
scaled to 0.05, which pyglet reports as 204 x 204 px; a point is inside when
pos - size/2 <= point <= pos + size/2 on both axes (edges included).

Values were measured from the running game, which reported:
    GRID 900 650 585000
    OBSTACLE <x> <y> 204 204   (x5)
    UNWALKABLE 181281
"""

WIDTH = 900
HEIGHT = 650

OBSTACLE_SIZE = 204  # sprite width and height at scale 0.05, measured in-game
OBSTACLES = [(200, 200), (400, 400), (600, 130), (20, 550), (350, 600)]

EXPECTED_CELLS = 585_000
EXPECTED_UNWALKABLE = 181_281


def is_obstacle(px, py):
    half = OBSTACLE_SIZE / 2
    for ox, oy in OBSTACLES:
        if ox - half <= px <= ox + half and oy - half <= py <= oy + half:
            return True
    return False


def build_grid():
    """Return {(x, y): {"walkable": bool}}, the shape astar.a_star expects."""
    return {
        (x, y): {"walkable": not is_obstacle(x, y)}
        for x in range(WIDTH)
        for y in range(HEIGHT)
    }


def check_grid(grid):
    unwalkable = sum(1 for node in grid.values() if not node["walkable"])
    assert len(grid) == EXPECTED_CELLS, len(grid)
    assert unwalkable == EXPECTED_UNWALKABLE, unwalkable
    return unwalkable


if __name__ == "__main__":
    g = build_grid()
    print(f"{WIDTH} x {HEIGHT} = {len(g):,} cells, "
          f"{check_grid(g):,} unwalkable (matches the game)")
