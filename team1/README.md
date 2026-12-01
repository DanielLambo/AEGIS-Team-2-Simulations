# Project AEGIS — Team 1 | Current Python Project

**Baseline:** Sprint 5 verified prototype, reorganized for Sprint 6. All code belongs to Team 1; Teams 2–5 are simulated. No live vehicle or external-team integration is claimed.

## Structure
- `mission_manager.py`, `mission_states.py`, `subsystem_messages.py`, `subsystem_simulators.py`: current coordination logic and mock inputs
- `main.py`: simple mission demonstration
- `tests/`: 38 automated tests, including Sprint 5 integration scenarios
- `demos/`: simulated subsystem and fault recovery demos
- `docs/`: Sprint 4–5 records and historical test output

## Run from this folder
```bash
python main.py
python -m demos.demo_subsystems
python -m demos.demo_fault_recovery
python -m unittest discover -s tests -v
```

**Important:** This is a file-layout reorganization, not new integration functionality. Run the tests after any future change. Message schemas and operational fallback policies remain proposed, not cross-team approved.
