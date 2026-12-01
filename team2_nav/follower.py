"""Route follower (software part 4): F4 guide movement, F5 monitor progress, F6 arrival."""
import math
from dataclasses import dataclass

from .config import (APPROACH_DECEL, ARRIVAL_TOL_M, BOUNDARY_MARGIN_M, CRUISE_MPS,
                     LOOKAHEAD_M, OFF_ROUTE_M, STEER_GAIN, TEAM4_MAX_TURN_RPS)
from .interfaces import MoveCommand
from .trace import block, emit


@dataclass
class Progress:
    done_m: float
    remaining_m: float
    cross_track_m: float
    boundary_m: float
    blocked: bool = False
    off_route: bool = False
    boundary_warning: bool = False


class RouteFollower:
    def __init__(self):
        self.route = None
        self.progress = None

    def set_route(self, route):
        self.route = route
        self.marks = [0.0]                      # distance along the route at each waypoint
        for a, b in zip(route.waypoints, route.waypoints[1:]):
            self.marks.append(self.marks[-1] + math.dist(a, b))
        self.along = 0.0                        # how far along the route we are
        self.map_seen = -1
        self.near_boundary = False
        self.progress = None

    @property
    def total_m(self):
        return self.marks[-1]

    def point_at(self, along):
        """The point this many metres along the route."""
        along = max(0.0, min(along, self.total_m))
        pts = self.route.waypoints
        for i in range(1, len(pts)):
            if along <= self.marks[i] or i == len(pts) - 1:
                span = (self.marks[i] - self.marks[i - 1]) or 1.0
                t = (along - self.marks[i - 1]) / span
                return (pts[i - 1][0] + t * (pts[i][0] - pts[i - 1][0]),
                        pts[i - 1][1] + t * (pts[i][1] - pts[i - 1][1]))
        return pts[-1]

    @block("F4", reqs="NAV-012 NAV-013 NAV-015", part="Route follower", iface="IF-T4", added=4,
           improved={5: "slows for turns and for arrival so Team 4 can hold the route",
                     6: "Team 4's drive command: speed plus steering rate in rad/s, "
                        "capped at 2.0 m/s, or 1.0 m/s in Team 4's Mode 3"})
    def guide(self, fix, speed_limit=CRUISE_MPS):
        """Turn the route into the next movement command for Team 4 (pure pursuit)."""
        aim = self.point_at(self.along + LOOKAHEAD_M)
        heading = math.degrees(math.atan2(aim[1] - fix.y, aim[0] - fix.x))
        error = (heading - fix.heading_deg + 180.0) % 360.0 - 180.0   # + is a left turn
        to_goal = math.dist((fix.x, fix.y), self.route.waypoints[-1])
        speed = min(speed_limit, max(0.6, math.sqrt(2.0 * APPROACH_DECEL * to_goal)))
        speed *= max(0.3, math.cos(math.radians(min(abs(error), 90.0))))
        rate = round(STEER_GAIN * math.radians(error), 4)
        rate = max(-TEAM4_MAX_TURN_RPS, min(TEAM4_MAX_TURN_RPS, rate))   # clamp after rounding
        return MoveCommand(round(speed, 2), rate)

    @block("F5", reqs="NAV-009 NAV-014 NAV-016", part="Route follower", added=4,
           improved={5: "obstacle reports update the map and re-check the rest of the route"})
    def monitor(self, fix, grid, detections=()):
        """Compare where we are with the plan, the boundary and new obstacles."""
        for name, shape in detections:
            grid.add_obstacle(name, shape)
            emit("OBSTACLE_SEEN", f"Obstacle source reports: {name}.", name=name)

        best, error = self.along, math.inf       # closest route point just ahead
        probe = self.along
        while probe <= min(self.along + 15.0, self.total_m):
            gap = math.dist((fix.x, fix.y), self.point_at(probe))
            if gap < error:
                best, error = probe, gap
            probe += 0.5
        self.along = best

        edge = grid.boundary_distance(fix.x, fix.y)
        warn = edge < BOUNDARY_MARGIN_M and not self.near_boundary
        if warn:
            emit("BOUNDARY_WARNING", f"Within {edge:.1f} m of the allowed-area boundary "
                                     f"(margin {BOUNDARY_MARGIN_M:.0f} m).", boundary_m=edge)
        self.near_boundary = edge < BOUNDARY_MARGIN_M

        blocked = False
        if grid.version != self.map_seen:        # only re-check when the map changed
            self.map_seen = grid.version
            ahead = [self.point_at(self.along)] + [
                p for p, mark in zip(self.route.waypoints, self.marks) if mark > self.along]
            blocked = not all(grid.line_free(a, b) for a, b in zip(ahead, ahead[1:]))
        self.progress = Progress(self.along, self.total_m - self.along, error, edge,
                                 blocked, error > OFF_ROUTE_M, warn)
        return self.progress

    @block("F6", reqs="NAV-019", part="Route follower", added=4)
    def arrived(self, fix):
        """Arrival means inside the agreed tolerance of the destination, nothing looser."""
        return math.dist((fix.x, fix.y), self.route.waypoints[-1]) <= ARRIVAL_TOL_M
