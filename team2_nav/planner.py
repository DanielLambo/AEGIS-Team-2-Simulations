"""Route planner (software part 3, function F3).

One best-first search covers the three candidates compared in the Sprint 3
trade study: A* (cost so far + estimate), Dijkstra (cost so far only) and
greedy (estimate only). A* is the selected planner.
"""
import heapq
import math
import time
from dataclasses import dataclass

from .config import PLAN_LIMIT_S, PLANNER
from .trace import block, emit

SQRT2 = math.sqrt(2.0)
MOVES = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
         (1, 1, SQRT2), (1, -1, SQRT2), (-1, 1, SQRT2), (-1, -1, SQRT2)]
WEIGHTS = {"astar": (1.0, 1.0), "dijkstra": (1.0, 0.0), "greedy": (0.0, 1.0)}
NAMES = {"astar": "A*", "dijkstra": "Dijkstra", "greedy": "Greedy best-first"}


@dataclass
class Route:
    waypoints: list          # [(x, y), ...] metres, start first, goal last
    length_m: float
    algorithm: str
    expanded: int            # grid cells the search opened
    plan_ms: float
    opened: list             # the opened cells in order, for display


def octile(a, b):
    """Shortest possible 8-way distance between two cells; never overestimates."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return (dx + dy) + (SQRT2 - 2.0) * min(dx, dy)


@block("F3", reqs="NAV-006 NAV-007 NAV-009", part="Route planner", added=4,
       improved={3: "A* selected over Dijkstra and greedy by the trade study"})
def search(grid, start, goal, algorithm=PLANNER):
    """Best-first search over free cells. Returns (cells or None, opened cells)."""
    w_cost, w_estimate = WEIGHTS[algorithm]
    cost = {start: 0.0}
    parent = {}
    closed = set()
    opened = []
    frontier = [(0.0, 0, start)]
    pushes = 0
    while frontier:
        _, _, here = heapq.heappop(frontier)
        if here in closed:
            continue
        closed.add(here)
        opened.append(here)
        if here == goal:
            cells = [here]
            while cells[-1] != start:
                cells.append(parent[cells[-1]])
            return cells[::-1], opened
        for dx, dy, step in MOVES:
            nxt = (here[0] + dx, here[1] + dy)
            if nxt in closed or not grid.is_free(nxt):
                continue          # obstacle, clearance band, or outside the area
            if dx and dy and not (grid.is_free((here[0] + dx, here[1]))
                                  and grid.is_free((here[0], here[1] + dy))):
                continue          # never cut a blocked corner
            new_cost = cost[here] + step
            if new_cost < cost.get(nxt, math.inf):
                cost[nxt] = new_cost
                parent[nxt] = here
                pushes += 1
                priority = w_cost * new_cost + w_estimate * octile(nxt, goal)
                heapq.heappush(frontier, (priority, pushes, nxt))
    return None, opened


def pull_tight(grid, points):
    """Walk the path, each time jumping to the farthest point still in clear line of sight."""
    kept, i = [points[0]], 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not grid.line_free(points[i], points[j]):
            j -= 1
        kept.append(points[j])
        i = j
    return kept


def length_of(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


@block("F3", reqs="NAV-012", part="Route planner", added=4,
       improved={5: "pulls the path tight from both ends and keeps the shorter result"})
def smooth(grid, points):
    """Reduce the cell-by-cell path to the few corners the vehicle actually needs."""
    forward = pull_tight(grid, points)
    backward = pull_tight(grid, points[::-1])[::-1]
    return min(forward, backward, key=length_of)


@block("F3", reqs="NAV-006 NAV-007 NAV-008 NAV-009 NAV-011", part="Route planner",
       added=4, improved={5: "starts from the nearest free cell so a vehicle stopped "
                             "beside a new obstacle can still plan"})
def plan_route(grid, start_xy, goal_xy, algorithm=PLANNER):
    """Plan a permitted route, or return None when no valid route exists."""
    began = time.perf_counter()
    start = grid.nearest_free(grid.cell(*start_xy))
    goal = grid.cell(*goal_xy)
    cells, opened = (None, [])
    if start is not None and grid.is_free(goal):
        cells, opened = search(grid, start, goal, algorithm)
    plan_ms = (time.perf_counter() - began) * 1000.0
    if cells is None:
        emit("NO_ROUTE", f"No permitted route to the destination "
                         f"({len(opened)} cells searched).", expanded=len(opened))
        return None
    points = [start_xy] + [grid.centre(c) for c in cells[1:-1]] + [goal_xy]
    waypoints = smooth(grid, points)
    length = length_of(waypoints)
    route = Route(waypoints, length, algorithm, len(opened), plan_ms, opened)
    emit("ROUTE_PLANNED",
         f"{NAMES[algorithm]} route: {length:.0f} m, {len(waypoints)} waypoints, "
         f"{len(opened)} cells searched in {plan_ms:.0f} ms "
         f"(limit {PLAN_LIMIT_S:.0f} s).", route=route)
    return route
