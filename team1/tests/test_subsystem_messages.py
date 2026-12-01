import unittest
from mission_manager import Mission, MissionManager
from mission_states import MissionState
from subsystem_messages import SubsystemMessage
from subsystem_simulators import (navigation_blocked, navigation_arrived, power_status,
                                  communications_status, payload_delivered)

class TestSubsystemCommunication(unittest.TestCase):
    def setUp(self):
        self.manager = MissionManager()
        self.manager.receive_mission(Mission('M1', 'Depot', 200))
        self.manager.start()

    def test_route_feasible(self):
        self.manager.receive_subsystem_message(navigation_blocked('M1', 12))
        self.manager.receive_subsystem_message(power_status('M1', 15))
        self.assertTrue(self.manager.evaluate_reroute())
        self.assertEqual(self.manager.state, MissionState.EXECUTING)

    def test_route_insufficient_range(self):
        self.manager.receive_subsystem_message(navigation_blocked('M1', 12))
        self.manager.receive_subsystem_message(power_status('M1', 13))
        self.assertFalse(self.manager.evaluate_reroute())
        self.assertEqual(self.manager.state, MissionState.HOLD)

    def test_duplicate(self):
        msg = power_status('M1', 20)
        self.assertEqual(self.manager.receive_subsystem_message(msg), 'ACCEPTED')
        self.assertEqual(self.manager.receive_subsystem_message(msg), 'DUPLICATE_IGNORED')
        self.assertEqual(len(self.manager.events), 1)

    def test_wrong_mission(self):
        with self.assertRaises(ValueError):
            self.manager.receive_subsystem_message(power_status('OTHER', 20))

    def test_unknown_source_type(self):
        with self.assertRaises(ValueError):
            self.manager.receive_subsystem_message(SubsystemMessage('M1', 'TEAM4', 'ARRIVAL', {}))

    def test_comms_loss_hold(self):
        self.manager.receive_subsystem_message(communications_status('M1', False))
        self.assertEqual(self.manager.state, MissionState.HOLD)

    def test_completion_requires_both_evidence(self):
        self.manager.receive_subsystem_message(navigation_arrived('M1'))
        with self.assertRaises(ValueError):
            self.manager.complete_from_evidence()
        self.manager.receive_subsystem_message(payload_delivered('M1'))
        self.manager.complete_from_evidence()
        self.assertEqual(self.manager.state, MissionState.COMPLETED)

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            self.manager.receive_subsystem_message(power_status('M1', -5))
        self.assertEqual(len(self.manager.events), 0)

if __name__ == '__main__':
    unittest.main()
