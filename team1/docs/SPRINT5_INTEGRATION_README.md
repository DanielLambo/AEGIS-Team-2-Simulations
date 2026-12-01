# Sprint 5 Part 2 — Team 1 simulated integration tests

Run `python -m unittest discover -v` from this folder. The new `test_sprint5_integration.py` exercises 14 cross-subsystem message scenarios using Team 1 mocks, not actual Teams 2–5 software.

Current policy assumptions: 2-mile illustrative range reserve; communications loss triggers HOLD; explicit fault recovery. These are prototype choices and not approved safety thresholds.

Known gaps: no live transport, network failures, retries, message freshness enforcement, persistence across restarts, security, real energy modeling, or independently developed subsystem connections. See Sprint 5 interface specification for proposed contract.
