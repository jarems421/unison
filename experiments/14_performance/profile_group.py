"""Profile one registered group: stage clock plus the hottest functions (cProfile).

Usage: python experiments/14_performance/profile_group.py G25 [--budget 90] [--top 25]
Profiles run under cProfile overhead (roughly 2x); compare stage shares, not absolute times.
"""

from __future__ import annotations

import argparse
import cProfile
import io
import json
from pathlib import Path
import pstats
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("g12", ROOT / "experiments/12_group_benchmark/run.py")
g12 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g12)  # type: ignore[union-attr]

from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("groups", nargs="+")
    ap.add_argument("--budget", type=float, default=90.0)
    ap.add_argument("--top", type=int, default=22)
    ap.add_argument("--menu-search", default="auto")
    args = ap.parse_args()
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    warm = next(g for g in reg["groups"] if g["id"] == "G02")  # pay lazy index setup outside the profile
    plan_collective_journey(index, *g12.travellers(graph, CALIBRATED_POLICY, grid, warm), budget_sec=60)
    for gid in args.groups:
        sc = next(g for g in reg["groups"] if g["id"] == gid)
        trav, locks = g12.travellers(graph, CALIBRATED_POLICY, grid, sc)
        prof = cProfile.Profile()
        prof.enable()
        res = plan_collective_journey(index, trav, locks, budget_sec=args.budget, menu_search=args.menu_search)
        prof.disable()
        stages = {k[9:]: v for k, v in res.search_diagnostics.items() if k.startswith("stage_ms_")}
        print(f"== {gid} {sc['pattern']} k={len(trav)} status={res.status} "
              f"stopped={res.search_diagnostics.get('stopped_in_stage')}")
        print("   stage ms:", json.dumps(stages))
        print("   counters:", {k: v for k, v in res.search_diagnostics.items()
                                if k in ("menu_product_size", "replay_checked", "split_tree_pareto_outcomes",
                                         "split_tree_banned_splits", "split_tree_backtrack_iterations")})
        for order in ("tottime", "cumulative"):
            s = io.StringIO()
            pstats.Stats(prof, stream=s).sort_stats(order).print_stats(args.top)
            lines = [ln for ln in s.getvalue().splitlines() if ln.strip() and ("{" in ln or ".py" in ln)]
            print(f"   top by {order}:")
            for ln in lines[:args.top]:
                print("     ", ln.strip()[:150])


if __name__ == "__main__":
    main()
