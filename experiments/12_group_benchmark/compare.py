"""Compare two Experiment 12 runs: which recommendations and per-person outcomes change.

Usage: python experiments/12_group_benchmark/compare.py calibrated plus60 [minus60 ...]
The first label is the reference.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def load(label: str) -> dict:
    return {r["id"]: r for r in json.loads((HERE / "results" / f"groups_{label}.json").read_text(encoding="utf-8"))["rows"]}


def main() -> None:
    ref_label, *others = sys.argv[1:]
    ref = load(ref_label)
    report = {"reference": ref_label, "runs": {}}
    for label in others:
        run = load(label)
        status_changes, plan_changes, outcome_changes = [], {}, {}
        for gid, a in ref.items():
            b = run.get(gid)
            if b is None:
                continue
            if a["status"] != b["status"]:
                status_changes.append(f"{gid}: {a['status']} -> {b['status']}")
            for cat in sorted(set(a["categories"]) | set(b["categories"])):
                ca, cb = a["categories"].get(cat), b["categories"].get(cat)
                if ca is None or cb is None:
                    plan_changes.setdefault(cat, []).append(f"{gid}: {'added' if ca is None else 'removed'}")
                    continue
                if ca["signature"] != cb["signature"]:
                    plan_changes.setdefault(cat, []).append(gid)
                for t, pa in ca["people"].items():
                    pb = cb["people"].get(t, {})
                    diff = {k: (pa.get(k), pb.get(k)) for k in ("extra_min", "saving_pence", "fragile") if pa.get(k) != pb.get(k)}
                    if diff:
                        outcome_changes.setdefault(cat, []).append(f"{gid} {t}: {diff}")
        both = [g for g in ref if g in run and "Balanced" in ref[g]["categories"] and "Balanced" in run[g]["categories"]]
        report["runs"][label] = {
            "status_changes": status_changes,
            "balanced_plan_changed": f"{len(plan_changes.get('Balanced', []))} of {len(both)}",
            "plan_changes_by_category": plan_changes,
            "person_outcome_changes_by_category": {k: len(v) for k, v in outcome_changes.items()},
            "examples": {k: v[:5] for k, v in outcome_changes.items()},
            "all_category_winners_replay": all(c["replay_ok"] for r in run.values() for c in r["categories"].values()),
        }
    out = HERE / "results" / f"compare_{ref_label}_vs_{'_'.join(others)}.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1)[:4000])
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
