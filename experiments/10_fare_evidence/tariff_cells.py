"""Experiment 10b: verify each fare-table cell against TfL's official fares (roadmap 3C).

The engine prices a rail journey from the zones it spans and the operators it uses. Most cells
were "entered from memory" (fares.py). This samples station pairs per cell *from the timetable*,
not from the benchmark (which stays for evaluation):

* for every Underground/DLR/Elizabeth/Overground trip (TfL rail) and every National Rail trip,
  each pair of calls whose intermediate calls all lie within the endpoints' zone span, so the
  default route the train itself takes cannot pass through Zone 1 unless the cell starts there;
* single-zone endpoint stations only; two pairs per (class, min zone, max zone) cell, chosen by
  seeded random draw;
* FareTo's default route, adult PAYG, off-peak and peak.

A cell whose samples agree is verified; a cell whose samples differ is not a single fare.
Usage (repository root, v9 snapshot):  python experiments/10_fare_evidence/tariff_cells.py --fetch
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))
sys.path.insert(0, str(ROOT / "experiments/10_fare_evidence"))

from unison.fares import _stop_zones  # noqa: E402
from unison.ingestion.london import TransferPolicy  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("fare_run", ROOT / "experiments/10_fare_evidence/run.py")
fare_run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fare_run)  # type: ignore[union-attr]

HERE = Path(__file__).resolve().parent
SEED = 20261218
PER_CELL = 2
TFL_RAIL = {"underground", "dlr", "elizabeth-line", "overground"}


def station(graph, stop_id: str) -> str:
    st = graph.stops[stop_id]
    return st.parent_station or stop_id


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    graph = load_london_graph(TransferPolicy(), verbose=False)
    cells: dict[tuple[str, int, int], set[tuple[str, str]]] = defaultdict(set)
    for trip in graph.trips.values():
        cls = "tfl-rail" if trip.mode in TFL_RAIL else ("national-rail" if trip.mode == "national-rail" else None)
        if cls is None:
            continue
        zones = [_stop_zones(graph, c.stop_id) for c in trip.calls]
        for i in range(len(trip.calls)):
            if len(zones[i]) != 1 or not trip.calls[i].pickup_allowed:
                continue
            lo_seen = hi_seen = zones[i][0]
            for j in range(i + 1, len(trip.calls)):
                if not zones[j]:
                    break
                lo_seen, hi_seen = min(lo_seen, min(zones[j])), max(hi_seen, max(zones[j]))
                if len(zones[j]) != 1 or not trip.calls[j].dropoff_allowed:
                    continue
                a, b = sorted((zones[i][0], zones[j][0]))
                if (lo_seen, hi_seen) != (a, b) or a == b == 0:
                    continue
                o, d = station(graph, trip.calls[i].stop_id), station(graph, trip.calls[j].stop_id)
                if o != d:
                    cells[(cls, a, b)].add((o, d))
    rng = random.Random(SEED)
    rows = []
    for key in sorted(cells):
        for o, d in rng.sample(sorted(cells[key]), min(PER_CELL, len(cells[key]))):
            rs = fare_run.routes(fare_run.fareto(o, d, args.fetch))
            default = next((r for r in rs if r["default"]), None)
            rows.append({"class": key[0], "zones": [key[1], key[2]], "origin": o, "destination": d,
                         "off_peak": default and default["off_peak"], "peak": default and default["peak"],
                         "alternatives": [(r["description"], r["off_peak"], r["peak"]) for r in rs if not r["default"]]})
    table = {}
    for r in rows:
        k = f"{r['class']} {r['zones'][0]}-{r['zones'][1]}"
        table.setdefault(k, set()).add((r["off_peak"], r["peak"]))
    verified = {k: sorted(v)[0] for k, v in table.items() if len(v) == 1 and None not in next(iter(v))}
    varies = {k: sorted(v, key=str) for k, v in table.items() if len(v) > 1}
    out = HERE / "results" / "tariff_cells.json"
    out.write_text(json.dumps({"experiment": "10b_tariff_cells", "graph_version": graph.graph_version, "seed": SEED,
                               "verified": verified, "varies": {k: [list(x) for x in v] for k, v in varies.items()},
                               "rows": rows}, indent=1), encoding="utf-8")
    print("verified:")
    for k, v in sorted(verified.items()):
        print(f"  {k}: off-peak {v[0]} peak {v[1]}")
    print("varies:", json.dumps({k: [list(x) for x in v] for k, v in varies.items()}))
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
