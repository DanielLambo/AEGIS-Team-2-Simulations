# Project AEGIS · Team 2 · Navigation & Autonomy

Decision and routing system for the AEGIS vehicle, running in simulation against
Team 1's real `MissionManager`. Team 1's project is in `team1/`, unmodified.
Teams 3, 4 and 5 are Team 2 stand-ins (`integration/stubs.py`).

## Run it

```bash
python -m unittest discover -s tests -v   # 45 verification tests
python trade_study.py                     # Sprint 3 trade studies
python build_demo.py                      # run all 7 scenarios, write evidence + the demo page
```

To see the demo without running anything, open `AEGIS_Navigation_Demo.html` in this folder in any browser.
`build_demo.py` regenerates it as `demo/AEGIS_Navigation_Demo_offline.html`. Python 3.10+, no packages to install.

## What is where

| Path | What it is |
|---|---|
| `team2_nav/mission_input.py` | Mission-input handler. F1 receive mission, F2 check authorization. Reads Team 1's `Mission` and `MissionState`. |
| `team2_nav/planner.py` | Route planner. F3. A* on a 2 m occupancy grid, line-of-sight smoothing. |
| `team2_nav/follower.py` | Route follower. F4 guide, F5 monitor, F6 arrival. |
| `team2_nav/behavior.py` | Behavior controller. 7 states, 12 transitions, NAV-021 to NAV-026. |
| `team2_nav/status.py` | Status reporting. Checks each report with Team 1's `SubsystemMessage.validate()`, sends it in the cross-team envelope, queues frames for Team 3. |
| `team2_nav/config.py` | Every threshold and design value, with its source. |
| `team2_nav/interfaces.py` | States, transitions and the data on IF-T1, IF-T3, IF-T4. |
| `team2_nav/requirements.py` | NAV-001 to NAV-026 as data. |
| `team2_nav/trace.py` | `@block(...)` tags each function with function, requirements, interface and sprint. |
| `integration/` | Harness (Navigation + Team 1's manager + stand-ins) and the scenario scripts. |
| `tests/test_navigation.py` | One test per acceptance criterion, plus interface-contract and scenario tests. |
| `evidence/` | Test results, trade study, scenario runs, and Team 1's own audit log of IRON HAWK. |

## Interfaces

- **In from Team 1 (IF-T1):** their `Mission(mission_id, destination, payload_weight_lb)` and their
  `MissionState`. Authorization means Team 1 is `EXECUTING`. Detour lengths go to Team 1 as
  `estimated_distance_miles`, the remaining distance along the proposed detour (confirmed by Team 1, 30 Nov). Each Team 1 state change becomes one
  command: start, hold, resume, reroute approved, cancel.
- **Out to Team 3 (IF-T3):** one JSON Lines frame per message, under 400 bytes (largest 369), in
  `StatusReporter.outbox`, in the cross-team envelope below. Each report first passes Team 1's own
  `validate()`. While the link is down, event frames are kept and only the newest routine status is
  kept; frames replayed after an outage carry `buffered: true`.
- **In from Team 5 (IF-T5), agreed 30 Nov 2026:** `payload.interlock` (`departure_permitted`, `reason`)
  on I6. Navigation will not depart while it is false, and treats a missing interlock as false
  (NAV-027). It gates departure only: Team 5 sets it false by design once the vehicle is travelling,
  so it never stops a moving vehicle. Payload problems during the trip go to the operator, who can
  abort (through Team 1) or press E-STOP (through Team 4).
- **Team 4 (IF-T4), from Team 4's answers of 30 Nov 2026:** `MoveCommand(speed_mps, steering_rate_rps)`
  or `StopRequest(reason)` out, at 5 Hz. In: the `t1.power_health` fields `actual_speed_mps`,
  one `brake_engaged` flag per motor, and `system_mode`. A stop is confirmed only when speed is 0.0
  and both brakes are engaged, or `system_mode == "EMERGENCY_STOP"`. Limits: 2.0 m/s nominal,
  1.0 m/s in Mode 3, about 1.0 m/s² braking, 1.2 m/s² acceleration, 45 deg/s turn.
  Our assumptions (not stated by Team 4): positive steering rate turns left, Mode 3 is reported as
  `system_mode == "MODE_3"`, and the field names above are used as written.

## Cross-team message envelope (adopted 30 Nov 2026)

Team 1 proposed moving every team to Team 5's JSON Lines envelope, and we adopted it. Each frame:

```json
{"v": 1, "msg_id": "T2-IRONHAWK-01-0125", "type": "nav.state", "iface": "I6",
 "src": "team2.nav", "dst": ["team1.integration"], "sent_at": "2026-11-30T08:10:21.000Z",
 "priority": 2, "mission_id": "IRONHAWK-01", "payload_id": null, "corr_id": null,
 "buffered": false, "body": {"status": "NAVIGATING", "lat": 34.784347, "lon": -86.568973, "...": "..."}}
```

| Team 1 type (still checked) | Sent as |
|---|---|
| `NAV_STATUS` | `nav.state` (Team 5's name) |
| `ROUTE_BLOCKED` | `nav.route_blocked` (Team 5's name) |
| `REROUTE_ESTIMATE` | `nav.reroute_estimate` (our proposal) |
| `ARRIVAL` | `nav.arrival` (our proposal) |
| `FAULT_REPORT` / `FAULT_CLEARED` | `fault.raised` / `fault.cleared` (Team 5's names) |

Endpoint names (`team2.nav`, `team1.integration`) and interface `I6` come from Team 5's interface
sheet. All our messages are status, so `priority` is 2. **Interim step:** Team 1's code still accepts
only `SubsystemMessage`, so the Team 3 stand-in converts each frame back (`status.team1_message`)
before handing it to Team 1. When Team 1 switches, that conversion is deleted. Our `nav.state` body
does not yet carry every field Team 5 listed (speed, ETA, route, at origin).

Routing agreed in the same proposal: mission commands go Team 5 → Team 3 → Team 1 → Team 2, movement
commands go Team 2 → Team 4 directly, and an emergency stop goes directly to the affected subsystems
with a notice to Team 1.

## Link-loss rule (agreed with Team 3, 29 Nov 2026)

3 s with no contact is a lost link. Navigation makes a controlled safe stop. When the link
returns it reports the loss and resumes automatically. This replaces the Sprint 2 draft of NAV-025
(10 s, keep driving, stop after 60 s).

## Known defects and gaps

| ID | Finding |
|---|---|
| DEF-01 | Team 1 stays in HOLD after the link returns and needs `resume()`. **Accepted by Team 1 (30 Nov):** they will resume automatically once the link is stable with no active faults. Fix pending in their code; the harness issues the `resume()` until then. |
| DEF-02 | Once CANCELLED, Team 1 refuses every Team 2 message, so STOPPING and STOPPED reports after a cancel are rejected. **Accepted by Team 1 (30 Nov):** fix pending in their code. |
| DEF-03 | Team 1 refuses subsystem messages before `start()`, so a mission rejection sent while READY is lost. **Accepted by Team 1 (30 Nov):** they will accept rejections and fault reports in READY. Until then Navigation repeats it when the mission is started. |
| GAP-01 | Team 1's `Mission` has no coordinates or allowed area. A site table resolves the destination name. Mission priority was dropped (NAV-010 deleted, 30 Nov): Team 1 confirmed it is unused. |
| GAP-02 | Team 1 has no message addressed to Team 2. **Team 1 proposed (30 Nov)** sending `START_MISSION`, `HOLD`, `RESUME`, `CANCEL_MISSION` and `UPDATE_MISSION` directly to us. Until they ship it, Navigation reads their `MissionState`, and mission update (NAV-024) is verified at unit level only. |
| GAP-03 | No Team 1 message types for no valid route, mission rejection or boundary warning. Mapped to `FAULT_REPORT` codes and a `NAV_STATUS` event field. |

## Honest limits

Simulation only. The site map is synthetic, anchored at a Huntsville, Alabama datum. Team 4's limits
come from their written answers; their real transport and message format are not connected. Nothing here is integrated-system validation with
Teams 3, 4 or 5.
