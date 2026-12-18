"""Experiment 06: targeted London traces after the Engineering 2 integrity fixes.

Reruns only S1 (reference case, fragile Canada Water change), S4 (tied baselines and the
fare comparison) and S5 (no worthwhile shared route) from Experiment 04, plus one strict
companion request on S1, on the rebuilt v6 snapshot. Each result is replayed independently,
and the before/after table is built against Experiment 04's saved results (the "before").

Usage (repository root, snapshot built with `python -m unison.cli build`):
    python experiments/06_journey_integrity/run_traces.py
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

from run_validation import travellers_for  # noqa: E402

from unison.ingestion.london import TransferPolicy  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import CompanionConstraint, RideLeg, format_clock_hhmm  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.validation import replay_plan  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP04 = ROOT / "experiments/04_london_collective_validation"


def legs(graph, j) -> list[str]:
    return [f"{s.line_name} {graph.stops[s.from_stop_id].name} {format_clock_hhmm(s.departure_sec)} -> "
            f"{graph.stops[s.to_stop_id].name} {format_clock_hhmm(s.arrival_sec)}"
            for s in j.steps if isinstance(s, RideLeg)]


def summarise(graph, res, reqs, locks=(), default_same_stop_sec: int | None = None) -> dict:
    """Result summary with every category replayed independently under the same companion
    requirements and detour deadlines the planner used (corrected in Engineering 2.1: the
    first version replayed without them, so it could not catch a lock or deadline breach)."""
    deadlines = {t: res.baselines[t].arrival_sec + reqs[t].max_detour_sec for t in res.baselines}
    extra = {} if default_same_stop_sec is None else {"default_same_stop_sec": default_same_stop_sec}
    out = {
        "status": res.status,
        "conflicts": list(res.conflicts),
        "coverage_limits": res.coverage.get("limits", []),
        "diagnostics": {k: v for k, v in res.search_diagnostics.items() if not k.startswith("menu_missed")},
        "baselines": {t: {"arrive": format_clock_hhmm(j.arrival_sec),
                          "fare_pence": j.fare.amount_pence if j.fare else None, "legs": legs(graph, j)}
                      for t, j in sorted(res.baselines.items())},
        "categories": {},
    }
    for cat, p in res.recommended_by_category.items():
        rep = replay_plan(graph, reqs, p, tuple(locks), deadlines, **extra)
        out["categories"][cat] = {
            "replay_ok": rep.ok,
            "replay_reasons": list(rep.reasons[:3]),
            "accompanied_min": round(p.accompanied_person_moving_sec / 60, 1),
            "explanation": p.explanation,
            "source": p.source,
            "people": {
                t: {
                    "arrive": format_clock_hhmm(c.arrive_sec),
                    "extra_min": round(c.extra_time_sec / 60, 1),
                    "fare_pence": c.fare_pence,
                    "baseline_fare_pence": c.baseline_fare_pence,
                    "saving_pence": c.saving_pence,
                    "tied_baseline_fares": list(c.baseline_tie_fares),
                    "companions": list(c.companions),
                    "shared_min": round(c.shared_moving_sec / 60, 1),
                    "tightest_connection": list(c.tightest_connection) if c.tightest_connection else None,
                    "fragile": c.fragile,
                    "fragile_connections": [list(x) for x in getattr(c, "fragile_connections", ())],
                    "tied_baselines_unpriced": c.baseline_ties_unpriced,
                    "cheaper_solo": list(c.cheaper_solo) if getattr(c, "cheaper_solo", None) else None,
                    "legs": legs(graph, p.journeys[t]),
                }
                for t, c in sorted(p.comparison.items())
            },
        }
    return out


def before(sid: str) -> dict:
    saved = json.loads((EXP04 / "results/validation_summary.json").read_text(encoding="utf-8"))
    row = next(s for s in saved["scenarios"] if s["id"].startswith(sid))
    return {
        "status": row["status"],
        "baselines": {t: {"arrive": b["arrive"], "fare_pence": b["fare_pence"]} for t, b in row["baselines"].items()},
        "categories": {c: {"accompanied_min": p["accompanied_min"], "delays_min": p["delays_min"],
                           "total_fare_pence": p["total_fare_pence"]} for c, p in row["recommended"].items()},
        "planner_seconds": row["planner_seconds"],
    }


def main() -> None:
    spec = json.loads((EXP04 / "scenarios.json").read_text(encoding="utf-8"))
    policy = TransferPolicy()
    graph = load_london_graph(policy)
    index = CompiledTimetableIndex.build(graph)
    report = {"experiment": "06_journey_integrity", "graph_version": graph.graph_version,
              "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "traces": []}
    runs = [("S1", ()), ("S4", ()), ("S5", ()), ("S1", (CompanionConstraint(("A", "B"), min_shared_sec=1200),))]
    for sid, locks in runs:
        sc = next(s for s in spec["scenarios"] if s["id"].startswith(sid))
        trav = travellers_for(graph, sc, spec["max_detour_min"], policy)
        reqs = {t.traveller_id: t for t in trav}
        t0 = time.perf_counter()
        res = plan_collective_journey(index, trav, locks)
        elapsed = round(time.perf_counter() - t0, 2)
        name = sid + (" lock A+B >= 20 min" if locks else "")
        print(f"== {name}: {res.status} in {elapsed}s", flush=True)
        after = summarise(graph, res, reqs, locks, index.default_same_stop_transfer_sec)
        report["traces"].append({"id": name, "planner_seconds": elapsed, "after": after,
                                 "before": None if locks else before(sid)})
    # Product planner once on every Experiment 04 scenario: replay gate, statuses, timing
    report["sweep"] = []
    for sc in spec["scenarios"]:
        trav = travellers_for(graph, sc, spec["max_detour_min"], policy)
        t0 = time.perf_counter()
        res = plan_collective_journey(index, trav)
        elapsed = round(time.perf_counter() - t0, 2)
        bal = res.recommended_by_category.get("Balanced")
        report["sweep"].append({
            "id": sc["id"], "status": res.status, "planner_seconds": elapsed,
            "replay_checked": res.search_diagnostics.get("replay_checked"),
            "replay_rejected": res.search_diagnostics.get("replay_rejected"),
            "split_tree_reconstruction_errors": res.search_diagnostics.get("split_tree_reconstruction_errors"),
            "balanced": None if bal is None else {
                t: {"extra_min": round(c.extra_time_sec / 60, 1), "saving_pence": c.saving_pence,
                    "fragile": c.fragile, "shared_min": round(c.shared_moving_sec / 60, 1)}
                for t, c in bal.comparison.items()},
        })
        print(f"   sweep {sc['id'][:3]}: {res.status} {elapsed}s replay "
              f"{res.search_diagnostics.get('replay_checked')}/{res.search_diagnostics.get('replay_rejected')}", flush=True)
    out = HERE / "results/traces.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
