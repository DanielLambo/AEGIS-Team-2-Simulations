"""Operational scenarios. Each is a script of what the operator, the world and the
other teams do; Navigation's responses are whatever its code decides."""
from mission_states import MissionState

from team2_nav.interfaces import NavState


def nominal(h):
    """Authorized mission, planned route, arrival. Team 1 decides mission completion."""
    h.operator_mission("AEGIS-001", "Supply Point Alpha", 250)
    yield h.after(4)                      # READY but not started: Navigation must not move
    h.team1_start()
    yield h.when(h.arrival_accepted)
    yield from h.deliver_payload()


def blocked_route(h):
    """The primary crossing is blocked mid-mission. Stop, replan, Team 1 approves the detour."""
    h.operator_mission("AEGIS-002", "Supply Point Alpha", 250)
    yield h.after(2)
    h.team1_start()
    yield h.when(lambda: h.vehicle.x > 150)
    h.world_hazard("bridge")
    yield h.when(lambda: h.manager.state is MissionState.REPLANNING)
    yield h.after(3)
    h.team4_power(16.0)                   # Team 4 remaining range, miles
    yield h.after(2)
    h.team1_evaluate_reroute()            # Team 1's range gate
    yield h.when(h.arrival_accepted)
    yield from h.deliver_payload()


def comms_loss(h):
    """Link degrades, then drops. 3 s of silence: safe stop. Link returns: automatic resume."""
    h.operator_mission("AEGIS-003", "Supply Point Alpha", 250)
    yield h.after(2)
    h.team1_start()
    yield h.when(lambda: h.vehicle.x > 150)
    h.link_set("DEGRADED")
    yield h.after(9)
    h.link_set("DOWN")
    yield h.after(16)
    h.link_set("GOOD")
    yield h.when(h.arrival_accepted)
    yield from h.deliver_payload()


def cancellation(h):
    """Team 1 cancels mid-route. STOPPING on the request, STOPPED only on Team 4's confirmation."""
    h.operator_mission("AEGIS-004", "Supply Point Alpha", 250)
    yield h.after(2)
    h.team1_start()
    yield h.when(lambda: h.vehicle.x > 230)
    h.team1_cancel()
    yield h.when(lambda: h.nav.state is NavState.IDLE)
    yield h.after(5)


def bad_position(h):
    """Position error grows past the limit. Stop, report, wait until it is trusted again."""
    h.operator_mission("AEGIS-005", "Supply Point Alpha", 250)
    yield h.after(2)
    h.team1_start()
    yield h.when(lambda: h.vehicle.x > 200)
    h.gps_set(6.0)
    yield h.when(lambda: h.nav.state is NavState.STOPPED)
    yield h.after(8)
    h.gps_set(0.6)
    yield h.when(lambda: h.nav.position_ok)
    yield h.after(3)
    h.operator_resume()                   # Team 1's policy: a WARNING hold needs an operator
    yield h.when(h.arrival_accepted)
    yield from h.deliver_payload()


def no_valid_route(h):
    """Both crossings are closed. Report no valid route and wait for Team 1's direction."""
    h.prior_report("ford")
    h.operator_mission("AEGIS-006", "Supply Point Alpha", 250)
    yield h.after(2)
    h.team1_start()
    yield h.when(lambda: h.vehicle.x > 150)
    h.world_hazard("bridge")
    yield h.when(lambda: h.nav.state is NavState.STOPPED)
    yield h.after(6)
    h.team1_cancel()
    yield h.when(lambda: h.nav.state is NavState.IDLE)
    yield h.after(4)


def iron_hawk(h):
    """Operation IRON HAWK: the handbook's final demonstration, start to finish."""
    moving = lambda x: lambda: h.vehicle.x > x and h.nav.state is NavState.NAVIGATING
    # 1. The system receives a mission.
    h.operator_mission("IRONHAWK-01", "Supply Point Alpha", 250)
    yield h.after(3)
    h.team1_start()
    # 2. Communications quality degrades, then the link drops.
    yield h.when(moving(105))
    h.link_set("DEGRADED")
    yield h.after(8)
    h.link_set("DOWN")
    yield h.after(13)
    h.link_set("GOOD")
    # 3. The primary route becomes unavailable.
    yield h.when(moving(175))
    h.world_hazard("bridge")
    yield h.when(lambda: h.manager.state is MissionState.REPLANNING)
    yield h.after(3)
    h.team4_power(16.0)
    yield h.after(2)
    h.team1_evaluate_reroute()
    # 4 and 5. The operator issues a new mission command; its payload changes
    #          within Team 1's 500 lb bound.
    yield h.when(moving(335))
    h.team1_cancel()
    yield h.when(lambda: h.nav.state is NavState.IDLE)
    yield h.after(2)
    h.team1_reset()
    h.operator_mission("IRONHAWK-02", "Supply Point Bravo", 320)
    yield h.after(3)
    h.team1_start()
    # 6. A simulated subsystem fault occurs (Team 4).
    yield h.when(moving(440))
    h.team4_fault("MOTOR_OVERHEAT", "CRITICAL")
    yield h.when(lambda: h.nav.state is NavState.STOPPED)
    yield h.after(6)
    # 7. The system recovers.
    h.team4_fault_cleared("MOTOR_OVERHEAT")
    h.team1_recover()
    yield h.after(2)
    h.operator_resume()
    yield h.when(h.arrival_accepted)
    yield from h.deliver_payload()


SCENARIOS = [
    ("nominal", "Nominal delivery", nominal),
    ("blocked", "Blocked route", blocked_route),
    ("comms", "Lost link", comms_loss),
    ("cancel", "Cancellation", cancellation),
    ("position", "Unreliable position", bad_position),
    ("noroute", "No valid route", no_valid_route),
    ("ironhawk", "Operation IRON HAWK", iron_hawk),
]
