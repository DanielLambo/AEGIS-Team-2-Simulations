# Project AEGIS — Team 1 Sprint 4 Technical Review and Sprint 5 Handoff
Date: November 18, 2026
Status: internal prototype review; no cross-team sign-off claimed

## 1. Sprint 4 implementation baseline

Team 1 owns the authoritative mission state and mission-level coordination. The code contains mission_states.py, mission_manager.py, subsystem_messages.py, subsystem_simulators.py, three demonstration entry points, and three test modules.

The current prototype receives missions, validates the initial 500 lb planning limit, processes start/pause/resume/cancel, coordinates reroute feasibility, receives simulated subsystem events, records faults, and exports JSON audit logs.

Teams 2–5 are represented by simulators. There is no real network transport, physical vehicle control, or independently integrated subsystem code.

## 2. Sprint 4 verification evidence

Command executed: python -m unittest discover -v

Result observed on November 18, 2026: 24 tests run, all passed (0 failures, 0 errors). This verifies local unit-level behavior only.

Demonstration commands: python main.py; python demo_subsystems.py; python demo_fault_recovery.py. These scripts are available for demonstration; their outputs are not presented as independently witnessed acceptance tests.

## 3. Proposed interface contract for Sprint 5

Inbound logical message fields: mission_id, source, message_type, payload, message_id, destination, timestamp, schema_version. Current destination is TEAM1; accepted sources are TEAM2, TEAM3, TEAM4, TEAM5.

Team 2: NAV_STATUS, ROUTE_BLOCKED, REROUTE_ESTIMATE, ARRIVAL, FAULT_REPORT, FAULT_CLEARED. Team 3: COMMS_STATUS, FAULT_REPORT, FAULT_CLEARED. Team 4: POWER_STATUS, FAULT_REPORT, FAULT_CLEARED. Team 5: PAYLOAD_STATUS, FAULT_REPORT, FAULT_CLEARED.

Example Team 2 route message: {"mission_id":"M-001","source":"TEAM2","message_type":"ROUTE_BLOCKED","payload":{"estimated_distance_miles":12.5},"message_id":"unique-id","destination":"TEAM1","timestamp":"2026-11-18T12:00:00+00:00","schema_version":"0.1-proposed"}.

Current prototype checks required identifiers, source/message combinations, destination, payload type, and parseable timestamps. It ignores repeated message IDs within the current mission. The fields and schema version are proposals, not agreed cross-team protocol.

## 4. Integration readiness checklist

Team 2: agree route distance units and meaning (total route vs remaining travel), navigation arrival evidence, and reroute decision flow.

Team 3: agree message transport, delivery/acknowledgment, ordering, retries, and communications-loss policy.

Team 4: agree range/energy estimate units, confidence, reserve policy, and return/recovery feasibility.

Team 5: agree mission submission, payload updates, delivery evidence, and how Team 1 status is displayed.

Across teams: agree schema version, timeouts, error responses, duplicate handling, test fixtures, and a shared integration environment.

## 5. Known limitations and design issues

The reroute check currently compares remaining_range_miles against estimated_distance_miles plus a 2-mile illustrative reserve. It does not model energy consumption by terrain, load, speed, or return/recovery.

The code parses timestamps but does not enforce freshness or event ordering. In-memory duplicate tracking and event logs do not survive restart. Transport, retries, authentication, and persistence are not implemented.

Communications loss currently causes HOLD as a mock policy. Critical fault handling coordinates state changes, but does not actuate a physical safe stop.

Mission completion requires navigation arrival and payload delivery evidence, but these are simulator-provided booleans. Mission acceptance checks only a small subset of the eventual requirement baseline.

The current prototype uses synchronous direct method calls and has not been stress-tested, integrated with other teams, or validated on hardware.

## 6. Sprint 5 verification plan

Test 1 — Mission acceptance: valid mission enters READY; invalid mission is rejected. Record state and validation response.

Test 2 — Normal mission: start, receive Team 2 arrival and Team 5 delivery, complete. Record full event sequence.

Test 3 — Blocked route: receive Team 2 estimate and Team 4 remaining range; show both feasible and infeasible paths. Record reserve assumption.

Test 4 — Communications degradation: Team 3 disconnect report triggers the chosen agreed policy; verify safe handling and recovery rules.

Test 5 — Fault handling: warning and critical fault from each subsystem; reject premature resume; clear and authorize recovery.

Test 6 — Message quality: malformed payload, wrong mission, unsupported source/type, duplicate ID, stale/out-of-order message, and restart/replay behavior.

Test 7 — Integration: replace simulators one team at a time; log actual connected version, date, tester, expected/observed result, and defect ID.

## 7. Sprint 4 review decision

Team 1 has a locally tested working prototype and is ready to begin interface coordination and staged Sprint 5 integration. This is a Team 1 internal readiness assessment, not instructor approval, a completed CDR, or an integrated-system verification claim.

Before claiming Sprint 4 complete under the course Definition of Done, record actual peer review, acceptance criteria, configuration baseline, relevant design decisions, and any instructor or team review actions.
