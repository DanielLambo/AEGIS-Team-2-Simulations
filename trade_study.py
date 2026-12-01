"""Sprint 3 trade studies, run on the real site map.

1. Planner: A* against Dijkstra and greedy best-first, same grid, same cases.
2. Grid cell size: 1 m, 2 m and 4 m with the selected planner.

Run:  python trade_study.py     (writes evidence/trade_study.txt and .json)
"""
import json
import pathlib
import statistics
import time

from team2_nav.planner import SQRT2, plan_route, search
from team2_nav.world import BRIDGE_Y, SITE, GridMap, creek_x, lay_out_site

START = SITE["start"][:2]
ALPHA = SITE["sites"]["Supply Point Alpha"]
BRAVO = SITE["sites"]["Supply Point Bravo"]
STOPPED_AT_BRIDGE = (268.0, 302.0)      # where the vehicle rests after seeing the block


def site_grid(cell_m=2.0, hazards=()):
    grid = lay_out_site(GridMap(*SITE["size"], SITE["area"], cell_m=cell_m))
    for key in hazards:
        grid.add_obstacle(*SITE["hazards"][key])
    return grid


CASES = [
    ("Base to Alpha", START, ALPHA, ()),
    ("Base to Bravo", START, BRAVO, ()),
    ("Detour to Alpha, bridge blocked", STOPPED_AT_BRIDGE, ALPHA, ("bridge",)),
]


def measure(grid, start, goal, algorithm, repeats=7):
    times, route = [], None
    for _ in range(repeats):
        began = time.perf_counter()
        route = plan_route(grid, start, goal, algorithm)
        times.append((time.perf_counter() - began) * 1000.0)
    cells, _ = search(grid, grid.nearest_free(grid.cell(*start)), grid.cell(*goal), algorithm)
    grid_path = sum(SQRT2 if a[0] != b[0] and a[1] != b[1] else 1.0
                    for a, b in zip(cells, cells[1:])) * grid.cell_m
    return {"algorithm": algorithm, "grid_path_m": round(grid_path, 1),
            "length_m": round(route.length_m, 1), "cells": route.expanded,
            "ms": round(statistics.median(times), 1), "waypoints": len(route.waypoints)}


def main():
    out = {"planner": [], "cell_size": []}
    for name, start, goal, hazards in CASES:
        grid = site_grid(hazards=hazards)
        rows = [measure(grid, start, goal, a) for a in ("astar", "dijkstra", "greedy")]
        best = min(r["grid_path_m"] for r in rows)
        for r in rows:
            r["extra_m"] = round(r["grid_path_m"] - best, 1)
        out["planner"].append({"case": name, "rows": rows})
    for cell in (1.0, 2.0, 4.0):
        began = time.perf_counter()
        grid = site_grid(cell_m=cell)
        build_ms = (time.perf_counter() - began) * 1000.0
        row = measure(grid, START, ALPHA, "astar", repeats=5)
        column = grid.cell(creek_x(BRIDGE_Y), 0.0)[0]
        gap = sum(grid.is_free((column, cy))
                  for cy in range(grid.cell(0, BRIDGE_Y - 14)[1], grid.cell(0, BRIDGE_Y + 14)[1] + 1))
        row.update(cell_m=cell, grid_cells=grid.nx * grid.ny, build_ms=round(build_ms),
                   bridge_free_cells=gap)
        out["cell_size"].append(row)

    lines = ["PROJECT AEGIS  Team 2  Sprint 3 trade studies",
             f"Run {time.strftime('%Y-%m-%d %H:%M:%S %Z')} on the AO HSV-2 site map", "",
             "1. Planner selection (2 m grid, median of 7 runs)", ""]
    for case in out["planner"]:
        lines.append(f"   {case['case']}")
        lines.append("      planner     grid path m   over best m   smoothed route m   cells searched   time ms")
        for r in case["rows"]:
            lines.append(f"      {r['algorithm']:<10}{r['grid_path_m']:>13}{r['extra_m']:>14}"
                         f"{r['length_m']:>19}{r['cells']:>17}{r['ms']:>10}")
        lines.append("")
    lines += ["2. Grid cell size (A*, Base to Alpha, median of 5 runs)", "",
              "      cell m   grid cells   map build ms   route m   cells searched   plan ms   free cells across bridge lane"]
    for r in out["cell_size"]:
        lines.append(f"      {r['cell_m']:>6}{r['grid_cells']:>13}{r['build_ms']:>15}"
                     f"{r['length_m']:>10}{r['cells']:>17}{r['ms']:>10}{r['bridge_free_cells']:>32}")
    text = "\n".join(lines) + "\n"
    folder = pathlib.Path(__file__).parent / "evidence"
    folder.mkdir(exist_ok=True)
    (folder / "trade_study.txt").write_text(text)
    (folder / "trade_study.json").write_text(json.dumps(out, indent=1))
    print(text)


if __name__ == "__main__":
    main()
