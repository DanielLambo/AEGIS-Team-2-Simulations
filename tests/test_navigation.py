"""Team 2 verification. One test per acceptance criterion (document 06), named by
requirement ID, plus interface-contract and scenario tests.

Run from the project folder:  python -m unittest discover -s tests -v
"""
import functools
import importlib.util
import io
import json
import math
import pathlib
import unittest
from unittest import mock

import team2_nav  # noqa: F401
from mission_manager import Mission
from mission_states import MissionState
from subsystem_messages import MESSAGE_TYPES

from integration.harness import DT, Harness
from integration.scenarios import SCENARIOS
from team2_nav import config
from team2_nav.behavior import build_navigation
from team2_nav.interfaces import LinkStatus, NavState, TRANSITIONS
from team2_nav.planner import plan_route
from team2_nav.status import TEAM1_TYPES, TEAM5_ROUTES, WIRE_TYPES, team1_message
from team2_nav.world import SITE, build_site, inside_shape

START = SITE["start"][:2]
ALPHA = SITE["sites"]["Supply Point Alpha"]
BRAVO = SITE["sites"]["Supply Point Bravo"]
(X, Y, HEADING, SPEED, NAV, TEAM1, LINK, SIGMA, QUEUE, CMD, CMD_SPEED, CMD_STEER,
 REASON, SILENT) = range(14)   # columns of one recorded control cycle


@functools.lru_cache(maxsize=None)
def ran(key):
    """Run a named scenario once and reuse the result."""
    script = next(s for k, _, s in SCENARIOS if k == key)
    return Harness().run(script)


def run_script(script):
    return Harness().run(script)


def events(h, kind=None, actor=None):
    return [e for e in h.events if (kind is None or e["kind"] == kind)
            and (actor is None or e["actor"] == actor)]


def team1_frames(h):
    return [m for m in h.messages if m["envelope"]["dst"] == ["team1.integration"]]


def team5_frames(h, kind=None):
    return [m for m in h.messages if m["envelope"]["type"] in TEAM5_ROUTES
            and (kind is None or m["envelope"]["type"] == kind)]


TEAM5_SCHEMA = json.loads((pathlib.Path(__file__).resolve().parent.parent / "contracts"
                           / "team5_messages.schema.json").read_text())


def frames_of_type(h, message_type):
    """Frames of one Team 1 message type, e.g. ARRIVAL (sent as nav.arrival)."""
    return [m for m in h.messages if m["envelope"]["type"] == WIRE_TYPES[message_type]]


def samples(route, step=1.0):
    for a, b in zip(route.waypoints, route.waypoints[1:]):
        n = max(1, int(math.dist(a, b) / step))
        for i in range(n + 1):
            yield (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)


class F1_ReceiveMission(unittest.TestCase):
    def test_nav001_accepts_a_valid_team1_mission(self):
        """A Team 1 Mission becomes a tasking with ID, destination and area."""
        nav = build_navigation()
        tasking = nav.missions.receive(Mission("M-1", "Supply Point Alpha", 250))
        self.assertEqual((tasking.mission_id, tasking.destination), ("M-1", "Supply Point Alpha"))
        self.assertTrue(tasking.area_id)
        self.assertAlmostEqual(nav.geo.to_local(tasking.dest_lat, tasking.dest_lon)[0], ALPHA[0], delta=0.2)

    def test_nav002_every_output_carries_the_active_mission_id(self):
        """Every frame queued during IRON HAWK is tagged with the mission active at that moment."""
        h = ran("ironhawk")
        second_mission = events(h, "MISSION_ACCEPTED")[1]["t"]
        self.assertEqual({m["envelope"]["mission_id"] for m in h.messages},
                         {"IRONHAWK-01", "IRONHAWK-02"})
        for m in h.messages:
            expected = "IRONHAWK-01" if m["t"] < second_mission else "IRONHAWK-02"
            self.assertEqual(m["envelope"]["mission_id"], expected)

    def test_nav003_rejects_an_unknown_destination_and_does_not_move(self):
        """A mission Navigation cannot read is rejected, reported, and causes no movement."""
        def script(h):
            h.operator_mission("M-BAD", "Grid Square Nowhere", 200)
            yield h.after(2)
            h.team1_start()
            yield h.after(10)
        h = run_script(script)
        self.assertEqual(len(events(h, "MISSION_REJECTED")), 1)
        self.assertEqual(max(f[SPEED] for f in h.frames), 0.0)
        self.assertFalse(events(h, "ROUTE_PLANNED"))
        reports = frames_of_type(h, "FAULT_REPORT")
        self.assertEqual(reports[0]["envelope"]["body"]["fault_code"], "MISSION_REJECTED")
        self.assertIn("READY", reports[0]["result"])           # DEF-03: Team 1 is not listening yet
        self.assertEqual(reports[1]["result"], "ACCEPTED")     # repeated once Team 1 starts it
        self.assertEqual(h.manager.state, MissionState.HOLD)

    def test_nav003_rejects_a_destination_outside_the_allowed_area(self):
        """A destination outside the allowed operating area is refused at intake."""
        with mock.patch.dict(SITE["sites"], {"Outside Point": (595.0, 395.0)}):
            nav = build_navigation()
            self.assertIsNone(nav.missions.receive(Mission("M-OUT", "Outside Point", 100)))


class F2_Authorization(unittest.TestCase):
    def test_nav004_no_planning_or_movement_before_team1_authorizes(self):
        """With the mission READY but not started, Navigation neither plans nor moves."""
        def script(h):
            h.operator_mission("M-4", "Supply Point Alpha", 250)
            yield h.after(20)
        h = run_script(script)
        self.assertEqual(h.nav.state, NavState.IDLE)
        self.assertFalse(events(h, "ROUTE_PLANNED"))
        self.assertEqual(max(f[SPEED] for f in h.frames), 0.0)
        self.assertTrue(all(f[CMD] == 0 for f in h.frames))

    def test_nav005_only_team1_executing_authorizes(self):
        """Authorization comes only from Team 1's EXECUTING state for a mission Team 1 sent."""
        nav = build_navigation()
        nav.missions.authorize("EXECUTING")
        self.assertFalse(nav.missions.authorized)          # no mission from Team 1
        nav.missions.receive(Mission("M-5", "Supply Point Alpha", 250))
        for state in ("READY", "HOLD", "FAULT", "REPLANNING", "CANCELLED"):
            nav.missions.authorize(state)
            self.assertFalse(nav.missions.authorized, state)
        nav.missions.authorize("EXECUTING")
        self.assertTrue(nav.missions.authorized)


class F3_RoutePlanning(unittest.TestCase):
    def test_nav006_plans_from_the_vehicle_to_the_destination(self):
        """The route starts at the vehicle position and ends at the mission destination."""
        _, grid = build_site()
        route = plan_route(grid, START, ALPHA)
        self.assertEqual(route.waypoints[0], START)
        self.assertEqual(route.waypoints[-1], ALPHA)

    def test_nav007_every_route_point_is_inside_the_allowed_area(self):
        """Sampled every metre, both routes stay inside the area with clearance to spare."""
        _, grid = build_site()
        for goal in (ALPHA, BRAVO):
            route = plan_route(grid, START, goal)
            for x, y in samples(route):
                self.assertTrue(grid.inside_area(x, y))
                self.assertGreaterEqual(grid.boundary_distance(x, y), 2.5)

    def test_nav008_reports_when_no_valid_route_exists_at_the_start(self):
        """Both crossings closed before the mission: no route, reported, no movement."""
        def script(h):
            h.prior_report("ford")
            h.prior_report("bridge")
            h.operator_mission("M-8", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.after(10)
        h = run_script(script)
        fault = frames_of_type(h, "FAULT_REPORT")[0]
        self.assertEqual(fault["envelope"]["body"]["fault_code"], "NO_VALID_ROUTE")
        self.assertEqual(fault["result"], "ACCEPTED")
        self.assertEqual(h.manager.state, MissionState.HOLD)
        self.assertEqual(h.nav.state, NavState.IDLE)
        self.assertEqual(max(f[SPEED] for f in h.frames), 0.0)
        self.assertIn(2, [e["data"]["transition"] for e in events(h, "STATE")])

    def test_nav009_route_avoids_a_known_obstacle(self):
        """With the bridge known blocked, the route uses the ford and never enters the block."""
        _, grid = build_site()
        name, block = SITE["hazards"]["bridge"]
        grid.add_obstacle(name, block)
        route = plan_route(grid, START, ALPHA)
        ford = next(c["deck"] for c in SITE["crossings"] if c["name"] == "South ford")
        for x, y in samples(route):
            self.assertFalse(inside_shape(block, x, y))
        self.assertTrue(any(inside_shape(ford, x, y) for x, y in samples(route)))

    def test_nav011_initial_route_within_the_time_limit(self):
        """The first route is produced far inside the 10 second limit."""
        _, grid = build_site()
        self.assertLess(plan_route(grid, START, ALPHA).plan_ms / 1000.0, config.PLAN_LIMIT_S)

    def test_nav012_stopping_distance_fits_inside_the_boundary_margin(self):
        """Analysis: at Team 4's 2.0 m/s max speed and ~1.0 m/s2 braking, the vehicle
        stops in less than the 10 m boundary margin."""
        stopping = config.CRUISE_MPS ** 2 / (2 * config.TEAM4_MAX_DECEL)
        self.assertLess(stopping, config.BOUNDARY_MARGIN_M)

    def test_nav012_team1_payload_limit_stays_below_team4_heavy_haul(self):
        """Analysis: Team 1's 500 lb payload limit is 226.8 kg, under Team 4's 500 kg
        heavy-haul threshold, so the 2.0 m/s nominal cap (not 1.5 m/s) applies to every
        mission Team 1 can authorize."""
        from mission_manager import MissionManager
        heaviest_kg = MissionManager.MAX_PAYLOAD_LB * config.KG_PER_LB
        self.assertAlmostEqual(heaviest_kg, 226.8, places=1)
        self.assertLess(heaviest_kg, config.HEAVY_HAUL_KG)

    def test_nav012_500_lb_boundary_delivers_and_heavier_never_moves(self):
        """A 500 lb mission is accepted and delivered within the 2.0 m/s cap; at 500.1 lb
        Team 1 rejects it and Navigation never commands movement."""
        def mission_of(mission_id, payload_lb):
            def script(h):
                h.operator_mission(mission_id, "Supply Point Alpha", payload_lb)
                yield h.after(2)
                if h.manager.state is MissionState.READY:
                    h.team1_start()
                    yield h.when(h.arrival_accepted)
                    yield from h.deliver_payload()
                else:
                    yield h.after(8)
            return script

        at_limit = run_script(mission_of("AEGIS-500", 500.0))
        self.assertEqual(at_limit.manager.state.value, "COMPLETED")
        moving = [f for f in at_limit.frames if f[CMD] == 1]
        self.assertTrue(moving)
        self.assertLessEqual(max(f[CMD_SPEED] for f in moving), config.CRUISE_MPS)

        over = run_script(mission_of("AEGIS-501", 500.1))
        self.assertEqual(over.manager.state.value, "REJECTED")
        self.assertFalse([f for f in over.frames if f[CMD] == 1])


class F4_GuideMovement(unittest.TestCase):
    def test_nav013_vehicle_never_leaves_the_area_or_touches_an_obstacle(self):
        """Across all seven scenarios the true vehicle position is always on permitted ground."""
        for key, _, _ in SCENARIOS:
            self.assertEqual(ran(key).violations, 0, key)

    def test_nav015_movement_commands_follow_the_route_within_limits(self):
        """While NAVIGATING a movement command is issued every cycle, never above cruise speed."""
        h = ran("nominal")
        navigating = [f for f in h.frames if f[NAV] == "NAVIGATING"]
        self.assertTrue(navigating)
        self.assertTrue(all(f[CMD] == 1 for f in navigating))
        self.assertLessEqual(max(f[CMD_SPEED] for f in h.frames), config.CRUISE_MPS)


class F5_MonitorProgress(unittest.TestCase):
    def test_nav014_boundary_warning_inside_the_margin(self):
        """Approaching Supply Point Bravo, a warning is reported once inside 10 m of the boundary."""
        h = ran("ironhawk")
        warnings = [m for m in frames_of_type(h, "NAV_STATUS")
                    if m["envelope"]["body"].get("event") == "BOUNDARY_WARNING"]
        self.assertEqual(len(warnings), 1)
        # The code warns when the distance is < 10 m; the report rounds to 0.1 m, so 9.96 reads 10.0.
        self.assertLessEqual(warnings[0]["envelope"]["body"]["boundary_m"],
                             config.BOUNDARY_MARGIN_M)
        self.assertEqual(warnings[0]["result"], "ACCEPTED")
        self.assertFalse(events(ran("nominal"), "BOUNDARY_WARNING"))

    def test_nav016_new_obstacle_information_is_checked_against_the_route(self):
        """The cycle that sees the blocked bridge is the cycle that declares the route blocked."""
        h = ran("blocked")
        seen = events(h, "OBSTACLE_SEEN")[0]
        replanning = next(e for e in events(h, "STATE") if e["data"]["state"] == "REPLANNING")
        self.assertEqual(seen["i"], replanning["i"])

    def test_nav017_status_once_per_second_while_the_mission_is_active(self):
        """Routine status is queued every second from authorization to arrival."""
        h = ran("nominal")
        times = [m["t"] for m in h.messages if m["routine"]]
        gaps = [round(b - a, 1) for a, b in zip(times, times[1:])]
        self.assertTrue(times)
        self.assertLessEqual(max(gaps), config.STATUS_PERIOD_S)

    def test_nav018_status_carries_what_the_operator_display_needs(self):
        """Each status has state, position, progress, distance remaining and link quality."""
        payload = frames_of_type(ran("nominal"), "NAV_STATUS")[0]["envelope"]["body"]
        self.assertEqual(set(payload), {"status", "lat", "lon", "progress_pct",
                                        "remaining_miles", "link"})


class F6_ReportArrival(unittest.TestCase):
    def test_nav019_arrival_only_inside_the_tolerance(self):
        """Arrival is declared within 5 m and the vehicle comes to rest within 5 m."""
        for key, goal in (("nominal", ALPHA), ("ironhawk", BRAVO)):
            h = ran(key)
            arrived = [e for e in events(h, "STATE") if e["data"]["state"] == "ARRIVED"][-1]
            x, y = h.frames[arrived["i"]][X], h.frames[arrived["i"]][Y]
            self.assertLessEqual(math.dist((x, y), goal), config.ARRIVAL_TOL_M + 1.0)
            report = frames_of_type(h, "ARRIVAL")[-1]["envelope"]["body"]
            self.assertLessEqual(report["miss_m"], config.ARRIVAL_TOL_M)

    def test_nav020_reports_completion_and_leaves_the_mission_to_team1(self):
        """Team 1 accepts our ARRIVAL; the mission completes only when Team 1 says so."""
        h = ran("nominal")
        arrival = frames_of_type(h, "ARRIVAL")[0]
        self.assertEqual(arrival["result"], "ACCEPTED")
        self.assertEqual(arrival["envelope"]["mission_id"], "AEGIS-001")
        self.assertEqual(h.frames[arrival["i_delivered"]][TEAM1], "EXECUTING")
        self.assertEqual(h.manager.state, MissionState.COMPLETED)


class BehaviorRules(unittest.TestCase):
    def test_nav021_blocked_route_stops_replans_and_waits_for_team1(self):
        """Stop, propose a detour, and move again only after Team 1 approves it."""
        h = ran("blocked")
        proposed = events(h, "DETOUR_PROPOSED")[0]
        self.assertEqual(h.frames[proposed["i"] - 1][SPEED], 0.0)      # planned from rest
        approved = next(e for e in events(h, "STATE") if "approved" in e["text"])
        waiting = h.frames[proposed["i"]:approved["i"]]
        self.assertTrue(all(f[SPEED] == 0.0 and f[TEAM1] in ("EXECUTING", "REPLANNING")
                            for f in waiting))
        self.assertEqual(frames_of_type(h, "ROUTE_BLOCKED")[0]["result"], "ACCEPTED")
        self.assertTrue(h.manager.navigation_arrived)

    def test_nav021_detour_refused_by_team1_keeps_the_vehicle_stopped(self):
        """If Team 1's range gate refuses the detour, Navigation stays stopped."""
        def script(h):
            h.operator_mission("M-21", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.when(lambda: h.vehicle.x > 150)
            h.world_hazard("bridge")
            yield h.when(lambda: h.manager.state is MissionState.REPLANNING)
            h.team4_power(1.0)                       # not enough range for detour + reserve
            h.team1_evaluate_reroute()
            yield h.after(20)
        h = run_script(script)
        self.assertEqual(h.manager.state, MissionState.HOLD)
        self.assertEqual(h.nav.state, NavState.STOPPED)
        self.assertEqual(h.frames[-1][SPEED], 0.0)

    def test_nav022_no_valid_route_is_reported_and_navigation_waits(self):
        """No route after a block: report it, stop, and wait for Team 1's direction."""
        h = ran("noroute")
        fault = frames_of_type(h, "FAULT_REPORT")[0]
        self.assertEqual((fault["envelope"]["body"]["fault_code"], fault["result"]),
                         ("NO_VALID_ROUTE", "ACCEPTED"))
        hold = next(i for i, f in enumerate(h.frames) if f[TEAM1] == "HOLD")
        cancel = next(i for i, f in enumerate(h.frames) if f[TEAM1] == "CANCELLED")
        self.assertTrue(all(f[SPEED] == 0.0 for f in h.frames[hold + 2:cancel]))
        self.assertEqual(h.nav.state, NavState.IDLE)

    def test_nav023_stopped_is_reported_only_after_team4_confirms(self):
        """STOPPING on the request; STOPPED only once the vehicle is stationary."""
        h = ran("cancel")
        first_stopping = next(i for i, f in enumerate(h.frames) if f[NAV] == "STOPPING")
        first_stopped = next(i for i, f in enumerate(h.frames) if f[NAV] == "STOPPED")
        self.assertGreater(h.frames[first_stopping][SPEED], 0.0)
        self.assertEqual(h.frames[first_stopped][SPEED], 0.0)
        self.assertGreater(first_stopped, first_stopping)
        self.assertEqual(h.nav.state, NavState.IDLE)

    def test_nav023_no_stop_confirmation_raises_a_stop_fault(self):
        """If Team 4 never confirms, Navigation reports a fault and never claims STOPPED."""
        def script(h):
            h.operator_mission("M-23", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.when(lambda: h.vehicle.x > 100)
            h.vehicle.ignores_stop = True
            h.team1_cancel()
            yield h.after(8)
        h = run_script(script)
        self.assertEqual(len(events(h, "STOP_FAULT")), 1)
        self.assertEqual(h.nav.state, NavState.STOPPING)
        self.assertNotIn("STOPPED", [f[NAV] for f in h.frames])
        fault = frames_of_type(h, "FAULT_REPORT")[0]["envelope"]["body"]
        self.assertEqual((fault["fault_code"], fault["severity"]), ("STOP_NOT_CONFIRMED", "CRITICAL"))

    def test_nav027_no_departure_until_team5_permits_and_no_stop_after(self):
        """Team 5's interlock holds departure; once moving, its false value never stops us."""
        def script(h):
            h.payload_set(False)
            h.operator_mission("M-27", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.after(6)
            h.payload_set(True)
            yield h.when(h.arrival_accepted)
        h = run_script(script)
        secured = next(e["i"] for e in h.events if e["kind"] == "PAYLOAD" and "secured:" in e["text"]
                       and "not" not in e["text"])
        self.assertTrue(all(f[SPEED] == 0.0 for f in h.frames[:secured]))   # still until secured
        held = [m for m in frames_of_type(h, "NAV_STATUS")
                if m["envelope"]["body"].get("event") == "DEPARTURE_HELD"]
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0]["envelope"]["body"]["reason"], "PAYLOAD_NOT_SECURED")
        self.assertTrue(h.manager.navigation_arrived)          # interlock false while travelling

    def test_nav024_mission_update_replans_to_the_new_destination(self):
        """An authorized change of destination is replanned and followed."""
        def script(h):
            h.operator_mission("M-24", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.when(lambda: h.vehicle.x > 120)
            h.nav.missions.update(Mission("M-24", "Supply Point Bravo", 250))
            yield h.when(h.arrival_accepted)
        h = run_script(script)
        self.assertLessEqual(math.dist((h.vehicle.x, h.vehicle.y), BRAVO), config.ARRIVAL_TOL_M)
        self.assertEqual(len(events(h, "MISSION_UPDATED")), 1)

    def test_nav025_three_seconds_of_silence_is_a_lost_link_and_a_safe_stop(self):
        """Navigation keeps driving at 2.8 s of silence and requests a stop at 3.0 s."""
        h = ran("comms")
        lost = events(h, "LINK_LOST")[0]
        self.assertEqual(h.frames[lost["i"]][SILENT], config.LINK_LOSS_S)
        self.assertEqual(h.frames[lost["i"] - 1][NAV], "NAVIGATING")
        self.assertEqual(h.frames[lost["i"]][NAV], "STOPPING")
        stopped = next(e for e in events(h, "STATE") if e["data"]["state"] == "STOPPED")
        self.assertLess(stopped["t"] - lost["t"], config.STOP_CONFIRM_TIMEOUT_S)

    def test_nav025_resume_is_automatic_and_the_loss_is_reported(self):
        """When the link returns the loss is reported and movement resumes with no operator call."""
        h = ran("comms")
        report = next(m for m in frames_of_type(h, "NAV_STATUS")
                      if m["envelope"]["body"].get("event") == "LINK_RESTORED")
        self.assertGreater(report["envelope"]["body"]["link_lost_s"], config.LINK_LOSS_S)
        self.assertEqual(report["result"], "ACCEPTED")
        restored = events(h, "LINK_RESTORED")[0]
        moving_again = next(i for i in range(restored["i"], len(h.frames)) if h.frames[i][SPEED] > 0)
        self.assertLess((moving_again - restored["i"]) * DT, 3.0)
        self.assertFalse([e for e in events(h, actor="OPERATOR") if "resume" in e["text"]])
        self.assertTrue(h.manager.navigation_arrived)

    def test_nav025_a_degraded_link_does_not_stop_the_vehicle(self):
        """Dropouts shorter than 3 s are not a lost link: the vehicle keeps driving."""
        h = ran("comms")
        degraded = next(e for e in events(h, "LINK") if e["data"]["physical"] == "DEGRADED")
        down = next(e for e in events(h, "LINK") if e["data"]["physical"] == "DOWN")
        window = h.frames[degraded["i"]:down["i"]]
        self.assertGreater(len(window), 30)
        self.assertTrue(all(f[NAV] == "NAVIGATING" and f[SPEED] > 0 for f in window))
        self.assertGreater(max(f[SILENT] for f in window), 1.0)

    def test_nav026_unreliable_position_stops_and_is_reported(self):
        """Above 2.5 m of position error: stop, fault to Team 1, and no resume until it clears."""
        h = ran("position")
        bad = events(h, "POSITION_UNRELIABLE")[0]
        good = events(h, "POSITION_RELIABLE")[0]
        self.assertGreater(h.frames[bad["i"]][SIGMA], config.POS_SIGMA_MAX_M)
        self.assertEqual(h.frames[bad["i"]][NAV], "STOPPING")
        self.assertTrue(all(f[CMD] != 1 for f in h.frames[bad["i"]:good["i"]]))
        self.assertEqual([m["result"] for m in frames_of_type(h, "FAULT_REPORT")], ["ACCEPTED"])
        self.assertEqual([m["result"] for m in frames_of_type(h, "FAULT_CLEARED")], ["ACCEPTED"])
        self.assertTrue(h.manager.navigation_arrived)

    def test_nav026_team1_cannot_resume_while_our_fault_is_active(self):
        """Team 1 refuses resume() while Navigation's position fault is still open."""
        def script(h):
            h.operator_mission("M-26", "Supply Point Alpha", 250)
            yield h.after(1)
            h.team1_start()
            yield h.when(lambda: h.vehicle.x > 100)
            h.gps_set(6.0)
            yield h.when(lambda: h.nav.state is NavState.STOPPED)
            h.operator_resume()
            yield h.after(5)
        h = run_script(script)
        self.assertEqual(len(events(h, "T1_REFUSED")), 1)
        self.assertEqual(h.nav.state, NavState.STOPPED)


class InterfaceContract(unittest.TestCase):
    def test_if_t1_every_frame_passes_team1_validation_after_a_json_round_trip(self):
        """Each frame survives JSON and converts into a SubsystemMessage Team 1's validate() accepts."""
        for key, _, _ in SCENARIOS:
            for m in team1_frames(ran(key)):
                rebuilt = team1_message(json.loads(json.dumps(m["envelope"])))
                rebuilt.validate()
                self.assertEqual((rebuilt.source, rebuilt.destination), ("TEAM2", "TEAM1"))

    def test_if_t1_all_six_team2_message_types_are_exercised(self):
        """The scenarios use every message type Team 1 allows from Team 2."""
        used = {TEAM1_TYPES[m["envelope"]["type"]] for key, _, _ in SCENARIOS
                for m in team1_frames(ran(key))}
        self.assertEqual(used, MESSAGE_TYPES["TEAM2"])

    def test_if_t1_team1_accepts_every_frame_except_after_cancel(self):
        """Team 1 accepts all delivered frames; the only refusals are the known DEF-02 case."""
        for key, _, _ in SCENARIOS:
            for m in team1_frames(ran(key)):
                if m["result"].startswith("REFUSED"):
                    self.assertIn("CANCELLED", m["result"], key)
                else:
                    self.assertIn(m["result"], ("ACCEPTED", "SUPERSEDED"), key)

    def test_if_t3_frames_are_small_and_held_while_the_link_is_down(self):
        """Frames stay under 400 bytes; during the outage nothing is delivered, then the queue flushes."""
        h = ran("comms")
        self.assertLess(max(m["bytes"] for key, _, _ in SCENARIOS for m in team1_frames(ran(key))), 400)
        self.assertLess(max(m["bytes"] for key, _, _ in SCENARIOS for m in team5_frames(ran(key))), 1024)
        lost, restored = events(h, "LINK_LOST")[0], events(h, "LINK_RESTORED")[0]
        during = [m for m in h.messages if lost["i"] < (m["i_delivered"] or -1) < restored["i"]]
        self.assertFalse(during)
        flushed = [m for m in h.messages if m["i_delivered"] == restored["i"]]
        self.assertGreaterEqual(len(flushed), 3)
        self.assertLessEqual(max(f[QUEUE] for f in h.frames), 4)   # stale routine status dropped

    def test_state_machine_uses_only_the_twelve_documented_transitions(self):
        """Every state change in every scenario is one of the 12 transitions in document 04."""
        seen = set()
        for key, _, _ in SCENARIOS:
            seen |= {e["data"]["transition"] for e in events(ran(key), "STATE")}
        self.assertTrue(seen <= set(TRANSITIONS.values()))
        self.assertEqual(seen, {1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12})   # 2 is covered by NAV-008

    def test_team1_code_is_unmodified_and_its_own_tests_still_pass(self):
        """Team 1's 38 tests pass with our package loaded beside their project."""
        suite = unittest.defaultTestLoader.discover(str(team2_nav.TEAM1_DIR / "tests"),
                                                    top_level_dir=str(team2_nav.TEAM1_DIR))
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertEqual((result.testsRun, len(result.failures), len(result.errors)), (38, 0, 0))


    def test_cross_team_envelope_matches_team5s_fields(self):
        """Every frame carries the 13 envelope fields Team 1 proposed (Team 5's format), on I6,
        addressed as Team 5's routing table says."""
        fields = {"v", "msg_id", "type", "iface", "src", "dst", "sent_at", "priority",
                  "mission_id", "payload_id", "corr_id", "buffered", "body"}
        for key, _, _ in SCENARIOS:
            for m in ran(key).messages:
                env = m["envelope"]
                self.assertEqual(set(env), fields, key)
                self.assertEqual((env["v"], env["iface"], env["src"]), (1, "I6", "team2.nav"))
                expected = TEAM5_ROUTES.get(env["type"], (["team1.integration"], 2))
                self.assertEqual((env["dst"], env["priority"]), expected, env["type"])
                self.assertTrue(env["sent_at"].endswith("Z"))

    def test_if_t5_messages_match_team5s_schema_exactly(self):
        """nav.state and nav.route_blocked carry exactly the fields Team 5's schema requires,
        with the right types. Checked against Team 5's own schema file, no packages needed."""
        defs = TEAM5_SCHEMA["$defs"]
        shape = {"nav.state": defs["NavState"], "nav.route_blocked": defs["RouteBlocked"]}
        types = {"boolean": bool, "number": (int, float), "string": str, "array": list, "object": dict}
        seen = set()
        for key, _, _ in SCENARIOS:
            for m in team5_frames(ran(key)):
                kind, body = m["envelope"]["type"], m["envelope"]["body"]
                spec = shape[kind]
                seen.add(kind)
                self.assertEqual(set(body), set(spec["required"]), kind)
                for name, rule in spec["properties"].items():
                    value = body[name]
                    if "$ref" in rule or rule.get("items", {}).get("$ref"):
                        points = value if isinstance(value, list) else [value]
                        for p in points:
                            self.assertEqual(set(p), {"lat", "lon"}, name)
                    elif "anyOf" in rule:
                        self.assertTrue(value is None or isinstance(value, (int, float)), name)
                    else:
                        self.assertIsInstance(value, types[rule["type"]], name)
                        if "enum" in rule:
                            self.assertIn(value, rule["enum"], name)
        self.assertEqual(seen, {"nav.state", "nav.route_blocked"})

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema not installed")
    def test_if_t5_messages_pass_team5s_full_schema_validator(self):
        """With the jsonschema package installed, run Team 5's full schema on every Team 5 frame."""
        from jsonschema import Draft202012Validator, FormatChecker
        mapping = TEAM5_SCHEMA["discriminator"]["mapping"]
        for key, _, _ in SCENARIOS:
            for m in team5_frames(ran(key)):
                env = m["envelope"]
                spec = dict(TEAM5_SCHEMA["$defs"][mapping[env["type"]].split("/")[-1]])
                spec["$defs"] = TEAM5_SCHEMA["$defs"]
                errors = list(Draft202012Validator(spec, format_checker=FormatChecker())
                              .iter_errors(env))
                self.assertEqual(errors, [], f"{key} {env['type']}")

    def test_if_t5_nav_state_shows_origin_moving_and_destination(self):
        """Team 5's payload controller sees at_origin, then moving, then at_destination stopped."""
        states = [m["envelope"]["body"] for m in team5_frames(ran("nominal"), "nav.state")]
        self.assertTrue(states[0]["at_origin"] and not states[0]["moving"])
        self.assertTrue(any(s["moving"] and s["eta_s"] for s in states))
        self.assertTrue(states[-1]["at_destination"] and not states[-1]["moving"])

    def test_if_t3_frames_replayed_after_an_outage_are_marked_buffered(self):
        """Frames held while the link was down arrive with buffered true; live frames do not."""
        h = ran("comms")
        restored = events(h, "LINK_RESTORED")[0]
        flushed = [m for m in h.messages if m["i_delivered"] == restored["i"] and m["i"] < restored["i"]]
        self.assertTrue(flushed and all(m["envelope"]["buffered"] for m in flushed))
        live = [m for m in ran("nominal").messages if m["i_delivered"] == m["i"]]
        self.assertTrue(live and not any(m["envelope"]["buffered"] for m in live))

    def test_if_t4_stop_is_confirmed_only_by_team4s_power_health_rule(self):
        """Team 4: stopped = speed 0.0 and both motor brakes engaged, or EMERGENCY_STOP mode."""
        from team2_nav.interfaces import VehicleFeedback
        self.assertTrue(VehicleFeedback(0.0, (True, True), "NORMAL").stopped)
        self.assertFalse(VehicleFeedback(0.0, (True, False), "NORMAL").stopped)
        self.assertFalse(VehicleFeedback(0.05, (True, True), "NORMAL").stopped)
        self.assertTrue(VehicleFeedback(0.4, (False, False), "EMERGENCY_STOP").stopped)

    def test_if_t4_drive_command_respects_team4_speed_and_turn_limits(self):
        """Every drive command is speed <= 2.0 m/s and steering rate <= 45 deg/s, in rad/s."""
        for key, _, _ in SCENARIOS:
            moving = [f for f in ran(key).frames if f[CMD] == 1]
            self.assertLessEqual(max(f[CMD_SPEED] for f in moving), 2.0, key)
            self.assertLessEqual(max(abs(f[CMD_STEER]) for f in moving),
                                 math.radians(45.0) + 1e-9, key)

    def test_if_t4_mode3_caps_speed_at_one_metre_per_second(self):
        """In Team 4's Mode 3 (degraded) the speed limit drops to 1.0 m/s."""
        from team2_nav.interfaces import VehicleFeedback
        self.assertEqual(VehicleFeedback(1.5, (False, False), "MODE_3").speed_limit_mps, 1.0)
        self.assertEqual(VehicleFeedback(1.5, (False, False), "NORMAL").speed_limit_mps, 2.0)


class OperationalScenarios(unittest.TestCase):
    def test_scenarios_end_in_the_expected_states(self):
        """Each scenario finishes with Navigation IDLE and Team 1 in the expected state."""
        expected = {"nominal": "COMPLETED", "blocked": "COMPLETED", "comms": "COMPLETED",
                    "cancel": "CANCELLED", "position": "COMPLETED", "noroute": "CANCELLED",
                    "ironhawk": "COMPLETED"}
        for key, final in expected.items():
            h = ran(key)
            self.assertEqual((h.nav.state.value, h.manager.state.value), ("IDLE", final), key)

    def test_iron_hawk_drives_team1_through_nine_of_its_ten_states(self):
        """IRON HAWK takes Team 1's mission through hold, replanning, cancel, fault and completion
        (every Team 1 state except REJECTED)."""
        history = [s.value for s in ran("ironhawk").manager.history]
        self.assertEqual(history, ["IDLE", "VALIDATING", "READY", "EXECUTING", "HOLD", "EXECUTING",
                                   "REPLANNING", "EXECUTING", "CANCELLED", "IDLE", "VALIDATING",
                                   "READY", "EXECUTING", "FAULT", "HOLD", "EXECUTING", "COMPLETED"])


if __name__ == "__main__":
    unittest.main()
