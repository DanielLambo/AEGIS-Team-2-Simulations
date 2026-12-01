"""Mock Teams 2-5 for Team 1 development; not their actual implementations."""
from subsystem_messages import SubsystemMessage

def navigation_blocked(mission_id, estimated_distance_miles):
    return SubsystemMessage(mission_id, 'TEAM2', 'ROUTE_BLOCKED', {'reason': 'obstacle', 'estimated_distance_miles': estimated_distance_miles})

def navigation_arrived(mission_id):
    return SubsystemMessage(mission_id, 'TEAM2', 'ARRIVAL', {'arrived': True})

def power_status(mission_id, remaining_range_miles):
    return SubsystemMessage(mission_id, 'TEAM4', 'POWER_STATUS', {'remaining_range_miles': remaining_range_miles})

def communications_status(mission_id, connected):
    return SubsystemMessage(mission_id, 'TEAM3', 'COMMS_STATUS', {'connected': connected})

def payload_delivered(mission_id):
    return SubsystemMessage(mission_id, 'TEAM5', 'PAYLOAD_STATUS', {'delivered': True})


def fault_report(mission_id, source, fault_code, severity):
    return SubsystemMessage(mission_id, source, 'FAULT_REPORT',
                            {'fault_code': fault_code, 'severity': severity})

def fault_cleared(mission_id, source, fault_code):
    return SubsystemMessage(mission_id, source, 'FAULT_CLEARED',
                            {'fault_code': fault_code})
