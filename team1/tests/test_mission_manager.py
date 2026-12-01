import unittest

from mission_manager import Mission, MissionManager
from mission_states import MissionState


class MissionManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = MissionManager()
        self.valid = Mission("M-001", "Depot B", 100)

    def test_normal_mission(self):
        self.assertTrue(self.manager.receive_mission(self.valid))
        self.manager.start()
        self.manager.complete(True, True)
        self.assertEqual(self.manager.state, MissionState.COMPLETED)

    def test_invalid_payload_rejected(self):
        self.assertFalse(self.manager.receive_mission(Mission("M-002", "Depot B", 600)))
        self.assertEqual(self.manager.state, MissionState.REJECTED)

    def test_pause_resume(self):
        self.manager.receive_mission(self.valid)
        self.manager.start()
        self.manager.pause()
        self.assertEqual(self.manager.state, MissionState.HOLD)
        self.manager.resume()
        self.assertEqual(self.manager.state, MissionState.EXECUTING)

    def test_cannot_complete_without_both_evidence(self):
        self.manager.receive_mission(self.valid)
        self.manager.start()
        with self.assertRaises(ValueError):
            self.manager.complete(True, False)
        self.assertEqual(self.manager.state, MissionState.EXECUTING)

    def test_cannot_start_from_idle(self):
        with self.assertRaises(ValueError):
            self.manager.start()

    def test_cancel_and_reset(self):
        self.manager.receive_mission(self.valid)
        self.manager.cancel()
        self.manager.reset()
        self.assertEqual(self.manager.state, MissionState.IDLE)
        self.assertIsNone(self.manager.mission)


if __name__ == "__main__":
    unittest.main()
