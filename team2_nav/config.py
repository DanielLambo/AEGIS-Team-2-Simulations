"""Every number Navigation depends on, with where it came from.

Sprint 1 set the requirement thresholds (documents 03 and 04).
Sprint 3 fixed the design values. Sprint 5 changed the link-loss rule after
Team 3 answered our interface questions on 29 Nov 2026.
"""
import math

# --- Sprint 1: requirement thresholds ---------------------------------------
ARRIVAL_TOL_M = 5.0            # NAV-019  arrive within 5 m of the destination
BOUNDARY_MARGIN_M = 10.0       # NAV-014  warn within 10 m of the boundary
STATUS_PERIOD_S = 1.0          # NAV-017  status to Team 1 once per second
PLAN_LIMIT_S = 10.0            # NAV-011  first route within 10 s
STOP_CONFIRM_TIMEOUT_S = 5.0   # NAV-023  no stop confirmation in 5 s is a fault

# --- Sprint 5: changed with Team 3 (was 10 s lost / stop after 60 s) ---------
LINK_LOSS_S = 3.0              # NAV-025  3 s with no contact = lost link

# --- Sprint 3: design decisions ---------------------------------------------
PLANNER = "astar"              # chosen by trade study (evidence/trade_study.txt)
CELL_M = 2.0                   # occupancy-grid cell size
INFLATE_M = 4.0                # clearance kept from obstacles and the boundary
SENSOR_RANGE_M = 30.0          # obstacle-information source range
LOOKAHEAD_M = 6.0              # pure-pursuit lookahead
OFF_ROUTE_M = 8.0              # cross-track error that forces a replan
POS_SIGMA_MAX_M = 2.5          # NAV-026  half the arrival tolerance
DATUM = (34.78300, -86.57200)  # south-west corner of the range, Huntsville AL

# --- Team 4 limits, from Team 4's answers of 30 Nov 2026 (NAV-012) ----------
CRUISE_MPS = 2.0               # Team 4 nominal max speed (was a 4.0 placeholder)
MODE3_MPS = 1.0                # Team 4 max speed in Mode 3 (degraded)
APPROACH_DECEL = 0.8           # m/s2 used to slow down for arrival; Team 4 says this is safe
TEAM4_MAX_DECEL = 1.0          # m/s2 Team 4 normal braking, used for a safe stop (was 1.5)
TEAM4_MAX_ACCEL = 1.2          # m/s2 Team 4 upper acceleration (1.0 to 1.2)
TEAM4_MAX_TURN_RPS = math.radians(45.0)   # 45 deg/s, confirmed by Team 4
HEAVY_HAUL_KG = 500.0          # Team 4: above 500 kg (up to 1,000 kg) the cap is 1.5 m/s
HEAVY_HAUL_MPS = 1.5           # Not applied: Team 1 accepts at most 500 lb (226.8 kg), so
                               # every mission Navigation can receive is under 500 kg
                               # (checked by test_nav012_team1_payload_limit_...)
KG_PER_LB = 0.45359237
STEER_GAIN = 5.0               # 1/s: heading error to steering rate, closed in one 5 Hz cycle
# Team 2 assumptions Team 4 did not specify:
#   a positive steering_rate_rps turns left (counter-clockwise)
#   Mode 3 is reported in t1.power_health as system_mode == "MODE_3"
MODE3_NAME = "MODE_3"
ESTOP_NAME = "EMERGENCY_STOP"  # Team 4's system_mode during a hardware E-stop

M_PER_MILE = 1609.344          # Team 1's message fields are in miles
