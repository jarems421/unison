"""Experiment 15: do recommended plans survive slower changes, with the chosen rides held fixed?

Reads Experiment 14 records (each category's replayed spare seconds at every change and at
every change where someone joins a companion, plus each member's own baseline journey) and
asks, for a uniform extra delay `d` added to every change at once:

- member: every one of the member's changes still has at least `d` spare;
- plan: every member survives;
- meeting: every join still has at least `d` spare (the party still meets as planned).

Scenarios, not probabilities: no delay distribution is assumed, and a member who misses a
change is counted as failing even if a later service would still get them there. The
baselines are each member's own earliest journey, so the comparison shows whether travelling
together costs robustness. Only plans that replayed are counted.

Usage (repository root): python experiments/15_robustness/analyse.py final-optimised [final-baseline ...]
"""

from __future__ import annotations

import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
ATTEMPTS = ROOT / "experiments/14_performance/results/attempts.jsonl"
DELAYS = (60, 120, 180, 300)
CATEGORIES = ("Balanced", "Fastest", "Maximum Time Together", "Cheapest")
WEAK = {"estimated", "assumed", "uncertain"}


def latest(run: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in ATTEMPTS.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        name = rec["label"] + ("" if rec.get("variant", "default") == "default" else f":{rec['variant']}")
        if name == run and (rec["group"] not in out or rec["executed_at_utc"] >= out[rec["group"]]["executed_at_utc"]):
            out[rec["group"]] = rec
    return out


def rows_for(recs: dict[str, dict], cat: str | None):
    """(per-member spare lists, per-plan member spare lists, per-plan join spares)."""
    members, plans, joins = [], [], []
    for rec in recs.values():
        if cat is None:  # baselines of groups that produced a shared plan
            if not rec["categories"]:
                continue
            spares = [[s for s, _ in v] for v in rec["baseline_spares"].values()]
            members += spares
            plans.append(spares)
            continue
        c = rec["categories"].get(cat)
        if not c or not c["replay_ok"]:
            continue
        spares = [[s for s, _ in p["spares"]] for p in c["people"].values()]
        members += spares
        plans.append(spares)
        joins.append(c["join_spares"])
    return members, plans, joins


def share(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "-"


def report(run: str) -> None:
    recs = latest(run)
    print(f"## {run}: {len(recs)} groups\n")
    print("| Plans | Members | Changes (weak) | Median tightest spare | "
          + " | ".join(f"+{d // 60} min: members / plans / meetings" for d in DELAYS) + " |")
    print("|---|---|---|---|" + "---|" * len(DELAYS))
    for cat in (*CATEGORIES, None):
        members, plans, joins = rows_for(recs, cat)
        if not plans:
            continue
        changes = [s for m in members for s in m]
        weak = 0
        for rec in recs.values():
            if cat is None:
                if rec["categories"]:
                    weak += sum(c in WEAK for v in rec["baseline_spares"].values() for _, c in v)
            elif rec["categories"].get(cat) and rec["categories"][cat]["replay_ok"]:
                weak += sum(c in WEAK for p in rec["categories"][cat]["people"].values() for _, c in p["spares"])
        tight = [min(m) for m in members if m]
        cells = []
        for d in DELAYS:
            mem = sum(all(s >= d for s in m) for m in members)
            pl = sum(all(all(s >= d for s in m) for m in p) for p in plans)
            with_joins = [j for j in joins if j]
            meet = sum(all(s >= d for s in j) for j in with_joins)
            cells.append(f"{share(mem, len(members))} / {share(pl, len(plans))} / "
                         f"{share(meet, len(with_joins)) if cat else 'n/a'}")
        median = f"{statistics.median(tight) / 60:.1f} min" if tight else "no changes"
        print(f"| {cat or 'Own journeys (baselines)'} ({len(plans)}) | {len(members)} | {len(changes)} ({weak}) | "
              f"{median} | " + " | ".join(cells) + " |")
    print()


if __name__ == "__main__":
    for run in sys.argv[1:] or ["final-optimised"]:
        report(run)
