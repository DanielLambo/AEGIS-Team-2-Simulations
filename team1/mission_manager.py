from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Optional

from mission_states import MissionState
from subsystem_messages import SubsystemMessage


@dataclass(frozen=True)
class Mission:
    mission_id: str
    destination: str
    payload_weight_lb: float


class MissionManager:
    """Team 1 mission-level coordination prototype (no subsystem integrations yet)."""

    MAX_PAYLOAD_LB = 500.0  # Initial project planning parameter

    def __init__(self):
        self.state = MissionState.IDLE
        self.mission: Optional[Mission] = None
        self.history = [self.state]
        self.events = []
        self.seen_message_ids = set()
        self.navigation_arrived = False
        self.payload_delivered = False
        self.remaining_range_miles = None
        self.proposed_detour_miles = None
        self.active_faults = {}
        self.audit_log = []

    def _transition(self, new_state):
        self.state = new_state
        self.history.append(new_state)
        self._record("STATE_CHANGED", {"state": new_state.value})
        print(f"Mission state: {new_state.value}")

    def _record(self, event_type, details):
        self.audit_log.append({
            "sequence": len(self.audit_log) + 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mission_id": self.mission.mission_id if self.mission else None,
            "event_type": event_type,
            "details": dict(details),
        })

    def export_audit_log(self, path):
        """Save a JSON audit record for the current demonstration session."""
        with open(path, "w", encoding="utf-8") as file:
            json.dump(self.audit_log, file, indent=2)

    def _require(self, *allowed):
        if self.state not in allowed:
            raise ValueError(f"Action not allowed in {self.state.value} state")

    def receive_mission(self, mission):
        self._require(MissionState.IDLE)
        self.mission = mission
        self._transition(MissionState.VALIDATING)
        if (not mission.mission_id.strip() or not mission.destination.strip()
                or not 0 < mission.payload_weight_lb <= self.MAX_PAYLOAD_LB):
            self._transition(MissionState.REJECTED)
            return False
        self._transition(MissionState.READY)
        return True

    def start(self):
        self._require(MissionState.READY)
        self._transition(MissionState.EXECUTING)

    def pause(self):
        self._require(MissionState.EXECUTING)
        self._transition(MissionState.HOLD)

    def resume(self):
        self._require(MissionState.HOLD)
        if self.active_faults:
            raise ValueError("Cannot resume while subsystem faults remain active")
        self._transition(MissionState.EXECUTING)

    def cancel(self):
        self._require(MissionState.READY, MissionState.EXECUTING, MissionState.HOLD, MissionState.FAULT, MissionState.REPLANNING)
        self._transition(MissionState.CANCELLED)

    def complete(self, navigation_arrived: bool, payload_delivered: bool):
        self._require(MissionState.EXECUTING)
        if not (navigation_arrived and payload_delivered):
            raise ValueError("Completion requires arrival and payload delivery evidence")
        self._transition(MissionState.COMPLETED)

    def receive_subsystem_message(self, message: SubsystemMessage):
        """Handle simulated subsystem events using proposed message contracts."""
        message.validate()
        if self.mission is None or message.mission_id != self.mission.mission_id:
            raise ValueError('Message does not match active mission')
        if message.message_id in self.seen_message_ids:
            return 'DUPLICATE_IGNORED'
        self._require(MissionState.EXECUTING, MissionState.REPLANNING, MissionState.HOLD, MissionState.FAULT)
        data = message.payload
        kind = message.message_type
        if kind == 'FAULT_REPORT':
            code = data.get('fault_code')
            severity = data.get('severity')
            if not isinstance(code, str) or not code.strip() or severity not in ('WARNING', 'CRITICAL'):
                raise ValueError('Fault report requires a code and WARNING or CRITICAL severity')
            key = (message.source, code)
            self.active_faults[key] = severity
            if severity == 'CRITICAL' and self.state != MissionState.FAULT:
                self._transition(MissionState.FAULT)
            elif severity == 'WARNING' and self.state in (MissionState.EXECUTING, MissionState.REPLANNING):
                self._transition(MissionState.HOLD)
        elif kind == 'FAULT_CLEARED':
            code = data.get('fault_code')
            if not isinstance(code, str) or not code.strip():
                raise ValueError('Fault clear requires a code')
            key = (message.source, code)
            if key not in self.active_faults:
                raise ValueError('Cannot clear an unregistered fault')
            del self.active_faults[key]
        elif kind == 'ROUTE_BLOCKED':
            distance = data.get('estimated_distance_miles')
            if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
                raise ValueError('Invalid detour distance')
            self.proposed_detour_miles = distance
            if self.state == MissionState.EXECUTING:
                self._transition(MissionState.REPLANNING)
        elif kind == 'POWER_STATUS':
            remaining = data.get('remaining_range_miles')
            if not isinstance(remaining, (int, float)) or isinstance(remaining, bool) or remaining < 0:
                raise ValueError('Invalid range estimate')
            self.remaining_range_miles = remaining
        elif kind == 'COMMS_STATUS':
            if not isinstance(data.get('connected'), bool):
                raise ValueError('Invalid communications status')
            if not data['connected'] and self.state in (MissionState.EXECUTING, MissionState.REPLANNING):
                # Conservative mock policy; final fallback belongs to cross-team safety review.
                self._transition(MissionState.HOLD)
        elif kind == 'ARRIVAL':
            if data.get('arrived') is not True:
                raise ValueError('Arrival evidence missing')
            self.navigation_arrived = True
        elif kind == 'PAYLOAD_STATUS':
            if not isinstance(data.get('delivered'), bool):
                raise ValueError('Invalid payload status')
            self.payload_delivered = data['delivered']
        elif kind == 'NAV_STATUS':
            if not isinstance(data.get('status'), str) or not data['status']:
                raise ValueError('Invalid navigation status')
        elif kind == 'REROUTE_ESTIMATE':
            distance = data.get('estimated_distance_miles')
            if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
                raise ValueError('Invalid reroute estimate')
            self.proposed_detour_miles = distance
        self.seen_message_ids.add(message.message_id)
        self.events.append((message.source, kind, dict(data)))
        self._record('SUBSYSTEM_MESSAGE', {'source': message.source, 'message_type': kind, 'message_id': message.message_id, 'payload': data})
        return 'ACCEPTED'

    def recover_from_fault(self):
        """Operator-authorized simulated recovery; never automatic movement."""
        self._require(MissionState.FAULT)
        if self.active_faults:
            raise ValueError("Cannot recover until all faults are cleared")
        self._record('RECOVERY_AUTHORIZED', {'action': 'HOLD'})
        self._transition(MissionState.HOLD)

    def evaluate_reroute(self, reserve_miles=2.0):
        """Demonstration-only range gate, not an approved engineering threshold."""
        self._require(MissionState.REPLANNING)
        if self.proposed_detour_miles is None or self.remaining_range_miles is None:
            raise ValueError('Navigation and power estimates required')
        if self.remaining_range_miles >= self.proposed_detour_miles + reserve_miles:
            self._transition(MissionState.EXECUTING)
            return True
        self._transition(MissionState.HOLD)
        return False

    def complete_from_evidence(self):
        self.complete(self.navigation_arrived, self.payload_delivered)

    def reset(self):
        self._require(MissionState.COMPLETED, MissionState.CANCELLED, MissionState.REJECTED)
        self.mission = None
        self.events.clear()
        self.seen_message_ids.clear()
        self.navigation_arrived = False
        self.payload_delivered = False
        self.remaining_range_miles = None
        self.proposed_detour_miles = None
        self.active_faults.clear()
        self._transition(MissionState.IDLE)
