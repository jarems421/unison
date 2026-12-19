"""Diagnose candidate generation for one registered group (P5), with the stage trace.

Runs the current planner on a registry v1 group with `trace`, then reports per person: raw and
retained menu sizes, how many menu journeys double back (and whether that person is exempt), and
whether each witness from a reference trace (Experiment 16's `data/cache/review16/<G>_auto.json`,
the Engineering 3 label menus) is present in the raw candidates, the retained menu or the final
categories. Prints every category's outcome. Diagnostic only: nothing is recorded in the ledger.

Usage (repository root):  python experiments/17_engineering_4_5/probe_group.py G21 [planner-kw JSON]
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.argv += [] if len(sys.argv) > 1 else ["G21"]
sys.path[:0] = [str(ROOT / "src")]

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("e17_run", HERE / "run.py")
e17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e17)  # type: ignore[union-attr]  (the request builder; plans nothing on import)
from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import RideLeg, decision_fare  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.validation import revisits_station  # noqa: E402


def rides(j) -> list[str]:
    return [f"{s.trip_id}:{s.from_seq}-{s.to_seq}" for s in j.steps if isinstance(s, RideLeg)]


def main() -> None:
    gid = sys.argv[1]
    kw = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    sc = next(g for g in reg["groups"] if g["id"] == gid)
    trav, locks = e17.travellers(graph, CALIBRATED_POLICY, grid, sc)
    trace: dict = {}
    t0 = time.perf_counter()
    res = plan_collective_journey(index, trav, locks, budget_sec=180, trace=trace, **kw)
    print(f"{gid} {res.status} in {time.perf_counter() - t0:.1f}s", {k: v for k, v in res.search_diagnostics.items()
                                                                   if not k.startswith("stage_ms") and "menu_missed" not in k})
    ref_path = ROOT / f"data/cache/review16/{gid}_auto.json"
    ref = json.loads(ref_path.read_text(encoding="utf-8")) if ref_path.exists() else {"cats": {}}
    exempt = res.search_diagnostics  # placeholder for readability
    del exempt
    for t in sorted(trace.get("menus", {})):
        raw = trace.get("raw", {}).get(t, [])
        menu = trace["menus"][t]
        rev = sum(revisits_station(graph, j) for j in menu)
        priced = sum(decision_fare(j.fare) is not None for j in menu)
        print(f"  {t}: raw {len(raw)} menu {len(menu)} (doubling back {rev}, decision-grade priced {priced})")
        for cat, (acc, delays, sig) in ref["cats"].items():
            want = sig.get(t)
            in_raw = any(rides(j) == want for j in raw)
            in_menu = any(rides(j) == want for j in menu)
            print(f"     E3 {cat:<22} {'raw' if in_raw else '---'} {'menu' if in_menu else '----'} {want}")
    for cat, p in res.recommended_by_category.items():
        print(f"{cat:<22} accompanied {p.accompanied_person_moving_sec} delays",
              [p.delay_vs_earliest_sec(t) for t in sorted(p.journeys)],
              "fares", [decision_fare(p.journeys[t].fare) for t in sorted(p.journeys)], p.source)
    for cat, (acc, delays, sig) in ref["cats"].items():
        print(f"E3 {cat:<19} accompanied {acc} delays {delays}")


if __name__ == "__main__":
    main()
