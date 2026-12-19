"""Experiment 11b: Unison's interchange allowances against TfL's planner (roadmap 3B).

Every change between two vehicles in the TfL journeys of Experiment 09 gives two facts:

* TfL's stated walk (its walking legs between the two vehicles, whole minutes), and
* the scheduled gap TfL accepted (arrival to next departure), an upper bound on its allowance.

TfL's allowances were recalibrated against Wi-Fi movement data at 55 stations (TfL PN-132,
2019), so they are the best available evidence for station changes in London, though still
a planner's model and not a measurement of any one passenger.

For each change, Unison's allowance is the `board_after_sec` of its edges between the two
stations' stops (min and max when several platforms pair up). The comparison classifies:

* `optimistic`: Unison allows less than TfL's stated walk (Unison may promise a change TfL
  considers too tight);
* `conservative`: Unison needs more than TfL's accepted gap (Unison forbids a connection TfL
  makes);
* `missing`: Unison has no edge between the two places at all;
* `consistent`: otherwise.

Usage (repository root, after Experiment 09):
    python experiments/11_walking_interchange/interchanges.py [--policy calibrated]
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))

from run import policy_named  # noqa: E402  (Experiment 09)
from unison.ingestion.snapshot import load_london_graph  # noqa: E402

HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "experiments/09_tfl_comparator/results/tfl_interchanges.json"


def resolve(graph, code: str | None) -> list[str]:
    if not code:
        return []
    try:
        return graph.resolve_query_stops(code)
    except Exception:  # noqa: BLE001 - an unknown TfL id simply has no Unison stops
        return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="baseline")
    args = ap.parse_args()
    graph = load_london_graph(policy_named(args.policy), verbose=False)
    changes = json.loads(SOURCE.read_text(encoding="utf-8"))
    rows = []
    for c in changes:
        us, vs = resolve(graph, c["from"]), resolve(graph, c["to"])
        if not us or not vs:
            rows.append({**c, "verdict": "unmapped"})
            continue
        vset = set(vs)
        edges = [e for u in us for e in graph.transfer_options(u, 60) if e.to_stop_id in vset]
        if not edges:
            rows.append({**c, "verdict": "missing", "same_station": c["from"] == c["to"]})
            continue
        lo = min(e.board_after_sec for e in edges)
        hi = max(e.board_after_sec for e in edges)
        provs = sorted({f"{e.provenance}/{e.certainty}" for e in edges})
        tfl_walk = c["walk_min"] * 60
        gap = c["gap_min"] * 60 + 59  # TfL times are whole minutes
        if lo < tfl_walk:
            verdict = "optimistic"
        elif lo > gap:
            verdict = "conservative"
        else:
            verdict = "consistent"
        rows.append({**c, "verdict": verdict, "unison_min_sec": lo, "unison_max_sec": hi, "unison_provenance": provs,
                     "same_station": c["from"] == c["to"]})

    def key(r):
        return r.get("unison_provenance", ["-"])[0].split("/")[0] if r.get("unison_provenance") else r["verdict"]

    by_prov = defaultdict(Counter)
    for r in rows:
        by_prov[key(r)][r["verdict"]] += 1
    walks = defaultdict(list)
    for r in rows:
        if r["verdict"] in ("optimistic", "conservative", "consistent") and r["walk_min"]:
            walks[key(r)].append((r["walk_min"] * 60, r["unison_min_sec"]))
    walk_stats = {k: {"n": len(v), "tfl_walk_median_sec": statistics.median(a for a, _ in v),
                      "unison_median_sec": statistics.median(b for _, b in v)} for k, v in walks.items()}
    stations = defaultdict(list)
    for r in rows:
        if r["verdict"] in ("optimistic", "conservative", "missing"):
            stations[(r["from_name"], r["to_name"])].append(r)
    worst = sorted(((len(v), k, Counter(x["verdict"] for x in v), v[0]) for k, v in stations.items()),
                   key=lambda t: -t[0])[:25]
    report = {"experiment": "11b_interchanges", "policy": args.policy, "graph_version": graph.graph_version,
              "changes": len(rows), "verdicts": dict(Counter(r["verdict"] for r in rows)),
              "verdicts_by_unison_provenance": {k: dict(v) for k, v in by_prov.items()},
              "walk_comparison_by_provenance": walk_stats,
              "recurring_disagreements": [
                  {"from": k[0], "to": k[1], "count": n, "verdicts": dict(vc),
                   "example": {f: ex.get(f) for f in ("from_lines", "to_lines", "walk_min", "gap_min",
                                                       "unison_min_sec", "unison_provenance")}}
                  for n, k, vc, ex in worst],
              "rows": rows}
    out = HERE / "results" / f"interchanges_{args.policy}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("changes", "verdicts", "verdicts_by_unison_provenance",
                                             "walk_comparison_by_provenance")}, indent=1))
    for d in report["recurring_disagreements"][:15]:
        print(d)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
