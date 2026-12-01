"""Project AEGIS · Team 2 · Navigation & Autonomy.

Five software parts (document 04):
    mission_input.py   Mission-input handler   F1 receive mission, F2 check authorization
    planner.py         Route planner           F3 plan permitted route
    follower.py        Route follower          F4 guide, F5 monitor, F6 arrival
    behavior.py        Behavior controller     owns the operating state, NAV-021 to NAV-026
    status.py          Status reporting        builds Team 1 messages, queues them for Team 3

Team 1's project sits next to this package, unmodified. We import its message
class so every frame we produce is checked by Team 1's own validation.
"""
import pathlib
import sys

TEAM1_DIR = pathlib.Path(__file__).resolve().parents[1] / "team1"
if str(TEAM1_DIR) not in sys.path:
    sys.path.insert(0, str(TEAM1_DIR))
