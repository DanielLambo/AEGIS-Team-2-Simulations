"""Stand-ins for the equipment and teams Navigation connects to.

These are Team 2's simulations of other teams' parts, used only to exercise
our interfaces. None of them is another team's real implementation.
"""
import math

from team2_nav.config import LINK_LOSS_S, SENSOR_RANGE_M, TEAM4_MAX_DECEL
from team2_nav.interfaces import (LinkStatus, MoveCommand, PositionFix, StopRequest,
                                  VehicleFeedback)
from team2_nav.world import shape_gap


class Team4Vehicle:
    """IF-T4. Drive and stop equipment with placeholder limits (Team 4 to confirm)."""
    MAX_ACCEL = 1.2        # m/s2
    MAX_DECEL = TEAM4_MAX_DECEL
    MAX_TURN_DPS = 45.0

    def __init__(self, x, y, heading_deg):
        self.x, self.y, self.heading, self.speed = x, y, heading_deg, 0.0
        self.ignores_stop = False       # set by a test to model a failed stop path

    def apply(self, command, dt):
        target_speed, target_heading = 0.0, self.heading
        if isinstance(command, MoveCommand):
            target_speed, target_heading = command.speed_mps, command.heading_deg
        elif isinstance(command, StopRequest) and self.ignores_stop:
            target_speed = self.speed
        error = (target_heading - self.heading + 180.0) % 360.0 - 180.0
        self.heading += max(-self.MAX_TURN_DPS * dt, min(self.MAX_TURN_DPS * dt, error))
        if target_speed > self.speed:
            self.speed = min(target_speed, self.speed + self.MAX_ACCEL * dt)
        else:
            self.speed = max(target_speed, self.speed - self.MAX_DECEL * dt)
        self.x += math.cos(math.radians(self.heading)) * self.speed * dt
        self.y += math.sin(math.radians(self.heading)) * self.speed * dt

    def feedback(self):
        return VehicleFeedback(round(self.speed, 2), self.speed < 0.01)


class PositionSource:
    """Team 2 equipment (type TBD). Reports a position and how much to trust it."""

    def __init__(self):
        self.sigma, self.target = 0.6, 0.6

    def fix(self, vehicle, dt):
        step = 1.5 * dt
        self.sigma += max(-step, min(step, self.target - self.sigma))
        return PositionFix(vehicle.x, vehicle.y, vehicle.heading, round(self.sigma, 2))


class ObstacleSensor:
    """Team 2 equipment (type TBD). Reports obstacles once they are within range."""

    def __init__(self):
        self.unseen = []                # (name, shape) present in the world, not yet seen

    def scan(self, x, y):
        seen = [o for o in self.unseen if shape_gap(o[1], x, y) <= SENSOR_RANGE_M]
        self.unseen = [o for o in self.unseen if o not in seen]
        return seen


class Team3Link:
    """IF-T3. Carries frames and reports how long the link has been silent.

    Agreed with Team 3 on 29 Nov: 3 s with no connection is a lost link.
    """

    def __init__(self):
        self.physical = "GOOD"          # GOOD, DEGRADED (dropouts) or DOWN
        self.silent_s = 0.0
        self.contact = True             # can a frame cross on this tick?

    def tick(self, dt):
        if self.physical == "GOOD":
            self.silent_s, self.contact = 0.0, True
        elif self.physical == "DEGRADED":
            self.silent_s += dt
            self.contact = self.silent_s >= 1.4
            if self.contact:
                self.silent_s = 0.0
        else:
            self.silent_s += dt
            self.contact = False

    def status(self):
        if self.silent_s >= LINK_LOSS_S:
            quality = "LOST"
        else:
            quality = "GOOD" if self.physical == "GOOD" else "DEGRADED"
        return LinkStatus(quality, round(self.silent_s, 1))
