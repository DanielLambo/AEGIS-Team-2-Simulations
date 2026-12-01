from mission_manager import Mission, MissionManager


def main():
    manager = MissionManager()
    mission = Mission("AEGIS-001", "Supply Point Alpha", 250)

    print("Receiving mission:", mission)
    if not manager.receive_mission(mission):
        print("Mission rejected")
        return

    manager.start()
    manager.pause()
    manager.resume()

    # Simulated evidence from Teams 2 and 5; no external subsystems connected.
    manager.complete(navigation_arrived=True, payload_delivered=True)
    print("Mission history:", " -> ".join(state.value for state in manager.history))


if __name__ == "__main__":
    main()
