"""Team 1 contract-level integration scenarios with simulated Teams 2–5."""
import unittest
from mission_manager import Mission, MissionManager
from mission_states import MissionState
from subsystem_messages import SubsystemMessage
from subsystem_simulators import (navigation_blocked, navigation_arrived, power_status,
                                  communications_status, payload_delivered, fault_report, fault_cleared)

class Sprint5IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.m = MissionManager()
        self.assertTrue(self.m.receive_mission(Mission('M-501', 'Supply point', 200)))
        self.m.start()

    def send(self, source, kind, payload, **kwargs):
        return self.m.receive_subsystem_message(SubsystemMessage('M-501', source, kind, payload, **kwargs))

    def test_normal_delivery_requires_both_evidence(self):
        self.m.receive_subsystem_message(navigation_arrived('M-501'))
        with self.assertRaises(ValueError): self.m.complete_from_evidence()
        self.m.receive_subsystem_message(payload_delivered('M-501'))
        self.m.complete_from_evidence()
        self.assertEqual(self.m.state, MissionState.COMPLETED)

    def test_detour_accepted_with_mock_reserve(self):
        self.m.receive_subsystem_message(navigation_blocked('M-501', 12.5))
        self.assertEqual(self.m.state, MissionState.REPLANNING)
        self.m.receive_subsystem_message(power_status('M-501', 15))
        self.assertTrue(self.m.evaluate_reroute())
        self.assertEqual(self.m.state, MissionState.EXECUTING)

    def test_detour_rejected_with_mock_reserve(self):
        self.m.receive_subsystem_message(navigation_blocked('M-501', 12.5))
        self.m.receive_subsystem_message(power_status('M-501', 14))
        self.assertFalse(self.m.evaluate_reroute())
        self.assertEqual(self.m.state, MissionState.HOLD)

    def test_missing_power_estimate_prevents_decision(self):
        self.m.receive_subsystem_message(navigation_blocked('M-501', 12.5))
        with self.assertRaises(ValueError): self.m.evaluate_reroute()

    def test_comms_loss_holds(self):
        self.m.receive_subsystem_message(communications_status('M-501', False))
        self.assertEqual(self.m.state, MissionState.HOLD)

    def test_critical_fault_clear_and_recovery(self):
        self.m.receive_subsystem_message(fault_report('M-501', 'TEAM4', 'MOTOR', 'CRITICAL'))
        self.assertEqual(self.m.state, MissionState.FAULT)
        with self.assertRaises(ValueError): self.m.recover_from_fault()
        self.m.receive_subsystem_message(fault_cleared('M-501', 'TEAM4', 'MOTOR'))
        self.m.recover_from_fault()
        self.assertEqual(self.m.state, MissionState.HOLD)
        self.m.resume()
        self.assertEqual(self.m.state, MissionState.EXECUTING)

    def test_warning_holds_and_blocks_resume(self):
        self.m.receive_subsystem_message(fault_report('M-501', 'TEAM2', 'SENSOR', 'WARNING'))
        self.assertEqual(self.m.state, MissionState.HOLD)
        with self.assertRaises(ValueError): self.m.resume()

    def test_duplicate_message_ignored(self):
        msg = SubsystemMessage('M-501', 'TEAM2', 'NAV_STATUS', {'status':'MOVING'}, message_id='nav-1')
        self.assertEqual(self.m.receive_subsystem_message(msg), 'ACCEPTED')
        self.assertEqual(self.m.receive_subsystem_message(msg), 'DUPLICATE_IGNORED')
        self.assertEqual(len(self.m.events), 1)

    def test_wrong_mission_rejected(self):
        with self.assertRaises(ValueError): self.m.receive_subsystem_message(navigation_arrived('OTHER'))

    def test_source_type_mismatch_rejected(self):
        with self.assertRaises(ValueError): self.send('TEAM3','ARRIVAL', {'arrived':True})

    def test_invalid_power_payload_rejected(self):
        with self.assertRaises(ValueError): self.send('TEAM4','POWER_STATUS', {'remaining_range_miles':-1})

    def test_invalid_timestamp_rejected(self):
        with self.assertRaises(ValueError): self.send('TEAM2','NAV_STATUS', {'status':'MOVING'},timestamp='invalid')

    def test_audit_contains_accepted_message(self):
        self.m.receive_subsystem_message(navigation_arrived('M-501'))
        self.assertTrue(any(e['event_type']=='SUBSYSTEM_MESSAGE' for e in self.m.audit_log))

    def test_replanning_then_critical_fault(self):
        self.m.receive_subsystem_message(navigation_blocked('M-501', 12))
        self.m.receive_subsystem_message(fault_report('M-501','TEAM2','OBSTACLE','CRITICAL'))
        self.assertEqual(self.m.state, MissionState.FAULT)

if __name__=='__main__': unittest.main()
