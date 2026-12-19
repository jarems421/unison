"""Experiment 11c: choose walking and station-access settings on the dev split only.

Compares Unison's product-model journeys (points with 800 m catchments) with TfL's cached
answers (Experiment 09) for the dev requests, for each combination of:

* walking: the Engineering 1 rule (straight line x 1.3) or the OSM fit (x 1.2 + 30 m, Exp. 11a);
* own-station access (entrance to platform at a point's own station): 0, 60, 120, 180, 240 s.

The held-out split is not read. The graph includes TfL planner interchange allowances when
`data/raw/tfl_interchanges.json` exists (schema v10).

Usage (repository root):  python experiments/11_walking_interchange/calibrate.py
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))

from run import classify, tfl_journeys, tfl_payload, unison_journey  # noqa: E402
from unison.ingestion.london import TransferPolicy, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import parse_hhmmss  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

HERE = Path(__file__).resolve().parent
WALKS = {"engineering1": TransferPolicy(walk_detour_factor=1.3, walk_fixed_m=0.0),
         "osm_fit": TransferPolicy(walk_detour_factor=1.2, walk_fixed_m=30.0)}
ACCESS = (0, 60, 120, 180, 240)


def main() -> None:
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    dev = [r for r in reg["individual"] if r["split"] == "dev"]
    date = reg["service_date"].replace("-", "")
    tfl = {}
    for r in dev:
        status, tj = tfl_journeys(tfl_payload(r, date, False), parse_hhmmss(r["depart"]) // 60)
        tfl[r["id"]] = (status, min(tj, key=lambda j: j["arr_min"]) if tj else None)
    results = []
    for walk_name, walk in WALKS.items():
        graph = load_london_graph(walk, verbose=False)
        index = CompiledTimetableIndex.build(graph)
        grid = boardable_grid(graph)
        for access in ACCESS:
            policy = replace(walk, own_station_access_sec=access)
            cls, deltas = [], []
            for r in dev:
                status, best = tfl[r["id"]]
                u = unison_journey(index, graph, r, "point", policy, grid)
                c = classify(u, status, best)
                cls.append(c)
                if u["status"] == "ok" and best:
                    deltas.append(u["arr_min"] - best["arr_min"])
            comparable = [c for c in cls if c in ("agree", "unison_earlier", "unison_later")]
            row = {"walk": walk_name, "own_station_access_sec": access, "n": len(comparable),
                   "agree_share": round(sum(c == "agree" for c in comparable) / max(1, len(comparable)), 3),
                   "earlier": sum(c == "unison_earlier" for c in comparable),
                   "later": sum(c == "unison_later" for c in comparable),
                   "mean_delta_min": round(statistics.mean(deltas), 2), "median_delta_min": statistics.median(deltas)}
            results.append(row)
            print(row, flush=True)
    best = max(results, key=lambda r: (r["agree_share"], -abs(r["mean_delta_min"])))
    out = HERE / "results" / "calibration_dev.json"
    out.write_text(json.dumps({"experiment": "11c_calibration_dev", "graph_version": graph.graph_version,
                               "split": "dev", "results": results, "chosen": best}, indent=1), encoding="utf-8")
    print("chosen:", best)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
