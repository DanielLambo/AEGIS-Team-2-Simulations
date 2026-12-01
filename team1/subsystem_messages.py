"""Proposed Team 1 logical interface; not a cross-team-approved wire protocol."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

ALLOWED_SOURCES = {'TEAM2', 'TEAM3', 'TEAM4', 'TEAM5'}
MESSAGE_TYPES = {
    'TEAM2': {'NAV_STATUS', 'ROUTE_BLOCKED', 'REROUTE_ESTIMATE', 'ARRIVAL', 'FAULT_REPORT', 'FAULT_CLEARED'},
    'TEAM3': {'COMMS_STATUS', 'FAULT_REPORT', 'FAULT_CLEARED'},
    'TEAM4': {'POWER_STATUS', 'FAULT_REPORT', 'FAULT_CLEARED'},
    'TEAM5': {'PAYLOAD_STATUS', 'FAULT_REPORT', 'FAULT_CLEARED'},
}

@dataclass(frozen=True)
class SubsystemMessage:
    mission_id: str
    source: str
    message_type: str
    payload: dict[str, Any]
    message_id: str = field(default_factory=lambda: str(uuid4()))
    destination: str = 'TEAM1'
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    schema_version: str = '0.1-proposed'

    def validate(self):
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.mission_id, self.message_id, self.timestamp, self.schema_version)):
            raise ValueError('Required message identifier or timestamp missing')
        if self.source not in ALLOWED_SOURCES or self.message_type not in MESSAGE_TYPES[self.source]:
            raise ValueError('Unknown source/message type combination')
        if self.destination != 'TEAM1' or not isinstance(self.payload, dict):
            raise ValueError('Invalid destination or payload')
        try:
            datetime.fromisoformat(self.timestamp.replace('Z', '+00:00'))
        except ValueError as exc:
            raise ValueError('Invalid timestamp') from exc
