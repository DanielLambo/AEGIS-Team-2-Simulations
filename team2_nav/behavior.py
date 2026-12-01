"""Behavior controller (software part 2).

Owns the operating state and decides the response to every event:
blocked route, no valid route, cancellation, mission update, lost link and
unreliable position (NAV-021 to NAV-026). It never moves the vehicle unless
Team 1 is EXECUTING the mission, the link is up and the position is trusted.
"""
import math

from .config import ARRIVAL_TOL_M, LINK_LOSS_S, POS_SIGMA_MAX_M, STOP_CONFIRM_TIMEOUT_S
from .interfaces import NavState, StopRequest, TRANSITIONS
from .planner import plan_route
from .status import miles
from .world import SITE
from .trace import block, emit

S = NavState


class BehaviorController:
    def __init__(self, geo, grid, missions, follower, reporter):
        self.geo, self.grid = geo, grid
        self.missions, self.follower, self.reporter = missions, follower, reporter
        self.state = S.IDLE
        self.now = 0.0
        self.link_ok = True
        self.link_lost_at = None
        self.position_ok = True
        self.position_fault_sent = False
        self.stop_reason = None      # why we asked Team 4 to stop
        self.stop_asked_at = None
        self.stop_fault = False
        self.detour = None           # route proposed to Team 1, not yet approved
        self.gave_up_on = None       # mission already reported as having no valid route
        self.held_for_payload = None  # mission whose departure Team 5 is holding (reported once)
        self.fix = self.feedback = None   # this cycle's inputs, for Team 5's nav.state
        self.blocked_at = None            # where the route was found blocked

    # ---- the control cycle ---------------------------------------------------
    @block("F5", reqs="NAV-004 NAV-021 NAV-023 NAV-025 NAV-026", part="Behavior controller",
           iface="IF-T1 IF-T3 IF-T4", added=4,
           improved={5: "one cycle now reads Team 3 link status and Team 1 commands "
                        "before deciding, so a stop always wins over movement"})
    def step(self, now, fix, feedback, link, detections=(), interlock=None):
        """One 5 Hz cycle: read every input, decide, return the command for Team 4."""
        self.now = self.reporter.clock = now
        self.fix, self.feedback = fix, feedback
        self.watch_link(link)                          # IF-T3
        self.watch_position(fix)                       # position source
        for command in self.missions.commands:         # IF-T1
            self.on_command(command, fix)
        self.missions.commands.clear()

        if self.state is S.IDLE:
            mission = self.missions.tasking
            if (self.missions.authorized and self.clear_to_move()
                    and mission.mission_id != self.gave_up_on
                    and self.departure_permitted(interlock)):
                self.on_authorized(fix)
        elif self.state is S.NAVIGATING:
            seen = self.follower.monitor(fix, self.grid, detections)
            if seen.boundary_warning:                  # NAV-014
                self.reporter.send("NAV_STATUS", {"status": "NAVIGATING",
                                                  "event": "BOUNDARY_WARNING",
                                                  "boundary_m": round(seen.boundary_m, 1)})
            if self.follower.arrived(fix):
                self.on_arrival(fix)
            elif seen.blocked or seen.off_route:
                self.on_route_blocked(seen)
        elif self.state is S.REPLANNING:
            if feedback.stopped and self.detour is None:
                self.propose_detour(fix)
        elif self.state is S.STOPPING:
            if feedback.stopped:
                self.on_stop_confirmed()
            elif not self.stop_fault and now - self.stop_asked_at > STOP_CONFIRM_TIMEOUT_S:
                self.on_stop_timeout()
        elif self.state is S.STOPPED:
            if self.stop_reason == "CANCELLED":
                self.on_cancel_complete()
            elif self.clear_to_move() and self.stop_reason != "NO_VALID_ROUTE":
                self.on_resume(fix)
        elif self.state is S.ARRIVED:
            if feedback.stopped:
                self.on_arrival_confirmed(fix)

        if self.state is not S.NAVIGATING:             # obstacle reports still update the map
            for name, shape in detections:
                self.grid.add_obstacle(name, shape)
        if self.missions.live:                         # NAV-017: 1 Hz while the mission is active
            self.reporter.heartbeat(now, self.state, fix, self.follower.progress, link,
                                    self.team5_state(fix, feedback))
        if self.state is S.NAVIGATING:
            return self.follower.guide(fix, feedback.speed_limit_mps)   # IF-T4 drive command
        if self.state is S.IDLE:
            return None
        return StopRequest(self.stop_reason or self.state.value)   # IF-T4 stop request

    def clear_to_move(self):
        return self.missions.authorized and self.link_ok and self.position_ok

    def watch_link(self, link):
        if link.silent_s >= LINK_LOSS_S and self.link_ok:
            self.on_link_lost(link)
        elif link.silent_s < LINK_LOSS_S and not self.link_ok:
            self.on_link_restored()

    def watch_position(self, fix):
        if fix.sigma_m > POS_SIGMA_MAX_M and self.position_ok:
            self.on_position_unreliable(fix)
        elif fix.sigma_m <= POS_SIGMA_MAX_M and not self.position_ok:
            self.on_position_reliable(fix)

    def on_command(self, command, fix):
        if command == "CANCEL":
            self.on_cancel()
        elif command == "HOLD":
            self.on_hold()
        elif command == "REROUTE_APPROVED":
            self.on_reroute_approved()
        elif command == "UPDATE":
            self.on_update(fix)
        elif command == "RESUME" and self.stop_reason == "NO_VALID_ROUTE":
            self.stop_reason = "RETRY"

    # ---- helpers shared by the handlers ---------------------------------------
    def go(self, new_state, why):
        number = TRANSITIONS[(self.state, new_state)]   # KeyError means an illegal transition
        emit("STATE", f"{self.state.value} to {new_state.value}: {why}",
             transition=number, state=new_state.value)
        self.state = new_state

    def request_stop(self, reason):
        """Ask Team 4 to stop. We report STOPPING now and STOPPED only when they confirm."""
        self.stop_reason, self.stop_asked_at, self.stop_fault = reason, self.now, False
        self.detour = None
        self.go(S.STOPPING, f"stop requested ({reason}).")
        self.reporter.send("NAV_STATUS", {"status": "STOPPING", "event": "STOP_REQUESTED",
                                          "reason": reason})

    def plan(self, fix):
        mission = self.missions.tasking
        goal = self.geo.to_local(mission.dest_lat, mission.dest_lon)   # lat/lon in, metres inside
        return plan_route(self.grid, (fix.x, fix.y), goal)

    def start_route(self, route):
        self.follower.set_route(route)
        emit("ROUTE_ACTIVE", "Route handed to the follower.", route=route)

    def plan_and_go(self, fix):
        route = self.plan(fix)
        if route is None:
            self.gave_up_on = self.missions.tasking.mission_id
            self.report_no_route()
            self.go(S.IDLE, "no valid route; reported to Team 1.")
            return
        self.start_route(route)
        self.go(S.NAVIGATING, "permitted route found, movement begins.")
        self.reporter.send("REROUTE_ESTIMATE", {
            "estimated_distance_miles": max(0.001, miles(route.length_m)),
            "basis": "remaining travel on the planned route"})

    def report_no_route(self):
        self.reporter.send("FAULT_REPORT", {
            "fault_code": "NO_VALID_ROUTE", "severity": "WARNING",
            "destination": self.missions.tasking.destination})

    # ---- IF-T5: Team 5's nav.state (their contract, interface I6) --------------
    def latlon(self, x, y):
        lat, lon = self.geo.to_latlon(x, y)
        return {"lat": lat, "lon": lon}

    @block("F5", reqs="NAV-018", part="Behavior controller", iface="IF-T5", added=6)
    def team5_state(self, fix, feedback):
        """Exactly the nine nav.state fields Team 5's schema requires, nothing else."""
        moving = feedback.actual_speed_mps > 0.0
        progress, route, tasking = self.follower.progress, self.follower.route, self.missions.tasking
        done = progress.done_m if progress else 0.0
        left = progress.remaining_m if progress else 0.0
        here = (fix.x, fix.y)
        goal = self.geo.to_local(tasking.dest_lat, tasking.dest_lon) if tasking else None
        if not self.position_ok or self.stop_fault:
            health = "FAULT"
        elif not self.link_ok or self.state in (S.REPLANNING, S.STOPPING, S.STOPPED):
            health = "WARN"
        else:
            health = "OK"
        return {
            "moving": moving,
            "speed_mps": round(feedback.actual_speed_mps, 2),
            "position": self.latlon(*here),
            "at_destination": bool(goal) and not moving and math.dist(here, goal) <= ARRIVAL_TOL_M,
            "at_origin": not moving and math.dist(here, SITE["start"][:2]) <= ARRIVAL_TOL_M,
            "eta_s": (round(left / feedback.speed_limit_mps, 1)
                      if self.state is S.NAVIGATING and progress else None),
            "progress_pct": min(100.0, round(100.0 * done / (done + left), 1)) if done + left else 0.0,
            "route": [self.latlon(*p) for p in route.waypoints] if route else [],
            "health": health,
        }

    # ---- NAV-027 departure interlock (Team 5) -----------------------------------
    @block("F2", reqs="NAV-027", part="Behavior controller", iface="IF-T5", added=6)
    def departure_permitted(self, interlock):
        """Team 5 must permit departure. Checked only before leaving, never while moving.

        No interlock message counts as not permitted: the vehicle must never leave
        with an unsecured payload.
        """
        if interlock is not None and interlock.departure_permitted:
            return True
        mission_id = self.missions.tasking.mission_id
        if self.held_for_payload != mission_id:
            self.held_for_payload = mission_id
            reason = (interlock.reason if interlock else None) or "no payload interlock received"
            self.reporter.send("NAV_STATUS", {"status": "IDLE", "event": "DEPARTURE_HELD",
                                              "reason": reason})
            emit("DEPARTURE_HELD", f"Authorized, but Team 5 does not permit departure: {reason}.")
        return False

    # ---- F2 to F3: start of a mission -----------------------------------------
    @block("F2", reqs="NAV-004 NAV-006 NAV-008 NAV-011", part="Behavior controller",
           iface="IF-T1", added=4)
    def on_authorized(self, fix):
        """Team 1 is EXECUTING this mission: plan, then move."""
        self.go(S.PLANNING, "Team 1 is EXECUTING; mission authorized.")
        self.plan_and_go(fix)

    # ---- NAV-021 blocked route -------------------------------------------------
    @block("F5", reqs="NAV-021", part="Behavior controller", iface="IF-T4", added=4,
           improved={5: "stops first, then plans the detour from where the vehicle "
                        "actually came to rest"})
    def on_route_blocked(self, seen):
        """The route ahead is no longer drivable: stop and say we are replanning."""
        cause = "off the planned route" if seen.off_route else "obstacle on the route ahead"
        self.blocked_at = self.latlon(self.fix.x, self.fix.y)
        self.detour = None
        self.go(S.REPLANNING, f"{cause}; stop requested.")
        self.reporter.send("NAV_STATUS", {"status": "REPLANNING", "event": "ROUTE_BLOCKED",
                                          "reason": cause})

    @block("F3", reqs="NAV-021 NAV-022", part="Behavior controller", iface="IF-T1", added=4,
           improved={5: "the detour is a proposal: Team 1 checks it against Team 4's "
                        "remaining range before we move"})
    def propose_detour(self, fix):
        """Stopped. Plan a new permitted route and offer it to Team 1."""
        route = self.plan(fix)
        if route is None:
            self.report_no_route()
            self.request_stop("NO_VALID_ROUTE")        # wait for Team 1: cancel, update or retry
            return
        self.detour = route
        self.reporter.send("ROUTE_BLOCKED", {
            "reason": "obstacle", "estimated_distance_miles": max(0.001, miles(route.length_m)),
            "basis": "remaining travel on the detour"})
        self.reporter.send_team5("nav.route_blocked", {
            "reason": "obstacle", "blocked_at": self.blocked_at or self.latlon(fix.x, fix.y),
            "new_route": [self.latlon(*p) for p in route.waypoints],
            "new_eta_s": round(route.length_m / self.feedback.speed_limit_mps, 1)})
        emit("DETOUR_PROPOSED", f"Detour of {route.length_m:.0f} m sent to Team 1. "
                                f"Holding until Team 1 approves it.")

    @block("F3", reqs="NAV-021", part="Behavior controller", iface="IF-T1", added=5)
    def on_reroute_approved(self):
        """Team 1 went REPLANNING to EXECUTING: the detour is approved."""
        if self.state is S.REPLANNING and self.detour is not None:
            self.start_route(self.detour)
            self.detour = None
            self.go(S.NAVIGATING, "Team 1 approved the detour.")

    # ---- NAV-023 cancellation and stop confirmation -----------------------------
    @block("F4", reqs="NAV-023", part="Behavior controller", iface="IF-T1 IF-T4", added=4)
    def on_cancel(self):
        """Team 1 cancelled: stop safely, then close the mission."""
        emit("CANCEL", "Team 1 cancelled the mission.")
        if self.state in (S.NAVIGATING, S.REPLANNING):
            self.request_stop("CANCELLED")
        elif self.state in (S.STOPPING, S.STOPPED):
            self.stop_reason = "CANCELLED"
        else:
            self.missions.close()

    @block("F4", reqs="NAV-004", part="Behavior controller", iface="IF-T1 IF-T4", added=5)
    def on_hold(self):
        """Team 1 left EXECUTING (HOLD or FAULT). No authorization, no movement."""
        if self.state in (S.NAVIGATING, S.REPLANNING):
            self.request_stop("TEAM1_HOLD")

    @block("F4", reqs="NAV-023", part="Behavior controller", iface="IF-T4", added=4)
    def on_stop_confirmed(self):
        """A stop request is not a stop. Only Team 4's feedback lets us report STOPPED."""
        took = self.now - self.stop_asked_at
        self.go(S.STOPPED, f"Team 4 confirms the vehicle is stationary, {took:.1f} s "
                           f"after the request.")
        self.reporter.send("NAV_STATUS", {"status": "STOPPED", "event": "STOP_CONFIRMED",
                                          "reason": self.stop_reason})

    @block("F4", reqs="NAV-023", part="Behavior controller", iface="IF-T1 IF-T4", added=4)
    def on_stop_timeout(self):
        """No confirmation in time: report a stop fault instead of claiming we stopped."""
        self.stop_fault = True
        self.reporter.send("FAULT_REPORT", {"fault_code": "STOP_NOT_CONFIRMED",
                                            "severity": "CRITICAL"})
        emit("STOP_FAULT", f"No stop confirmation from Team 4 within "
                           f"{STOP_CONFIRM_TIMEOUT_S:.0f} s. Stop fault reported.")

    @block("F4", reqs="NAV-023", part="Behavior controller", added=4)
    def on_cancel_complete(self):
        self.go(S.IDLE, "cancellation complete; mission closed.")
        self.follower.route = self.follower.progress = None
        self.missions.close()
        emit("ROUTE_CLEARED", "Route discarded.")

    # ---- NAV-025 lost communication ----------------------------------------------
    @block("F5", reqs="NAV-025", part="Behavior controller", iface="IF-T3 IF-T4", added=4,
           improved={5: "Team 3 agreement of 29 Nov: 3 s of silence is a lost link and "
                        "the vehicle makes a controlled safe stop (was 10 s, keep "
                        "driving, stop after 60 s)"})
    def on_link_lost(self, link):
        """Team 3 reports no contact for the agreed limit: controlled safe stop."""
        self.link_ok = False
        self.link_lost_at = self.now - link.silent_s
        emit("LINK_LOST", f"No contact for {link.silent_s:.1f} s "
                          f"(limit {LINK_LOSS_S:.0f} s). Link is lost.")
        if self.state in (S.NAVIGATING, S.REPLANNING):
            self.request_stop("LINK_LOST")

    @block("F5", reqs="NAV-025", part="Behavior controller", iface="IF-T1 IF-T3", added=4,
           improved={5: "resume is automatic when the link returns; no operator action "
                        "(Team 3 agreement of 29 Nov)"})
    def on_link_restored(self):
        """Link is back: report the loss to Team 1. Resuming needs no operator."""
        self.link_ok = True
        lost_for = self.now - self.link_lost_at
        if self.missions.tasking:
            self.reporter.send("NAV_STATUS", {"status": self.state.value,
                                              "event": "LINK_RESTORED",
                                              "link_lost_s": round(lost_for, 1)})
        emit("LINK_RESTORED", f"Link restored after {lost_for:.1f} s. Loss reported; "
                              f"will resume as soon as Team 1 shows EXECUTING.")

    @block("F3", reqs="NAV-025 NAV-026", part="Behavior controller", added=4,
           improved={5: "always replans from the stopped position instead of reusing "
                        "the old route"})
    def on_resume(self, fix):
        """Authorized, link up, position trusted: plan from here and move again."""
        self.go(S.PLANNING, f"cleared to move again after {self.stop_reason}.")
        self.stop_reason = None
        self.plan_and_go(fix)

    # ---- NAV-026 unreliable position ----------------------------------------------
    @block("F5", reqs="NAV-026", part="Behavior controller", iface="IF-T1 IF-T5", added=4,
           improved={3: "limit set to 2.5 m, half the arrival tolerance"})
    def on_position_unreliable(self, fix):
        """We no longer know where we are well enough to drive."""
        self.position_ok = False
        emit("POSITION_UNRELIABLE", f"Position error {fix.sigma_m:.1f} m exceeds "
                                    f"{POS_SIGMA_MAX_M} m.")
        if self.missions.tasking:
            self.position_fault_sent = True
            self.reporter.send("FAULT_REPORT", {"fault_code": "POSITION_UNRELIABLE",
                                                "severity": "WARNING",
                                                "sigma_m": round(fix.sigma_m, 1)})
        if self.state in (S.NAVIGATING, S.REPLANNING):
            self.request_stop("POSITION_UNRELIABLE")

    @block("F5", reqs="NAV-026", part="Behavior controller", iface="IF-T1", added=4)
    def on_position_reliable(self, fix):
        """Position is trusted again. Clear our fault; Team 1 decides when to resume."""
        self.position_ok = True
        if self.position_fault_sent and self.missions.tasking:
            self.reporter.send("FAULT_CLEARED", {"fault_code": "POSITION_UNRELIABLE"})
        self.position_fault_sent = False
        emit("POSITION_RELIABLE", f"Position error back to {fix.sigma_m:.1f} m. "
                                  f"Fault cleared with Team 1.")

    # ---- NAV-024 mission update -----------------------------------------------------
    @block("F3", reqs="NAV-024", part="Behavior controller", iface="IF-T1", added=5)
    def on_update(self, fix):
        """Team 1 changed the destination while we were moving: replan against it."""
        if self.state is not S.NAVIGATING:
            return
        self.go(S.REPLANNING, "Team 1 updated the mission.")
        route = self.plan(fix)
        if route is None:
            self.report_no_route()
            self.request_stop("NO_VALID_ROUTE")
            return
        self.start_route(route)
        self.go(S.NAVIGATING, "new permitted route to the updated destination.")
        self.reporter.send("REROUTE_ESTIMATE", {
            "estimated_distance_miles": max(0.001, miles(route.length_m)),
            "basis": "remaining travel on the planned route"})

    # ---- F6 arrival --------------------------------------------------------------------
    @block("F6", reqs="NAV-019", part="Behavior controller", iface="IF-T4", added=4)
    def on_arrival(self, fix):
        """Inside the arrival tolerance: ask Team 4 to stop."""
        gap = math.dist((fix.x, fix.y), self.follower.route.waypoints[-1])
        self.go(S.ARRIVED, f"{gap:.1f} m from {self.missions.tasking.destination} "
                           f"(tolerance {ARRIVAL_TOL_M:.0f} m); stop requested.")

    @block("F6", reqs="NAV-002 NAV-020", part="Behavior controller", iface="IF-T1", added=4,
           improved={5: "completion is reported only after Team 4 confirms the stop "
                        "inside the tolerance"})
    def on_arrival_confirmed(self, fix):
        """Stopped at the destination: report navigation completion. Team 1 owns the mission."""
        lat, lon = self.geo.to_latlon(fix.x, fix.y)
        miss = math.dist((fix.x, fix.y), self.follower.route.waypoints[-1])
        self.reporter.send("ARRIVAL", {"arrived": True, "lat": lat, "lon": lon,
                                       "miss_m": round(miss, 1)})
        self.reporter.send_team5("nav.state", self.team5_state(fix, self.feedback))
        self.go(S.IDLE, "navigation completion reported; Team 1 decides mission completion.")
        self.follower.route = self.follower.progress = None
        self.missions.close()
        emit("ROUTE_CLEARED", "Route discarded.")


def build_navigation():
    """Wire the five software parts together around one map."""
    from .follower import RouteFollower
    from .mission_input import MissionInputHandler
    from .status import StatusReporter
    from .world import build_site

    geo, grid = build_site()
    reporter = StatusReporter(geo)
    missions = MissionInputHandler(geo, grid, reporter)
    return BehaviorController(geo, grid, missions, RouteFollower(), reporter)
