"""Run everything for real and package the results for the demonstration page.

    python build_demo.py

1. Runs the seven scenarios against Team 1's unmodified MissionManager.
2. Runs the verification tests and the trade studies.
3. Writes the evidence files and demo/data.json, then assembles the page.
"""
import inspect
import io
import json
import pathlib
import platform
import re
import textwrap
import time
import unittest

import team2_nav
from integration.harness import DT, Harness
from integration.scenarios import SCENARIOS
from team2_nav import behavior, config, follower, mission_input, planner, status  # noqa: F401
from team2_nav.interfaces import NavState, TRANSITIONS
from team2_nav.requirements import REQUIREMENTS
from team2_nav.status import TEAM1_TYPES
from team2_nav.trace import BLOCKS
from team2_nav.world import SITE, Geo
import narrative
import trade_study

ROOT = pathlib.Path(__file__).parent
EVIDENCE = ROOT / "evidence"
NAV_STATES = [s.value for s in NavState]
TEAM1_STATES = ["IDLE", "VALIDATING", "READY", "EXECUTING", "REPLANNING", "HOLD", "FAULT",
                "COMPLETED", "CANCELLED", "REJECTED"]
LINKS = ["GOOD", "DEGRADED", "LOST"]
MINOR = {"FRAME", "ROUTE_ACTIVE", "ROUTE_CLEARED"}       # recorded, but not a step on screen


def block_table():
    table = {}
    for name, rec in BLOCKS.items():
        lines, first = inspect.getsourcelines(rec["fn"])
        skip = next(i for i, line in enumerate(lines) if line.lstrip().startswith("def "))
        code = textwrap.dedent("".join(lines[skip:])).rstrip()
        table[name] = {
            "function": rec["function"], "reqs": rec["reqs"], "part": rec["part"],
            "iface": rec["iface"], "added": rec["added"],
            "improved": {str(k): v for k, v in rec["improved"].items()},
            "file": str(pathlib.Path(inspect.getsourcefile(rec["fn"])).relative_to(ROOT)),
            "first_line": first + skip, "code": code,
            "doc": (inspect.getdoc(rec["fn"]) or "").split("\n")[0],
        }
    return table


def pack(key, title, script, blocks):
    h = Harness().run(script)
    reasons = sorted({f[12] for f in h.frames})
    names = ["x", "y", "hdg", "v", "nav", "t1", "link", "sigma", "queue", "cmd", "cspd",
             "csteer", "reason", "silent", "stopped", "done", "rem"]
    cols = {n: [] for n in names}
    for f in h.frames:
        row = list(f)
        row[0], row[1], row[2] = round(f[0], 1), round(f[1], 1), round(f[2])
        row[4], row[5], row[6] = NAV_STATES.index(f[4]), TEAM1_STATES.index(f[5]), LINKS.index(f[6])
        row[7], row[11], row[12] = round(f[7], 1), round(f[11], 3), reasons.index(f[12])
        row[15], row[16] = round(f[15]), round(f[16])
        for n, v in zip(names, row):
            cols[n].append(v)

    events, routes = [], []
    for e in h.events:
        data = dict(e["data"])
        if "waypoints" in data:
            route = {"i": e["i"], "kind": "active" if e["kind"] == "ROUTE_ACTIVE" else "planned",
                     **{k: data[k] for k in ("waypoints", "length_m", "expanded", "plan_ms",
                                             "algorithm")}}
            if route["kind"] == "planned":
                route["opened"] = data["opened"]
            routes.append(route)
            data = {k: data[k] for k in ("length_m", "expanded", "plan_ms", "algorithm")}
        line = None
        if e["block"] and e["line"]:
            line = e["line"] - blocks[e["block"]]["first_line"]
        events.append({"i": e["i"], "t": e["t"], "a": e["actor"], "k": e["kind"],
                       "x": e["text"], "b": e["block"], "l": line, "d": data,
                       "m": 1 if e["kind"] in MINOR else 0})

    results = sorted({m["result"] for m in h.messages})
    messages = [{"seq": m["seq"], "i": m["i"], "d": m["i_delivered"], "r": results.index(m["result"]),
                 "n": m["bytes"], "ty": TEAM1_TYPES.get(m["envelope"]["type"], m["envelope"]["type"]),
                 "wire": m["envelope"]["type"], "p": m["envelope"]["body"],
                 "id": m["envelope"]["msg_id"], "ts": m["envelope"]["sent_at"],
                 "mid": m["envelope"]["mission_id"], "rt": 1 if m["routine"] else 0}
                for m in h.messages]
    hazards = [{"name": z["name"], "shape": z["shape"], "i": z["i"],
                "known": 0 if z["known"] else z.get("known_i")} for z in h.hazards]
    about = narrative.SCENARIOS[key]
    t1 = [m for m in h.messages if m["envelope"]["dst"] == ["team1.integration"]]
    t5 = [m for m in h.messages if m["envelope"]["dst"] != ["team1.integration"]]
    summary = {
        "key": key, "title": title, "duration_s": h.t, "cycles": len(h.frames),
        "nav_final": h.nav.state.value, "team1_final": h.manager.state.value,
        "team1_history": [s.value for s in h.manager.history],
        "frames_queued": len(t1),
        "accepted": sum(m["result"] == "ACCEPTED" for m in t1),
        "superseded": sum(m["result"] == "SUPERSEDED" for m in t1),
        "refused": sum(m["result"].startswith("REFUSED") for m in t1),
        "max_frame_bytes": max(m["bytes"] for m in t1),
        "team5_frames": len(t5),
        "team5_delivered": sum(m["result"] == "DELIVERED" for m in t5),
        "team5_max_bytes": max(m["bytes"] for m in t5),
        "violations": h.violations,
        "distance_m": round(sum(v * DT for v in cols["v"])),
    }
    if key == "ironhawk":
        h.manager.export_audit_log(EVIDENCE / "ironhawk_team1_audit_log.json")
    return {**about, **summary, "reasons": reasons, "results": results, "cols": cols,
            "events": events, "routes": routes, "messages": messages, "hazards": hazards}


class Collect(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []

    def startTest(self, test):
        super().startTest(test)
        self._began = time.perf_counter()

    def _row(self, test, outcome, detail=""):
        method = test._testMethodName
        match = re.match(r"test_nav(\d{3})_", method)
        iface = re.match(r"test_if_(t\d)_", method)
        req = (f"NAV-{match.group(1)}" if match else f"IF-{iface.group(1).upper()}" if iface
               else "SYSTEM")
        self.rows.append({"group": type(test).__name__.replace("_", " ", 1), "req": req,
                          "name": method,
                          "doc": " ".join((test._testMethodDoc or "").split()),
                          "status": outcome, "ms": round((time.perf_counter() - self._began) * 1000),
                          "detail": detail})

    def addSuccess(self, test):
        super().addSuccess(test)
        self._row(test, "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._row(test, "FAIL", str(err[1]))

    def addError(self, test, err):
        super().addError(test, err)
        self._row(test, "ERROR", str(err[1]))


def run_tests():
    suite = unittest.TestLoader().discover(str(ROOT / "tests"))
    result = Collect()
    began = time.perf_counter()
    suite.run(result)
    seconds = round(time.perf_counter() - began, 1)
    when = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    passed = sum(r["status"] == "PASS" for r in result.rows)
    lines = ["PROJECT AEGIS  Team 2 Navigation & Autonomy  verification run",
             f"Run {when}   Python {platform.python_version()}   "
             f"command: python -m unittest discover -s tests -v",
             f"Result: {passed} of {len(result.rows)} passed in {seconds} s", ""]
    for r in result.rows:
        lines.append(f"{r['status']:<5} {r['req']:<8} {r['name']}")
        lines.append(f"        {r['doc']}")
        if r["detail"]:
            lines.append(f"        {r['detail']}")
    (EVIDENCE / "test_results.txt").write_text("\n".join(lines) + "\n")
    return {"when": when, "seconds": seconds, "python": platform.python_version(),
            "ran": len(result.rows), "passed": passed, "rows": result.rows}


def traceability(blocks, tests):
    rows = []
    for req, (text, source, functions) in REQUIREMENTS.items():
        checks = [t for t in tests["rows"] if t["req"] == req]
        rows.append({"req": req, "text": text, "source": source, "functions": functions.split(),
                     "blocks": sorted(n for n, b in blocks.items() if req in b["reqs"]),
                     "tests": [t["name"] for t in checks],
                     "status": ("PASS" if checks and all(t["status"] == "PASS" for t in checks)
                                else "FAIL" if checks else "NOT RUN")})
    return rows


def source_files():
    paths = (sorted((ROOT / "team2_nav").glob("*.py")) + sorted((ROOT / "integration").glob("*.py"))
             + [ROOT / "tests" / "test_navigation.py", ROOT / "trade_study.py"])
    return [{"path": str(p.relative_to(ROOT)), "code": p.read_text().rstrip()}
            for p in paths if p.read_text().strip()]


def snippet(spec):
    """Cut a labelled piece out of a source file for the sprint story."""
    lines = (ROOT / spec["file"]).read_text().split("\n")
    start = next(i for i, line in enumerate(lines) if spec["from"] in line)
    end = len(lines)
    if spec["to"]:
        end = next(i for i in range(start + 1, len(lines)) if spec["to"] in lines[i])
    return {"title": spec["title"], "file": spec["file"],
            "code": textwrap.dedent("\n".join(lines[start:end])).strip("\n")}


def main():
    EVIDENCE.mkdir(exist_ok=True)
    blocks = block_table()
    scenarios = [pack(key, title, script, blocks) for key, title, script in SCENARIOS]
    tests = run_tests()
    trade_study.main()
    trade = json.loads((EVIDENCE / "trade_study.json").read_text())
    files = source_files()

    lines = ["PROJECT AEGIS  Team 2  scenario runs against Team 1's MissionManager",
             f"Run {tests['when']}", ""]
    for s in scenarios:
        lines += [f"{s['title']}  ({s['duration_s']} s simulated, {s['distance_m']} m driven)",
                  f"   Navigation final state: {s['nav_final']}   Team 1 final state: {s['team1_final']}",
                  f"   Team 1 state history: {' > '.join(s['team1_history'])}",
                  f"   Frames queued {s['frames_queued']}: accepted {s['accepted']}, superseded "
                  f"{s['superseded']}, refused by Team 1 {s['refused']}; largest {s['max_frame_bytes']} bytes\n"
                  f"   Team 5 frames {s['team5_frames']}: delivered {s['team5_delivered']}; "
                  f"largest {s['team5_max_bytes']} bytes",
                  f"   Cycles on forbidden ground: {s['violations']}", ""]
    (EVIDENCE / "scenario_runs.txt").write_text("\n".join(lines))

    geo = Geo()
    data = {
        "meta": {"built": tests["when"], "dt": DT, "nav_states": NAV_STATES,
                 "team1_states": TEAM1_STATES, "links": LINKS,
                 "transitions": [[a.value, b.value, n] for (a, b), n in TRANSITIONS.items()],
                 "config": {k: v for k, v in vars(config).items() if k.isupper()},
                 "site": {**SITE, "corner_latlon": [geo.to_latlon(0, 0), geo.to_latlon(*SITE["size"])]},
                 "code_lines": sum(f["code"].count("\n") + 1 for f in files
                                   if f["path"].startswith("team2_nav")),
                 "team1_tests": 38},
        "blocks": blocks, "scenarios": scenarios, "tests": tests, "trade": trade,
        "rtm": traceability(blocks, tests), "files": files,
        "sprints": [{**sp, "snippets": [snippet(x) for x in sp["snippets"]]}
                    for sp in narrative.SPRINTS],
        "decisions": narrative.DECISIONS,
        "changes": narrative.CHANGES, "open_items": narrative.OPEN_ITEMS,
        "lessons": narrative.LESSONS,
    }
    demo = ROOT / "demo"
    demo.mkdir(exist_ok=True)
    text = json.dumps(data, separators=(",", ":"))
    (demo / "data.json").write_text(text)
    template = (ROOT / "demo" / "template.html")
    if template.exists():
        page = template.read_text()
        (demo / "index.html").write_text(page)
        inline = text.replace("</", "<\\/")
        standalone = page.replace(
            "<!--DATA-->", f'<script id="aegis-data" type="application/json">{inline}</script>')
        (demo / "AEGIS_Navigation_Demo_offline.html").write_text(standalone)
    print(f"tests {tests['passed']}/{tests['ran']}   data.json {len(text) / 1024:.0f} KB   "
          f"blocks {len(blocks)}   scenarios {len(scenarios)}")
    for s in scenarios:
        print(f"  {s['key']:<9} {s['duration_s']:>6} s  nav {s['nav_final']:<5} team1 {s['team1_final']:<9} "
              f"frames {s['frames_queued']:>3} acc {s['accepted']:>3} sup {s['superseded']:>2} "
              f"ref {s['refused']}  max {s['max_frame_bytes']} B  viol {s['violations']}")


if __name__ == "__main__":
    main()
