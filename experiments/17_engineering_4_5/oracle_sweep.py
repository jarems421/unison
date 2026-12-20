"""Compare the planner with the independent oracle on a registered synthetic pool (P1).

For every scenario: oracle status (complete, aborted and why, unsupported), planner status, and
each mismatch class separately: invalid returned plan (not a physical path, wrong outcome),
inadmissible plan (breaks the history policy or a lock), false proof, false unreachability,
wrong instruction (someone told to alight who stays aboard, etc.), useful sharing dismissed, and
recall of the oracle's nondominated outcome vectors. The first failures of each class are
shrunk to a minimal scenario. An aborted enumeration is unscored.

Usage (repository root):
    python experiments/17_engineering_4_5/oracle_sweep.py --pool training --label p1
    python experiments/17_engineering_4_5/oracle_sweep.py --pool regression --archive   # expected results
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(HERE)]

import oracle_events as oracle  # noqa: E402
import pools  # noqa: E402
from scenario_adapter import compare, shrink  # noqa: E402

CLASSES = ("invalid", "inadmissible", "false_proof", "false_unreachable", "wrong_instructions", "dismissed_useful")
ARCHIVE = ROOT / "tests/fixtures/oracle_regression.json"


def bad(rep: dict, cls: str) -> bool:
    v = rep.get(cls)
    return bool(v)


def summary_of(o) -> dict:
    return {"complete": o.complete, "reason": o.reason, "unsupported": o.unsupported, "earliest": o.earliest,
            "physical": o.physical, "admissible": len(o.admissible), "front": sorted(map(list, o.front)),
            "eliminated": dict(sorted(o.eliminated.items())), "invalid_links": o.invalid_links}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", default="training", choices=sorted(pools.SYNTHETIC))
    ap.add_argument("--label", default="sweep")
    ap.add_argument("--family", default="tiny")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--shrink", type=int, default=3, help="shrink this many failures per class")
    ap.add_argument("--archive", action="store_true", help="write the oracle's expected results (regression pool)")
    ap.add_argument("--planner-kw", default="{}")
    args = ap.parse_args()
    raws = [r for r in pools.scenarios(args.pool) if r["id"].startswith(args.family)]
    if args.limit:
        raws = raws[:args.limit]
    if args.archive:
        # one file for every family of the pool (tests/test_oracle_archive.py reads it)
        out = {r["id"]: summary_of(oracle.solve(r)) for r in raws}
        held = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
        if held.get("pool") != args.pool:
            held = {"pool": args.pool, "families": {}}
        held["families"][args.family] = out
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVE.write_text(json.dumps(held, indent=0, sort_keys=True), encoding="utf-8")
        print(f"archived {len(out)} expected oracle results ({args.family}) to {ARCHIVE}")
        return
    kw = json.loads(args.planner_kw)
    counts: Counter = Counter()
    recall_num = recall_den = 0
    failures: dict[str, list] = {c: [] for c in CLASSES}
    rows = []
    t0 = time.perf_counter()
    for raw in raws:
        t = time.perf_counter()
        try:
            rep = compare(raw, **kw)
        except Exception as exc:  # noqa: BLE001 - a crash is a finding, recorded and counted
            counts["planner_exception"] += 1
            rows.append({"id": raw["id"], "exception": f"{type(exc).__name__}: {exc}"})
            continue
        rep["seconds"] = round(time.perf_counter() - t, 3)
        counts["scenarios"] += 1
        counts[f"status:{rep['status']}"] += 1
        if rep["oracle_unsupported"]:
            counts["oracle_unsupported"] += 1
        elif not rep["oracle_complete"]:
            counts["oracle_aborted"] += 1
        else:
            counts["scored"] += 1
            recall_den += len(rep["front"])
            recall_num += len(rep["front"]) - len(rep["missing"])
            if rep["missing"]:
                counts["recall_miss_scenarios"] += 1
        for c in CLASSES:
            if bad(rep, c):
                counts[c] += 1
                failures[c].append(raw)
        rows.append({k: rep[k] for k in ("id", "status", "oracle_complete", "oracle_unsupported", "physical",
                                         "admissible", "missing", "found", "seconds", *CLASSES)})
    shrunk = {}
    for c, raws_c in failures.items():
        for raw in raws_c[:args.shrink]:
            small = shrink(raw, lambda r, c=c: bad(compare(r, **kw), c))
            shrunk.setdefault(c, []).append(small)
    result = {"pool": args.pool, "family": args.family, "label": args.label, "counts": dict(sorted(counts.items())),
              "recall": [recall_num, recall_den], "seconds": round(time.perf_counter() - t0, 1), "rows": rows,
              "shrunk": shrunk}
    out = HERE / "results" / f"oracle_{args.pool}_{args.family}_{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=0, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("pool", "family", "label", "counts", "recall", "seconds")}, indent=1))
    for c, xs in shrunk.items():
        for x in xs:
            print(c, json.dumps({k: x[k] for k in ("id", "trips", "changes", "links", "people", "locks")}))


if __name__ == "__main__":
    main()
