import json
import tempfile
import unittest
from pathlib import Path
from mission_manager import Mission, MissionManager
from mission_states import MissionState
from subsystem_simulators import fault_report, fault_cleared

class TestFaultRecovery(unittest.TestCase):
    def setUp(self):
        self.manager = MissionManager()
        self.manager.receive_mission(Mission('M1', 'Depot', 200))
        self.manager.start()

    def test_critical_fault_enters_fault(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL'))
        self.assertEqual(self.manager.state, MissionState.FAULT)

    def test_warning_enters_hold(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM2', 'SENSOR', 'WARNING'))
        self.assertEqual(self.manager.state, MissionState.HOLD)

    def test_cannot_recover_with_active_fault(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL'))
        with self.assertRaises(ValueError):
            self.manager.recover_from_fault()

    def test_clear_recover_and_resume(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL'))
        self.manager.receive_subsystem_message(fault_cleared('M1', 'TEAM4', 'MOTOR'))
        self.manager.recover_from_fault()
        self.assertEqual(self.manager.state, MissionState.HOLD)
        self.manager.resume()
        self.assertEqual(self.manager.state, MissionState.EXECUTING)

    def test_warning_blocks_resume_until_cleared(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM2', 'SENSOR', 'WARNING'))
        with self.assertRaises(ValueError):
            self.manager.resume()
        self.manager.receive_subsystem_message(fault_cleared('M1', 'TEAM2', 'SENSOR'))
        self.manager.resume()
        self.assertEqual(self.manager.state, MissionState.EXECUTING)

    def test_unknown_clear_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.receive_subsystem_message(fault_cleared('M1', 'TEAM4', 'UNKNOWN'))

    def test_invalid_fault_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'LOW'))
        self.assertFalse(self.manager.active_faults)

    def test_duplicate_fault_ignored(self):
        msg = fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL')
        self.assertEqual(self.manager.receive_subsystem_message(msg), 'ACCEPTED')
        self.assertEqual(self.manager.receive_subsystem_message(msg), 'DUPLICATE_IGNORED')
        self.assertEqual(len(self.manager.active_faults), 1)

    def test_audit_log_export(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL'))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'events.json'
            self.manager.export_audit_log(path)
            data = json.loads(path.read_text())
        self.assertTrue(any(e['event_type'] == 'SUBSYSTEM_MESSAGE' for e in data))
        self.assertTrue(any(e['event_type'] == 'STATE_CHANGED' and e['details']['state'] == 'FAULT' for e in data))

    def test_cancel_from_fault(self):
        self.manager.receive_subsystem_message(fault_report('M1', 'TEAM4', 'MOTOR', 'CRITICAL'))
        self.manager.cancel()
        self.assertEqual(self.manager.state, MissionState.CANCELLED)

if __name__ == '__main__':
    unittest.main()
