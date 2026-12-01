"""Run: python demo_fault_recovery.py"""
from pathlib import Path
from mission_manager import Mission, MissionManager
from subsystem_simulators import fault_report, fault_cleared

manager = MissionManager()
manager.receive_mission(Mission('DEMO-FAULT-01', 'Supply Point Bravo', 180))
manager.start()
print('Simulating a critical Team 4 mobility fault...')
manager.receive_subsystem_message(fault_report('DEMO-FAULT-01', 'TEAM4', 'MOTOR_OVERHEAT', 'CRITICAL'))
print('Current state:', manager.state.value)
print('Simulating a cleared fault and authorized recovery...')
manager.receive_subsystem_message(fault_cleared('DEMO-FAULT-01', 'TEAM4', 'MOTOR_OVERHEAT'))
manager.recover_from_fault()
manager.resume()
output = Path(__file__).with_name('demo_audit_log.json')
manager.export_audit_log(output)
print('Final state:', manager.state.value)
print('Audit log saved to:', output)
