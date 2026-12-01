from mission_manager import Mission, MissionManager
from subsystem_simulators import navigation_blocked, navigation_arrived, power_status, payload_delivered

manager = MissionManager()
manager.receive_mission(Mission('AEGIS-002', 'Supply Point Bravo', 300))
manager.start()
for event in [navigation_blocked('AEGIS-002', 12), power_status('AEGIS-002', 16)]:
    print(event.source, event.message_type, manager.receive_subsystem_message(event))
print('Reroute feasible (mock rule):', manager.evaluate_reroute())
for event in [navigation_arrived('AEGIS-002'), payload_delivered('AEGIS-002')]:
    print(event.source, event.message_type, manager.receive_subsystem_message(event))
manager.complete_from_evidence()
print('Final state:', manager.state.value)
