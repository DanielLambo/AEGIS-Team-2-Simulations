"""Sprint 1 requirements baseline (documents 03 and 04), kept as data so the
traceability matrix is generated from the code and the tests, not typed by hand.

Source: T1 = confirmed by Team 1, T2 = Team 2 proposal, T3 = agreed with Team 3.
"""

REQUIREMENTS = {
    "NAV-001": ("Accept a mission with ID, destination and allowed area", "T1", "F1"),
    "NAV-002": ("Tag every route, status and arrival report with the mission ID", "T2", "F1"),
    "NAV-003": ("Reject an unreadable mission, report it, command no movement", "T2", "F1"),
    "NAV-004": ("No planning or movement before Team 1 authorizes", "T1", "F2"),
    "NAV-005": ("Accept execution authorization only from Team 1", "T1", "F2"),
    "NAV-006": ("Plan a route from the vehicle to the destination", "T2", "F3"),
    "NAV-007": ("Every route point lies inside the allowed operating area", "T1", "F3"),
    "NAV-008": ("Report to Team 1 when no valid route exists", "T1", "F3"),
    "NAV-009": ("Route does not pass through a known obstacle", "T2", "F3"),
    # NAV-010 (mission priority) deleted 30 Nov 2026: Team 1 confirmed priority is unused.
    # The ID is retired, not reused.
    "NAV-011": ("Initial route within 10 s of authorization", "T2", "F3"),
    "NAV-012": ("Route stays within Team 4 mobility and power limits", "T2", "F3"),
    "NAV-013": ("Keep the vehicle inside the allowed area during execution", "T1", "F4"),
    "NAV-014": ("Boundary warning within 10 m of the boundary", "T2", "F5"),
    "NAV-015": ("Send route-following movement commands to Team 4", "T2", "F4"),
    "NAV-016": ("Check progress against the route with position and obstacle data", "T2", "F5"),
    "NAV-017": ("Status to Team 1 once per second while a mission is active", "T2", "F5"),
    "NAV-018": ("Provide route and status information for the Team 5 operator", "T2", "F5"),
    "NAV-019": ("Declare arrival only within 5 m of the destination", "T2", "F6"),
    "NAV-020": ("Report navigation completion; Team 1 decides mission completion", "T1", "F6"),
    "NAV-021": ("Blocked route: stop, report replanning, plan a new permitted route", "T2", "F5 F3"),
    "NAV-022": ("No valid route: report, stop, wait for Team 1 direction", "T1 T2", "F3 F4"),
    "NAV-023": ("Cancel: stop request, STOPPED only after Team 4 confirms", "T1 T2", "F4"),
    "NAV-024": ("Mission update: confirm authorization, replan", "T1 T2", "F2 F3"),
    # Rev B, 29 Nov 2026: was "10 s = lost, keep driving, stop after 60 s".
    "NAV-025": ("Lost link: 3 s of silence, controlled safe stop, automatic resume, "
                "report the loss when the link returns", "T3", "F4 F5"),
    "NAV-026": ("Unreliable position: stop, report, resume only when reliable", "T2", "F5 F4"),
    # Added 30 Nov 2026 from Team 5's departure interlock (their AEG-511).
    "NAV-027": ("Do not depart while Team 5's departure_permitted is false; it never stops "
                "a moving vehicle", "T5", "F2"),
}
