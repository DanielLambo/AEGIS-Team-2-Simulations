"""Words for the demonstration page: scenario descriptions, the sprint story,
design decisions, changes and open items. Numbers are not typed here; the page
takes them from the real runs in data.json."""

SCENARIOS = {
    "nominal": {
        "summary": "Team 1 sends a mission. Navigation accepts it, waits for authorization, "
                   "plans a route with A*, drives it and reports arrival. Team 1 decides the "
                   "mission is complete.",
        "watch": ["Nothing moves while Team 1's mission is only READY.",
                  "One status frame is queued for Team 3 every second.",
                  "ARRIVAL is sent only after Team 4 confirms the stop."],
        "reqs": ["NAV-001", "NAV-004", "NAV-006", "NAV-007", "NAV-015", "NAV-017", "NAV-019",
                 "NAV-020"],
    },
    "blocked": {
        "summary": "The north bridge is blocked after departure. Navigation sees it at 30 m, "
                   "stops, plans a detour over the south ford and proposes it. Team 1 checks "
                   "Team 4's range and approves.",
        "watch": ["The vehicle stops before the detour is planned.",
                  "The detour is a proposal: no movement until Team 1 returns to EXECUTING.",
                  "Team 1's own REPLANNING state is driven by our ROUTE_BLOCKED message."],
        "reqs": ["NAV-009", "NAV-016", "NAV-021"],
    },
    "comms": {
        "summary": "The link degrades, then drops. After 3 s of silence Navigation makes a "
                   "controlled safe stop and holds its frames. When the link returns it "
                   "reports the loss and resumes on its own.",
        "watch": ["Dropouts under 3 s do not stop the vehicle.",
                  "Frames wait in the outbox; stale routine status is dropped.",
                  "Resume needs no operator. Team 1's code needs a workaround (DEF-01)."],
        "reqs": ["NAV-025"],
    },
    "cancel": {
        "summary": "Team 1 cancels mid-route. Navigation reports STOPPING at once and STOPPED "
                   "only when Team 4 confirms the vehicle is stationary.",
        "watch": ["STOPPING and STOPPED are separate states.",
                  "Team 1's code refuses our stop reports once it is CANCELLED (DEF-02)."],
        "reqs": ["NAV-023"],
    },
    "position": {
        "summary": "Position error grows past 2.5 m. Navigation stops and raises a fault, so "
                   "Team 1 holds the mission. When the position is trusted again the fault "
                   "clears and the operator resumes.",
        "watch": ["The fault report moves Team 1 from EXECUTING to HOLD.",
                  "Team 1 cannot resume while our fault is open."],
        "reqs": ["NAV-026"],
    },
    "noroute": {
        "summary": "The south ford is already flooded when the bridge is found blocked. No "
                   "permitted route exists. Navigation reports it, stays stopped and waits "
                   "for Team 1, which cancels.",
        "watch": ["A* searches every reachable cell before declaring no route.",
                  "Navigation does not invent a route outside the allowed area."],
        "reqs": ["NAV-008", "NAV-022", "NAV-023"],
    },
    "ironhawk": {
        "summary": "The handbook's final demonstration in one run: a mission, a degraded then "
                   "lost link, a blocked primary route, a new mission command with a changed "
                   "payload, a Team 4 fault, recovery and delivery.",
        "watch": ["Mission received and authorized by Team 1.",
                  "Communications degrade, then drop: safe stop, automatic resume.",
                  "Primary route unavailable: detour proposed, approved by Team 1.",
                  "Payload changes within bounds and the operator issues a new mission.",
                  "Team 4 fault: Team 1 goes to FAULT, Navigation stops.",
                  "Recovery, arrival at Supply Point Bravo, delivery."],
        "reqs": ["NAV-001", "NAV-004", "NAV-014", "NAV-019", "NAV-020", "NAV-021", "NAV-023",
                 "NAV-025"],
    },
}

SPRINTS = [
    {"n": 0, "name": "Kickoff",
     "outcome": "Team organization, program understanding, initial backlog, working agreements",
     "did": "One working agreement shapes all later code: every function declares the "
            "function block, requirement IDs and interface it serves, and the sprint that "
            "added or changed it. The tags on every code block in this page come from it.",
     "snippets": [{"title": "Working agreement as a decorator", "file": "team2_nav/trace.py",
                   "from": "def block(", "to": "def emit("}]},
    {"n": 1, "name": "Requirements",
     "outcome": "CONOPS, stakeholders, system requirements, acceptance criteria",
     "did": "26 requirements, NAV-001 to NAV-026, each with a source and a measurable "
            "threshold. The thresholds live in one file and the baseline is data, so the "
            "traceability matrix is generated instead of typed.",
     "snippets": [{"title": "Requirement thresholds", "file": "team2_nav/config.py",
                   "from": "# --- Sprint 1", "to": "# --- Sprint 5"},
                  {"title": "Requirements baseline", "file": "team2_nav/requirements.py",
                   "from": "REQUIREMENTS = {", "to": '"NAV-009"'}]},
    {"n": 2, "name": "Architecture",
     "outcome": "Functional/logical/physical architecture, interfaces, ICD",
     "did": "Six functions F1 to F6, five software parts, seven operating states with "
            "twelve allowed transitions, and typed data for each interface: IF-T1, IF-T3, "
            "IF-T4 and IF-T5.",
     "snippets": [{"title": "Operating states and the 12 transitions",
                   "file": "team2_nav/interfaces.py", "from": "class NavState",
                   "to": "# ---- IF-T1"},
                  {"title": "Interface data (ICD in code)", "file": "team2_nav/interfaces.py",
                   "from": "# ---- IF-T1", "to": None}]},
    {"n": 3, "name": "Preliminary Design",
     "outcome": "Trade studies, design decisions, risk updates, PDR",
     "did": "Two trade studies, run on the site map, chose the planner and the grid. "
            "The design values were then fixed in one place.",
     "show": "trade",
     "snippets": [{"title": "Design decisions", "file": "team2_nav/config.py",
                   "from": "# --- Sprint 3", "to": "M_PER_MILE"},
                  {"title": "Coordinates: latitude and longitude outside, metres inside",
                   "file": "team2_nav/world.py", "from": "class Geo:", "to": "def _point_segment"}]},
    {"n": 4, "name": "Build / Model / Prototype",
     "outcome": "Working increment, integration, CDR",
     "did": "The working increment: planner, follower, behavior controller and status "
            "reporting driving a complete mission in simulation.",
     "snippets": []},
    {"n": 5, "name": "Integration & Verification",
     "outcome": "Integrated capability, test execution, defects, TRR",
     "did": "Navigation now runs against Team 1's real MissionManager and message contract, "
            "applies the link rule agreed with Team 3, and is verified by automated tests. "
            "Integration exposed three defects in the Team 1 interface and three gaps.",
     "show": "tests",
     "snippets": [{"title": "Link rule changed with Team 3", "file": "team2_nav/config.py",
                   "from": "# --- Sprint 5", "to": "# --- Sprint 3"}]},
    {"n": 6, "name": "Validation",
     "outcome": "Operational scenario, SVR, final capability",
     "did": "Operation IRON HAWK, the handbook's final scenario, runs start to finish and "
            "drives Team 1's mission through nine of its ten states (all but REJECTED).",
     "show": "ironhawk",
     "snippets": [{"title": "The IRON HAWK script", "file": "integration/scenarios.py",
                   "from": "def iron_hawk(h):", "to": "SCENARIOS = ["}]},
    {"n": 7, "name": "Program Closeout", "label": "Final",
     "outcome": "Operational demonstration, final report, lessons learned",
     "did": "The master code is the package as it stands, with its evidence: test results, "
            "trade studies, scenario runs and the generated traceability matrix.",
     "show": "lessons", "snippets": []},
]

DECISIONS = [
    ("Planner", "A* on an 8-connected occupancy grid, octile estimate, no corner cutting",
     "Same grid path as Dijkstra with 4 to 7 times fewer cells searched; greedy was up to "
     "52.7 m longer."),
    ("Path smoothing", "Line-of-sight pull-tight, tried from both ends, shorter result kept",
     "Turns a few hundred grid cells into 4 to 6 waypoints the follower can track."),
    ("Mapping", "2 m occupancy grid from a prior map, updated by obstacle reports within 30 m",
     "No SLAM. 2 m plans in well under 0.1 s and still gives 4 cells across the bridge lane."),
    ("Clearance", "4 m kept from every obstacle and from the area boundary",
     "Keeps the planned route legal even with tracking error."),
    ("Crossings", "The 8 m bridge lane and 10 m ford lane are drivable edge to edge; "
                  "the clearance band is waived on a marked lane",
     "With 4 m of clearance from the water on both sides no crossing could be planned."),
    ("Coordinates", "Latitude and longitude at interfaces, local metres from a Huntsville "
                    "datum inside", "Matches the Sprint 2 proposal; planning needs metres."),
    ("Path following", "Pure pursuit, 6 m lookahead, 2 m/s cruise (1 m/s in Team 4 Mode 3), "
                       "slower in turns; steering sent as a rate in rad/s",
     "Limits from Team 4's answers of 30 Nov 2026."),
    ("Rates", "5 Hz control cycle, 1 Hz status", "Status rate is the Sprint 2 proposal."),
    ("Position trust", "Unreliable above 2.5 m of error", "Half the 5 m arrival tolerance."),
    ("Arrival", "Declared inside 5 m, reported after Team 4 confirms the stop",
     "A stop request is not a stop."),
    ("Authorization", "Team 1 MissionState EXECUTING, and nothing else",
     "Team 1 is the single authority (NAV-005)."),
    ("Messages to Team 1", "Cross-team JSON Lines envelope (Team 5's, adopted 30 Nov), each report "
                           "first checked by Team 1's SubsystemMessage validate(); "
                           "distances in miles of remaining travel",
     "Answers Team 1's open question on route distance units and meaning."),
    ("Hand-off to Team 3", "One JSON frame per message, under 400 bytes; while the link is "
                           "down keep event frames and only the newest routine status",
     "Proposed frame for Team 3 to confirm."),
    ("Fault mapping", "No route, rejected mission and bad position are WARNING faults; an "
                      "unconfirmed stop is CRITICAL; boundary and link events ride on NAV_STATUS",
     "Team 1's message set has no dedicated types for these."),
    ("Environment", "Simulation. Team 1 is real code; Teams 3, 4 and 5 are stand-ins",
     "Hardware or simulation was still TBD in Sprint 2."),
]

CHANGES = [
    ("NAV-025", "10 s of silence = lost link; keep driving inside the area; stop after 60 s",
     "3 s of silence = lost link; controlled safe stop; automatic resume when the link returns",
     "Agreed with Team 3, 29 Nov 2026"),
    ("NAV-021", "After a block, resume as soon as a new route is found",
     "The detour is proposed to Team 1 and movement waits for its approval",
     "Team 1's code gates a reroute on Team 4's remaining range"),
    ("NAV-019 / NAV-020", "Report arrival on entering the 5 m tolerance",
     "Report arrival after Team 4 confirms the stop inside the tolerance",
     "Same rule as NAV-023: a request is not a confirmation"),
    ("NAV-017", "Status from mission receipt", "Status from authorization to mission close",
     "Team 1's code refuses any subsystem message before start()"),
    ("NAV-026", "Unreliable-position limit TBD", "Limit set to 2.5 m",
     "Half the arrival tolerance"),
]

OPEN_ITEMS = [
    ("DEF-01", "Team 1", "Team 1 stays in HOLD after the link returns and needs resume(). "
     "The Team 3 agreement says resume is automatic.",
     "Team 1 agreed 30 Nov to resume automatically once the link is stable with no active faults; "
     "fix pending in their code. Until then the harness issues the resume()."),
    ("DEF-02", "Team 1", "Once CANCELLED, Team 1 refuses every Team 2 message, so our STOPPING "
     "and STOPPED reports after a cancel are rejected.",
     "Team 1 agreed 30 Nov to accept STOPPING and STOPPED after a cancel; fix pending in their code."),
    ("DEF-03", "Team 1", "Team 1 refuses subsystem messages before start(), so a mission "
     "rejection sent while it is READY is lost.",
     "Team 1 agreed 30 Nov to accept rejections and fault reports in READY; fix pending. "
     "Until then Navigation repeats the rejection when the mission starts."),
    ("GAP-01", "Team 1", "Team 1's Mission has no coordinates or allowed area.",
     "Site table resolves the destination name. Priority was dropped (NAV-010 deleted): "
     "Team 1 confirmed on 30 Nov it is unused."),
    ("GAP-02", "Team 1", "Team 1 sends START_MISSION, HOLD, RESUME, CANCEL_MISSION and UPDATE_MISSION "
     "in its own I6 command envelope over Team 3; Navigation does not read that envelope yet.",
     "Team 1 answered 4 Dec: for the demo their integration layer turns these commands into calls to "
     "our receive() and authorize(), so no Team 2 change is needed. UPDATE_MISSION comes only before "
     "a mission starts (newest msg_id wins), so mission update (NAV-024) is verified at unit level only. "
     "The RECEIVED / COMPLETED / REJECTED acknowledgments Team 1 asked for come after the demo."),
    ("GAP-03", "Team 1", "No message types for no valid route, mission rejection or boundary warning.",
     "Mapped onto FAULT_REPORT codes and a NAV_STATUS event field."),
    ("OPEN-T3", "Team 3", "Frame format, size limit and the 1 Hz status rate are our proposal.",
     "Team 3 to confirm the frame and who declares the link lost."),
    ("OPEN-T4", "Team 4", "Limits, drive command and stop confirmation follow Team 4's 30 Nov answers; "
                          "exact message fields, steering sign and the Mode 3 name are our assumptions.",
     "2 m stopping distance at 2.0 m/s and 1.0 m/s2. Team 4's real transport is not connected."),
    ("OPEN-T5", "Team 5", "Team 5's stand-in is ours; their real payload controller is not connected.",
     "Departure interlock (NAV-027), nav.state and nav.route_blocked follow Team 5's contract and pass "
     "their schema."),
]

LESSONS = [
    "Running against Team 1's real code found three defects that document review had not.",
    "Separating a stop request from a stop confirmation shaped the whole state machine.",
    "The link rule changed late and cost one constant and one handler, because every "
    "number lives in one file and every function names its requirement.",
    "Teams 3, 4 and 5 are still stand-ins. Nothing here is integrated-system validation.",
]
