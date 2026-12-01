from enum import Enum


class MissionState(str, Enum):
    IDLE = "IDLE"
    VALIDATING = "VALIDATING"
    READY = "READY"
    EXECUTING = "EXECUTING"
    REPLANNING = "REPLANNING"
    HOLD = "HOLD"
    FAULT = "FAULT"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
