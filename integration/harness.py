"""Integration harness: Team 2 Navigation running against Team 1's real MissionManager.

Team 1's project is imported unmodified. The harness plays the parts Team 1's
own demos play by hand (operator, Team 4 power report, Team 5 delivery) and
carries frames between Navigation and Team 1 over a simulated Team 3 link.
"""
import contextlib
import io

import team2_nav  # noqa: F401  (puts Team 1's folder on the import path)
from mission_manager import Mission, MissionManager
from mission_states import MissionState
from subsystem_simulators import (communications_status, fault_cleared, fault_report,
                                  payload_delivered, power_status)

from team2_nav.behavior import build_navigation
from team2_nav.interfaces import MoveCommand, NavState, StopRequest
from team2_nav.status import team1_message
from team2_nav.trace import listen
from team2_nav.world import SITE

from .stubs import ObstacleSensor, PositionSource, Team3Link, Team4Vehicle, Team5Payload

DT = 0.2    # seconds per control cycle (5 Hz)


class Harness:
    def __init__(self):
        self.nav = build_navigation()
        self.manager = MissionManager()                  # Team 1, unmodified
        self.vehicle = Team4Vehicle(*SITE["start"])
        self.gps, self.sensor, self.link = PositionSource(), ObstacleSensor(), Team3Link()
        self.payload = Team5Payload()
        self.ticks = 0
        self.frames, self.events, self.messages, self.hazards = [], [], [], []
        self.handed_over = set()        # mission IDs already given to Navigation
        self.team1_knows_link_down = False
        self.resume_due = None
        self.violations = 0             # ticks spent inside an obstacle or outside the area
        self.last_command = None
        listen(self.on_nav_event)

    @property
    def t(self):
        return round(self.ticks * DT, 1)

    # ---- recording ---------------------------------------------------------------
    def note(self, actor, kind, text, **data):
        self.events.append({"i": len(self.frames), "t": self.t, "actor": actor,
                            "kind": kind, "text": text, "block": None, "line": None,
                            "data": data})

    def on_nav_event(self, kind, text, data, block, line):
        event = {"i": len(self.frames), "t": self.t, "actor": "TEAM2", "kind": kind,
                 "text": text, "block": block, "line": line, "data": {}}
        if kind == "FRAME":
            frame = data["frame"]
            self.messages.append({"seq": frame["seq"], "i": len(self.frames), "t": self.t,
                                  "routine": frame["routine"], "bytes": frame["bytes"],
                                  "envelope": frame["envelope"], "result": None,
                                  "i_delivered": None})
            if frame["routine"]:
                return
            event["data"] = {"seq": frame["seq"]}
        elif "route" in data:
            route = data["route"]
            keep = max(1, len(route.opened) // 900)
            event["data"] = {"waypoints": [[round(x, 1), round(y, 1)] for x, y in route.waypoints],
                             "length_m": round(route.length_m, 1), "expanded": route.expanded,
                             "plan_ms": round(route.plan_ms, 1), "algorithm": route.algorithm,
                             "opened": [list(c) for c in route.opened[::keep]]}
        elif kind == "MISSION_ACCEPTED":
            event["data"] = {"tasking": vars(data["tasking"]).copy()}
        else:
            event["data"] = {k: v for k, v in data.items()
                             if isinstance(v, (int, float, str, bool, list, tuple))}
        self.events.append(event)

    # ---- Team 1 calls (every one goes through here so it is recorded) -------------
    def team1(self, label, call, *args, actor="TEAM1", kind="T1_CALL"):
        """Run one call on Team 1's MissionManager and record what it did."""
        before = len(self.manager.history)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = call(*args)
        except ValueError as error:
            self.note(actor, "T1_REFUSED", f"{label}  Team 1 refused: {error}.", call=label)
            return error
        changes = [s.value for s in self.manager.history[before:]]
        self.note(actor, kind, label + ("  Team 1 state: " + " then ".join(changes)
                                        if changes else ""), call=label, states=changes)
        return result

    def operator_mission(self, mission_id, destination, payload_lb):
        mission = Mission(mission_id, destination, payload_lb)
        self.payload.new_mission()       # Team 5 secures the payload for the new assignment
        self.team1(f"receive_mission(Mission('{mission_id}', '{destination}', {payload_lb} lb))",
                   self.manager.receive_mission, mission, actor="OPERATOR")

    def team1_start(self):
        self.team1("start()", self.manager.start, actor="OPERATOR")

    def team1_cancel(self):
        self.team1("cancel()", self.manager.cancel, actor="OPERATOR")

    def team1_reset(self):
        self.team1("reset()", self.manager.reset, actor="OPERATOR")

    def operator_resume(self):
        self.team1("resume()", self.manager.resume, actor="OPERATOR")

    def team1_evaluate_reroute(self):
        self.team1("evaluate_reroute(reserve_miles=2.0)", self.manager.evaluate_reroute)

    def team1_recover(self):
        self.team1("recover_from_fault()", self.manager.recover_from_fault, actor="OPERATOR")

    def subsystem(self, actor, label, message):
        return self.team1(f"receive_subsystem_message({label})",
                          self.manager.receive_subsystem_message, message, actor=actor)

    def mission_id(self):
        return self.manager.mission.mission_id

    def team4_power(self, range_miles):
        self.subsystem("TEAM4", f"POWER_STATUS remaining_range_miles={range_miles}",
                       power_status(self.mission_id(), range_miles))

    def team4_fault(self, code, severity):
        self.subsystem("TEAM4", f"FAULT_REPORT {code} {severity}",
                       fault_report(self.mission_id(), "TEAM4", code, severity))

    def team4_fault_cleared(self, code):
        self.subsystem("TEAM4", f"FAULT_CLEARED {code}",
                       fault_cleared(self.mission_id(), "TEAM4", code))

    def team5_delivered(self):
        self.subsystem("TEAM5", "PAYLOAD_STATUS delivered=True",
                       payload_delivered(self.mission_id()))
        self.team1("complete_from_evidence()", self.manager.complete_from_evidence)

    # ---- things that happen in the world --------------------------------------------
    def world_hazard(self, key):
        name, shape = SITE["hazards"][key]
        self.sensor.unseen.append((name, shape))
        self.hazards.append({"name": name, "shape": shape, "i": len(self.frames), "known": False})
        self.note("WORLD", "HAZARD", f"{name}. Navigation does not know yet.")

    def prior_report(self, key):
        name, shape = SITE["hazards"][key]
        self.nav.grid.add_obstacle(name, shape)
        self.hazards.append({"name": name, "shape": shape, "i": 0, "known": True})
        self.note("WORLD", "HAZARD", f"{name}: already on the prior map.")

    def link_set(self, physical):
        self.link.physical = physical
        self.note("TEAM3", "LINK", {"GOOD": "Link restored.", "DEGRADED": "Link degraded: "
                  "dropouts of about 1.4 s.", "DOWN": "Link down: no connection."}[physical],
                  physical=physical)

    def payload_set(self, secured):
        self.payload.secured = secured
        self.note("TEAM5", "PAYLOAD", "Payload secured: departure permitted." if secured
                  else "Payload not secured: departure not permitted.")

    def gps_set(self, sigma):
        self.gps.target = sigma
        self.note("WORLD", "GPS", f"Position source error heading to {sigma} m.")

    # ---- one control cycle ------------------------------------------------------------
    def tick(self):
        self.ticks += 1
        self.link.tick(DT)
        status = self.link.status()
        manager = self.manager

        # Team 3 tells Team 1 about the link, using Team 1's own simulator message.
        if manager.mission and manager.state in (MissionState.EXECUTING, MissionState.REPLANNING,
                                                 MissionState.HOLD, MissionState.FAULT):
            if status.quality == "LOST" and not self.team1_knows_link_down:
                self.team1_knows_link_down = True
                self.subsystem("TEAM3", "COMMS_STATUS connected=False",
                               communications_status(self.mission_id(), False))
            elif self.link.contact and self.team1_knows_link_down:
                self.team1_knows_link_down = False
                self.subsystem("TEAM3", "COMMS_STATUS connected=True",
                               communications_status(self.mission_id(), True))
                self.resume_due = self.t + 1.0
        # DEF-01 workaround: Team 1 stays in HOLD after the link returns, but the
        # Team 3 agreement says resume is automatic. Until Team 1 changes its
        # policy, the harness issues the resume() an operator would.
        if self.resume_due is not None and self.t >= self.resume_due:
            self.resume_due = None
            if manager.state is MissionState.HOLD and not manager.active_faults:
                self.team1("resume()  [DEF-01 workaround: automatic resume after link restore]",
                           manager.resume)

        # Uplink (Team 1 to Navigation), only when the link can carry it.
        if self.link.contact:
            mission = manager.mission
            if (mission and mission.mission_id not in self.handed_over
                    and manager.state not in (MissionState.IDLE, MissionState.VALIDATING,
                                              MissionState.REJECTED)):
                self.handed_over.add(mission.mission_id)
                self.nav.missions.receive(mission)
            self.nav.missions.authorize(manager.state.value)

        fix = self.gps.fix(self.vehicle, DT)
        feedback = self.vehicle.feedback()
        seen = self.sensor.scan(fix.x, fix.y)
        for name, _ in seen:
            for hazard in self.hazards:
                if hazard["name"] == name:
                    hazard["known_i"] = len(self.frames)
        command = self.nav.step(self.t, fix, feedback, status, seen,
                                self.payload.interlock(self.vehicle))
        self.vehicle.apply(command, DT)

        # Downlink (Navigation to Team 1): Team 3 takes whatever is in the outbox.
        if self.link.contact:
            for frame in self.nav.reporter.take():
                self.deliver(frame)

        cell = self.nav.grid.cell(self.vehicle.x, self.vehicle.y)
        if self.nav.grid.hard[cell[1]][cell[0]]:
            self.violations += 1
        progress = self.nav.follower.progress
        self.frames.append([
            round(self.vehicle.x, 2), round(self.vehicle.y, 2), round(self.vehicle.heading, 1),
            round(self.vehicle.speed, 2), self.nav.state.value, manager.state.value,
            status.quality, fix.sigma_m, len(self.nav.reporter.outbox),
            1 if isinstance(command, MoveCommand) else 2 if isinstance(command, StopRequest) else 0,
            command.speed_mps if isinstance(command, MoveCommand) else 0,
            command.steering_rate_rps if isinstance(command, MoveCommand) else 0,
            command.reason if isinstance(command, StopRequest) else "",
            status.silent_s, 1 if feedback.stopped else 0,
            round(progress.done_m, 1) if progress else 0,
            round(progress.remaining_m, 1) if progress else 0])

    def deliver(self, frame):
        """Team 3 carries one frame to its receivers. Team 1 checks what it gets."""
        envelope = frame["envelope"]
        if "team1.integration" not in envelope["dst"]:       # Team 5 stand-in: delivered
            record = next(m for m in self.messages if m["envelope"]["msg_id"] == envelope["msg_id"])
            record.update(result="DELIVERED", i_delivered=len(self.frames), bytes=frame["bytes"])
            return
        # Team 1's code still takes only SubsystemMessage, so the Team 3 stand-in converts.
        result = self.team1(f"Team 3 delivered {envelope['type']} to Team 1.",
                            self.manager.receive_subsystem_message,
                            team1_message(envelope), actor="TEAM3", kind="DELIVERED")
        record = next(m for m in self.messages
                      if m["envelope"]["msg_id"] == envelope["msg_id"])
        record["bytes"] = frame["bytes"]
        record["result"] = f"REFUSED: {result}" if isinstance(result, ValueError) else str(result)
        record["i_delivered"] = len(self.frames)
        self.events[-1]["data"]["seq"] = frame["seq"]
        if frame["routine"] and not isinstance(result, ValueError) and not self.events[-1]["data"].get("states"):
            self.events.pop()            # routine status deliveries would flood the log

    # ---- running a script ----------------------------------------------------------------
    def after(self, seconds):
        deadline = self.t + seconds
        return lambda: self.t >= deadline

    def when(self, condition):
        return condition

    def arrival_accepted(self):
        return self.manager.navigation_arrived

    def deliver_payload(self):
        yield self.after(3)
        self.team5_delivered()
        yield self.after(3)

    def run(self, script, limit_s=1500):
        steps = script(self)
        waiting = next(steps, None)
        while waiting is not None:
            if self.t > limit_s:
                raise TimeoutError(f"{script.__name__} did not finish in {limit_s} s")
            if waiting():
                waiting = next(steps, None)
            else:
                self.tick()
        listen(None)
        waiting_frames = {f["envelope"]["msg_id"] for f in self.nav.reporter.outbox}
        for record in self.messages:     # routine statuses replaced by a newer one never flew
            if record["result"] is None:
                record["result"] = ("QUEUED" if record["envelope"]["msg_id"] in waiting_frames
                                    else "SUPERSEDED")
        return self


NAVIGATING = NavState.NAVIGATING
