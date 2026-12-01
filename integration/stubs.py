"""Stand-ins for the equipment and teams Navigation connects to.

These are Team 2's simulations of other teams' parts, used only to exercise
our interfaces. None of them is another team's real implementation.
"""
import math

from team2_nav.config import (CRUISE_MPS, ESTOP_NAME, LINK_LOSS_S, MODE3_MPS, MODE3_NAME,
                              SENSOR_RANGE_M, TEAM4_MAX_ACCEL, TEAM4_MAX_DECEL,
                              TEAM4_MAX_TURN_RPS)
from team2_nav.interfaces import (LinkStatus, MoveCommand, PayloadInterlock, PositionFix,
                                  StopRequest, VehicleFeedback)
from team2_nav.world import shape_gap


class Team4Vehicle:
    """IF-T4. Drive and stop equipment built to Team 4's answers of 30 Nov 2026.

    Takes speed plus steering rate (rad/s) and reports the t1.power_health fields
    Navigation reads: actual speed, one brake flag per motor, and system mode.
    """
    MAX_ACCEL = TEAM4_MAX_ACCEL
    MAX_DECEL = TEAM4_MAX_DECEL
    MAX_TURN_RPS = TEAM4_MAX_TURN_RPS

    def __init__(self, x, y, heading_deg):
        self.x, self.y, self.heading, self.speed = x, y, heading_deg, 0.0
        self.turn_rps = 0.0
        self.mode = "NORMAL"            # NORMAL, MODE_3 (degraded) or EMERGENCY_STOP
        self.ignores_stop = False       # set by a test to model a failed stop path

    def apply(self, command, dt):
        target_speed, rate = 0.0, 0.0
        if self.mode == ESTOP_NAME:
            self.speed = self.turn_rps = 0.0    # hardware E-stop: bus open, brakes locked
            return
        if isinstance(command, MoveCommand):
            cap = MODE3_MPS if self.mode == MODE3_NAME else CRUISE_MPS
            target_speed, rate = min(command.speed_mps, cap), command.steering_rate_rps
        elif isinstance(command, StopRequest) and self.ignores_stop:
            target_speed = self.speed
        self.turn_rps = max(-self.MAX_TURN_RPS, min(self.MAX_TURN_RPS, rate))
        self.heading += math.degrees(self.turn_rps) * dt
        if target_speed > self.speed:
            self.speed = min(target_speed, self.speed + self.MAX_ACCEL * dt)
        else:
            self.speed = max(target_speed, self.speed - self.MAX_DECEL * dt)
        self.x += math.cos(math.radians(self.heading)) * self.speed * dt
        self.y += math.sin(math.radians(self.heading)) * self.speed * dt

    def feedback(self):
        """Mechanical brakes engage at zero speed and zero turn (fail-safe)."""
        brakes = self.speed == 0.0 and self.turn_rps == 0.0
        return VehicleFeedback(round(self.speed, 2), (brakes, brakes), self.mode)


class Team5Payload:
    """IF-T5. Team 5's payload controller, as far as Navigation sees it (payload.interlock).

    Per Team 5's contract: departure is permitted only while the payload is SECURED and
    the vehicle has not left; once the vehicle moves it becomes TRAVELLING and the flag
    goes false by design.
    """

    def __init__(self):
        self.secured = True
        self.travelling = False

    def interlock(self, vehicle):
        if vehicle.speed > 0.0:
            self.travelling = True
        if self.travelling:
            return PayloadInterlock(False, "TRAVELLING")
        if not self.secured:
            return PayloadInterlock(False, "PAYLOAD_NOT_SECURED")
        return PayloadInterlock(True)

    def new_mission(self):
        """A new mission assignment re-secures the payload before the next departure."""
        self.travelling = False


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
