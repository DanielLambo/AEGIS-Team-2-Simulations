"""Sprint 2 architecture: operating states and the data that crosses each interface.

IF-T1  Team 1 Mission & Systems Integration   missions in, status and arrival out
IF-T3  Team 3 Communications                  link status in, message frames out
IF-T4  Team 4 Power & Mobility                feedback in, move and stop commands out
IF-T5  Team 5 Payload & Operator Interface    route and status for the operator
"""
from dataclasses import dataclass
from enum import Enum

from .config import CRUISE_MPS, ESTOP_NAME, MODE3_MPS, MODE3_NAME


class NavState(str, Enum):
    IDLE = "IDLE"
    PLANNING = "PLANNING"
    NAVIGATING = "NAVIGATING"
    REPLANNING = "REPLANNING"
    STOPPING = "STOPPING"      # stop requested, vehicle may still be moving
    STOPPED = "STOPPED"        # Team 4 confirmed the vehicle is stationary
    ARRIVED = "ARRIVED"


S = NavState
# The 12 transitions from document 04, section 4. Anything else is a bug.
TRANSITIONS = {
    (S.IDLE, S.PLANNING): 1,        # authorized mission from Team 1
    (S.PLANNING, S.IDLE): 2,        # no valid route, reported to Team 1
    (S.PLANNING, S.NAVIGATING): 3,  # permitted route found
    (S.NAVIGATING, S.ARRIVED): 4,   # within arrival tolerance
    (S.NAVIGATING, S.REPLANNING): 5,  # route blocked, or mission update
    (S.REPLANNING, S.NAVIGATING): 6,  # new permitted route accepted
    (S.REPLANNING, S.STOPPING): 7,  # no valid route, or stopped by Team 1 / link
    (S.NAVIGATING, S.STOPPING): 8,  # cancel, hold, lost link, bad position
    (S.STOPPING, S.STOPPED): 9,     # Team 4 confirms the stop
    (S.STOPPED, S.PLANNING): 10,    # cleared to move again
    (S.STOPPED, S.IDLE): 11,        # cancellation complete
    (S.ARRIVED, S.IDLE): 12,        # navigation completion reported
}


# ---- IF-T1: what we need from a Team 1 mission (NAV-001) --------------------
@dataclass(frozen=True)
class NavTasking:
    mission_id: str
    destination: str
    dest_lat: float
    dest_lon: float
    area_id: str         # allowed operating area


# ---- Position source and obstacle information (Team 2 equipment) ------------
@dataclass(frozen=True)
class PositionFix:
    x: float             # metres east of the datum
    y: float             # metres north of the datum
    heading_deg: float
    sigma_m: float       # 1-sigma position error; above the limit = unreliable


# ---- IF-T3: Team 3 tells us how long the link has been silent ---------------
@dataclass(frozen=True)
class LinkStatus:
    quality: str         # GOOD, DEGRADED or LOST
    silent_s: float      # seconds since the last contact with Team 1


# ---- IF-T4: commands out, feedback in (Team 4's answers, 30 Nov 2026) -------
@dataclass(frozen=True)
class MoveCommand:       # Team 4 drive command
    speed_mps: float
    steering_rate_rps: float   # rad/s; positive turns left (Team 2 assumption)


@dataclass(frozen=True)
class StopRequest:       # a request, not proof of a stop
    reason: str


# ---- IF-T5: Team 5 payload.interlock on I6 (agreed 30 Nov 2026) --------------
@dataclass(frozen=True)
class PayloadInterlock:  # gates departure only; it is false by design while travelling
    departure_permitted: bool
    reason: str = None


@dataclass(frozen=True)
class VehicleFeedback:   # the fields of Team 4's t1.power_health that Navigation reads
    actual_speed_mps: float
    brake_engaged: tuple       # one flag per motor
    system_mode: str

    @property
    def stopped(self):
        """Team 4's rule: speed exactly 0.0 and both motor brakes engaged, or E-stop mode."""
        if self.system_mode == ESTOP_NAME:
            return True
        return (self.actual_speed_mps == 0.0 and len(self.brake_engaged) == 2
                and all(self.brake_engaged))

    @property
    def speed_limit_mps(self):
        """Team 4 caps speed at 1.0 m/s in Mode 3 (degraded), 2.0 m/s otherwise."""
        return MODE3_MPS if self.system_mode == MODE3_NAME else CRUISE_MPS
