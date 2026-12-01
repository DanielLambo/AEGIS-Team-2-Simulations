"""Every number Navigation depends on, with where it came from.

Sprint 1 set the requirement thresholds (documents 03 and 04).
Sprint 3 fixed the design values. Sprint 5 changed the link-loss rule after
Team 3 answered our interface questions on 29 Nov 2026.
"""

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

# --- Placeholders until Team 4 confirms its limits (NAV-012) -----------------
CRUISE_MPS = 4.0
APPROACH_DECEL = 0.8           # m/s2 used to slow down for arrival
TEAM4_MAX_DECEL = 1.5          # m/s2 controlled safe stop

M_PER_MILE = 1609.344          # Team 1's message fields are in miles
