"""Status reporting (software part 5).

Every report is built with Team 1's own SubsystemMessage class and passed
through Team 1's own validate() before it is queued. Team 3 then takes whole
frames from the outbox; Navigation never talks to the radio directly.
"""
import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from subsystem_messages import SubsystemMessage   # Team 1's contract, unmodified

from .config import M_PER_MILE, STATUS_PERIOD_S
from .trace import block, emit


class StatusReporter:
    def __init__(self, geo):
        self.geo = geo
        self.mission_id = None
        self.outbox = []                 # frames waiting for Team 3 to take
        self.sent = 0
        self.clock = 0.0
        self.epoch = datetime.now(timezone.utc)
        self.last_status = -1e9

    @block("F5", reqs="NAV-002 NAV-017 NAV-020", part="Status reporting",
           iface="IF-T1 IF-T3", added=4,
           improved={5: "uses Team 1's SubsystemMessage and validate(); holds frames "
                        "while the link is down and keeps only the newest routine status"})
    def send(self, kind, payload, routine=False):
        """Build one Team 1 message and queue it as a frame for Team 3 to carry."""
        self.sent += 1
        message = SubsystemMessage(
            mission_id=self.mission_id, source="TEAM2", message_type=kind,
            payload=payload, message_id=f"T2-{self.mission_id}-{self.sent:04d}",
            timestamp=(self.epoch + timedelta(seconds=self.clock)).isoformat())
        message.validate()               # Team 1's check: raises if we break their contract
        envelope = asdict(message)
        if routine:                      # a stale routine status is not worth air time
            self.outbox = [f for f in self.outbox if not f["routine"]]
        frame = {"seq": self.sent, "routine": routine, "envelope": envelope,
                 "bytes": len(json.dumps(envelope, separators=(",", ":")))}
        self.outbox.append(frame)
        emit("FRAME", f"{kind} queued for Team 3 ({frame['bytes']} bytes).", frame=frame)
        return frame

    @block("F5", reqs="NAV-017 NAV-018", part="Status reporting", iface="IF-T1 IF-T5",
           added=4)
    def heartbeat(self, now, state, fix, progress, link):
        """Once a second while a mission is active: where we are and what we are doing."""
        self.clock = now
        if self.mission_id is None or now - self.last_status < STATUS_PERIOD_S - 1e-6:
            return None
        self.last_status = now
        return self.send("NAV_STATUS", self.snapshot(state, fix, progress, link),
                         routine=True)

    def snapshot(self, state, fix, progress, link):
        """The same facts go to Team 1 and, through them, to the Team 5 operator view."""
        lat, lon = self.geo.to_latlon(fix.x, fix.y)
        done = progress.done_m if progress else 0.0
        left = progress.remaining_m if progress else 0.0
        return {"status": state.value, "lat": lat, "lon": lon,
                "progress_pct": round(100.0 * done / (done + left), 1) if done + left else 0.0,
                "remaining_miles": round(left / M_PER_MILE, 3),
                "link": link.quality}

    def take(self):
        """Team 3 calls this when the link can carry traffic."""
        frames, self.outbox = self.outbox, []
        return frames


def miles(metres):
    return round(metres / M_PER_MILE, 3)
