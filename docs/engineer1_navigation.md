# Engineer 1 (Navigation) · change record

Uchenna Justin · route planner (F3), route follower (F4 to F6), NAV-001 to NAV-020, trade study.

## 3 Dec 2026 · NAV-012 against Team 4's answers and Team 1's payload limit

**Why.** Team 4's answer of 30 Nov gave a heavy-haul speed cap (1.5 m/s above 500 kg, up to
1,000 kg) that the code did not account for. The Test Lead's checklist also listed the 500 lb
payload boundary as not yet tested.

**Decision.** No speed change is needed. Team 1's `MissionManager` rejects any payload over 500 lb
(226.8 kg), which is below Team 4's 500 kg threshold, so the 2.0 m/s nominal cap applies to every
mission Navigation can receive. We recorded the limit and verified the decision instead of adding a
code path that can never run. If Team 1 raises its payload limit above 1,102 lb (500 kg), this test
fails and the cap must be added to `RouteFollower.guide`.

| File | Change |
|---|---|
| `team2_nav/config.py` | Added `HEAVY_HAUL_KG`, `HEAVY_HAUL_MPS` and `KG_PER_LB` with their Team 4 source and why the cap is not applied. No behavior change. |
| `tests/test_navigation.py` | `test_nav012_team1_payload_limit_stays_below_team4_heavy_haul` (analysis) and `test_nav012_500_lb_boundary_delivers_and_heavier_never_moves` (a 500 lb mission is delivered at no more than 2.0 m/s; a 500.1 lb mission is rejected by Team 1 and never moves). |
| `README.md` | Test count 48 to 50; Team 4 limits note. |
| `evidence/test_results.txt`, `demo/`, `AEGIS_Navigation_Demo.html` | Regenerated with `python build_demo.py` so the evidence and the demo's traceability show the two new tests. |

**Result.** 50 of 50 tests pass (`python -m unittest discover -s tests -v`, 3 Dec 2026). All seven
scenarios end as before, with zero cycles on forbidden ground.

**Trade study re-check.** `python trade_study.py` reproduced the 30 Nov results exactly (same path
lengths and cells searched for A*, Dijkstra and greedy); only run times differ, so the recorded
evidence was left unchanged.

## 4 Dec 2026 · GAP-02 updated with Team 1's answer on mission commands

**Why.** GAP-02 still said Team 1 had only *proposed* sending mission commands to Team 2. Team 1
answered on 4 Dec with the format and their plan for the demo.

**What Team 1 said.** Commands use Team 1's own I6 command envelope, sent over Team 3. For the demo,
their integration layer turns them into calls to our existing `receive()` and `authorize()`, so
Team 2 needs no change. `UPDATE_MISSION` is sent only before a mission starts and carries the whole
mission; the newest `msg_id` wins. A running mission is changed by cancelling it and assigning a new
one. Team 1 asked for `RECEIVED` / `COMPLETED` / `REJECTED` acknowledgments, linked by `corr_id`.

**Decision.** Build nothing before the demo, as Team 1 advised. The acknowledgments are deferred
until after it.

| File | Change |
|---|---|
| `narrative.py`, `README.md` | GAP-02 rewritten to record Team 1's 4 Dec answer. No code change. |
| `demo/`, `AEGIS_Navigation_Demo.html` | Regenerated with `python build_demo.py` so the demo's open-items list matches. |

**Result.** 50 of 50 tests pass. No behavior change.
