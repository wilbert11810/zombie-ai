import heapq


def a_star(start, goal, grid):
    open_set = []
    start_tuple = (int(start.x), int(start.y))
    goal_tuple = (int(goal.x), int(goal.y))
    heapq.heappush(open_set, (0, start_tuple))
    came_from = {}
    g_score = {start_tuple: 0}

    while open_set:
        _, current = heapq.heappop(open_set)

        if current == goal_tuple:
            return reconstruct_path(came_from, current)

        for neighbor in get_neighbors(current, grid):
            tentative_g = g_score[current] + 1
            if tentative_g < g_score.get(neighbor, float('inf')):
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                heapq.heappush(open_set, (tentative_g + heuristic(neighbor, goal_tuple), neighbor))

    return None



def heuristic(node, goal):
    return abs(node[0] - goal[0]) + abs(node[1] - goal[1])


def reconstruct_path(came_from, current):
    path = []
    while current in came_from:
        path.append(current)
        current = came_from[current]
    path.reverse()
    return path


def get_neighbors(node, world):
    neighbors = []
    x, y = node
    possible_moves = [(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)]

    for move in possible_moves:
        if move in world and world[move]["walkable"]:
            neighbors.append(move)

    return neighbors