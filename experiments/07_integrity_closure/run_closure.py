"""Experiment 07: London reruns after the Engineering 2.1 integrity closure.

Reruns Experiment 06's traces (S1, S4, S5, S1 with a strict 20-minute companion requirement)
and the product planner once on every Experiment 04 scenario, on the rebuilt v7 snapshot.
Every category winner, not only Balanced, is replayed independently with the companion
requirements and detour deadlines the planner used. "Before" is Experiment 06's saved result
(Engineering 2 code), compared category by category and person by person.

Usage (repository root, snapshot built with `python -m unison.cli build`):
    python experiments/07_integrity_closure/run_closure.py
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/04_london_collective_validation"))
sys.path.insert(0, str(ROOT / "experiments/06_journey_integrity"))

from run_traces import summarise  # noqa: E402
from run_validation import travellers_for  # noqa: E402

from unison.ingestion.london import TransferPolicy  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import CompanionConstraint  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP04 = ROOT / "experiments/04_london_collective_validation"
EXP06 = ROOT / "experiments/06_journey_integrity/results/traces.json"
PERSON_FIELDS = ("arrive", "extra_min", "fare_pence", "baseline_fare_pence", "saving_pence", "shared_min",
                 "fragile", "legs")


def diff_categories(before: dict, after: dict) -> list[str]:
    """Human-readable per-category, per-person differences between two summaries."""
    out = []
    for cat in sorted(set(before) | set(after)):
        b, a = before.get(cat), after.get(cat)
        if b is None or a is None:
            out.append(f"{cat}: {'added' if b is None else 'removed'}")
            continue
        for t in sorted(set(b["people"]) | set(a["people"])):
            pb, pa = b["people"].get(t, {}), a["people"].get(t, {})
            changed = [f"{k} {pb.get(k)} -> {pa.get(k)}" for k in PERSON_FIELDS if pb.get(k) != pa.get(k)]
            if changed:
                out.append(f"{cat} {t}: " + "; ".join(changed))
    return out


def main() -> None:
    spec = json.loads((EXP04 / "scenarios.json").read_text(encoding="utf-8"))
    prior = json.loads(EXP06.read_text(encoding="utf-8"))
    policy = TransferPolicy()
    graph = load_london_graph(policy)
    index = CompiledTimetableIndex.build(graph)
    report = {"experiment": "07_integrity_closure", "graph_version": graph.graph_version,
              "before_graph_version": prior["graph_version"],
              "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "snapshot": {"in_seat_links": sum(len(v) for v in graph.in_seat_links.values()),
                           "prohibited_transfers": len(graph.prohibited_transfers),
                           "ingestion_exceptions": dict(sorted(graph.ingestion_exceptions.items()))},
              "traces": [], "sweep": []}

    runs = [("S1", ()), ("S4", ()), ("S5", ()), ("S1", (CompanionConstraint(("A", "B"), min_shared_sec=1200),))]
    for sid, locks in runs:
        sc = next(s for s in spec["scenarios"] if s["id"].startswith(sid))
        trav = travellers_for(graph, sc, spec["max_detour_min"], policy)
        reqs = {t.traveller_id: t for t in trav}
        t0 = time.perf_counter()
        res = plan_collective_journey(index, trav, locks)
        elapsed = round(time.perf_counter() - t0, 2)
        name = sid + (" lock A+B >= 20 min" if locks else "")
        after = summarise(graph, res, reqs, locks, index.default_same_stop_transfer_sec)
        before = next(t for t in prior["traces"] if t["id"] == name)["after"]
        changes = diff_categories(before["categories"], after["categories"])
        if before["status"] != after["status"]:
            changes.insert(0, f"status {before['status']} -> {after['status']}")
        report["traces"].append({"id": name, "planner_seconds": elapsed, "after": after, "changes": changes})
        print(f"== {name}: {res.status} in {elapsed}s, {len(changes)} change(s)", flush=True)
        for c in changes:
            print("   ", c, flush=True)

    prior_sweep = {row["id"]: row for row in prior["sweep"]}
    for sc in spec["scenarios"]:
        trav = travellers_for(graph, sc, spec["max_detour_min"], policy)
        reqs = {t.traveller_id: t for t in trav}
        t0 = time.perf_counter()
        res = plan_collective_journey(index, trav)
        elapsed = round(time.perf_counter() - t0, 2)
        after = summarise(graph, res, reqs, (), index.default_same_stop_transfer_sec)
        old = prior_sweep.get(sc["id"], {})
        old_bal, new_bal = old.get("balanced"), after["categories"].get("Balanced")
        bal_changes = []
        if old_bal is not None and new_bal is not None:
            for t in sorted(set(old_bal) | set(new_bal["people"])):
                o, n = old_bal.get(t, {}), new_bal["people"].get(t, {})
                bal_changes += [f"Balanced {t}: {k} {o.get(k)} -> {n.get(k)}"
                                for k in ("extra_min", "saving_pence", "fragile", "shared_min") if o.get(k) != n.get(k)]
        elif (old_bal is None) != (new_bal is None):
            bal_changes.append(f"Balanced {'added' if old_bal is None else 'removed'}")
        row = {
            "id": sc["id"], "status": res.status, "status_before": old.get("status"), "planner_seconds": elapsed,
            "replay_checked": res.search_diagnostics.get("replay_checked"),
            "replay_rejected": res.search_diagnostics.get("replay_rejected"),
            "replay_reasons": {k: v for k, v in res.search_diagnostics.items() if k.startswith("replay_reason")},
            "categories_replay_ok": all(c["replay_ok"] for c in after["categories"].values()),
            "balanced_changes": bal_changes,
            "categories": after["categories"],
        }
        report["sweep"].append(row)
        print(f"   sweep {sc['id'][:3]}: {old.get('status')} -> {res.status} {elapsed}s replay "
              f"{row['replay_checked']}/{row['replay_rejected']} categories ok {row['categories_replay_ok']} "
              f"Balanced changes {len(bal_changes)}", flush=True)
        for c in bal_changes:
            print("   ", c, flush=True)

    out = HERE / "results/closure.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
