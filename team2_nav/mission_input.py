"""Mission-input handler (software part 1): F1 receive mission, F2 check authorization.

Team 1's code has no message addressed to Team 2 yet. Until it does, this
handler reads the two things Team 1 does expose: its Mission object and its
MissionState. A change of Team 1 state becomes one command for the behavior
controller.
"""
from .interfaces import NavTasking
from .trace import block, emit
from .world import SITE, site_latlon

# (state we last saw, state now) -> command for the behavior controller
ON_EXECUTING = {"READY": "START", "REPLANNING": "REROUTE_APPROVED", "HOLD": "RESUME"}
ON_OTHER = {"HOLD": "HOLD", "FAULT": "HOLD", "CANCELLED": "CANCEL",
            "COMPLETED": "CLOSE", "REJECTED": "CLOSE", "IDLE": "CLOSE"}


class MissionInputHandler:
    def __init__(self, geo, grid, reporter):
        self.geo, self.grid, self.reporter = geo, grid, reporter
        self.tasking = None
        self.team1_state = "IDLE"
        self.live = False           # Team 1 has started this mission at least once
        self.rejected = None        # (mission ID, reason) of a mission we refused
        self.commands = []          # for the behavior controller, oldest first

    @property
    def authorized(self):
        """NAV-004: no planning and no movement unless Team 1 is EXECUTING this mission."""
        return self.tasking is not None and self.team1_state == "EXECUTING"

    @block("F1", reqs="NAV-001 NAV-002 NAV-003 NAV-010", part="Mission-input handler",
           iface="IF-T1", added=4,
           improved={5: "reads Team 1's real Mission object; its destination name is "
                        "resolved to latitude and longitude through the site table"})
    def receive(self, mission, priority="ROUTINE"):
        """Accept or reject a mission from Team 1. A rejected mission never moves the vehicle."""
        if self.tasking and self.tasking.mission_id == mission.mission_id:
            return self.tasking
        where = site_latlon(mission.destination)
        problem = None
        if not str(mission.mission_id).strip():
            problem = "mission ID missing"
        elif where is None:
            problem = f"unknown destination '{mission.destination}'"
        elif not self.grid.inside_area(*self.geo.to_local(*where)):
            problem = "destination outside the allowed operating area"
        if problem:
            self.rejected = (mission.mission_id or "UNKNOWN", problem)
            self.report_rejection()
            emit("MISSION_REJECTED", f"Mission {mission.mission_id} rejected: {problem}.")
            return None
        self.rejected = None
        self.tasking = NavTasking(mission.mission_id, mission.destination, where[0],
                                  where[1], priority, SITE["name"])
        self.reporter.mission_id = mission.mission_id     # NAV-002: tag every output
        emit("MISSION_ACCEPTED",
             f"Mission {mission.mission_id} accepted: {mission.destination} at "
             f"{where[0]:.5f}, {where[1]:.5f}. Waiting for Team 1 authorization.",
             tasking=self.tasking)
        return self.tasking

    @block("F2", reqs="NAV-004 NAV-005 NAV-023 NAV-024", part="Mission-input handler",
           iface="IF-T1", added=4,
           improved={5: "authorization is Team 1's MissionState; each state change "
                        "becomes one command (start, hold, resume, reroute approved, cancel)"})
    def authorize(self, team1_state):
        """Team 1's mission state is the only authority over movement."""
        before, self.team1_state = self.team1_state, team1_state
        if team1_state == before:
            return None
        if team1_state == "EXECUTING":
            self.live = self.tasking is not None
            if self.tasking is None and self.rejected:
                self.report_rejection()      # Team 1 started a mission we refused: say so again
                return None
            command = ON_EXECUTING.get(before, "START")
        else:
            command = ON_OTHER.get(team1_state)
        if command:
            self.commands.append(command)
            emit("TEAM1_COMMAND", f"Team 1 went {before} to {team1_state}: "
                                  f"command {command}.", command=command)
        return command

    @block("F1", reqs="NAV-024", part="Mission-input handler", iface="IF-T1", added=5)
    def update(self, mission):
        """A new destination for the mission we hold. Proposed: Team 1 cannot send this yet."""
        where = site_latlon(mission.destination)
        if (not self.authorized or mission.mission_id != self.tasking.mission_id
                or where is None or not self.grid.inside_area(*self.geo.to_local(*where))):
            emit("UPDATE_IGNORED", "Mission update ignored: not authorized or not valid.")
            return None
        self.tasking = NavTasking(mission.mission_id, mission.destination, where[0],
                                  where[1], self.tasking.priority, SITE["name"])
        self.commands.append("UPDATE")
        emit("MISSION_UPDATED", f"Destination changed to {mission.destination}.")
        return self.tasking

    def report_rejection(self):
        """Team 1 only listens once a mission is started, so this may be sent twice."""
        self.reporter.mission_id = self.rejected[0]
        self.reporter.send("FAULT_REPORT", {"fault_code": "MISSION_REJECTED",
                                            "severity": "WARNING", "reason": self.rejected[1]})
        self.reporter.mission_id = None

    def close(self):
        """The mission is over for Navigation; wait for the next one."""
        self.tasking = None
        self.live = False
        self.reporter.mission_id = None
