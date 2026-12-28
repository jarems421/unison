"""Read-only recount of Experiment 14's immutable records (P0 fallback path).

Reproduces the review's evidence boundary from the saved rows alone: completion within the
120 s budget for the corrected baseline (b4d833e) and Engineering 4 (a427739), the groups
whose category winners changed between the two (union of categories per completed pair), and
the category counts per run. Fields the legacy rows never recorded (walk identity, exits,
links, unique replay members, DP transitions, Pareto sizes) are reported as unavailable.

Usage (repository root):  python experiments/17_engineering_4_5/legacy.py
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ledger import ROOT, censored_quantile  # noqa: E402

E14 = ROOT / "experiments/14_performance/results/attempts.jsonl"
UNAVAILABLE = ("walk and exit actions", "stay-aboard links", "per-person comparator ties", "DP transitions",
               "Pareto sizes", "lock expansions", "process CPU model")


def run(rows: list[dict], label: str, variant: str = "default") -> dict[str, dict]:
    sel = [r for r in rows if r["label"] == label and r["variant"] == variant]
    by = {r["group"]: r for r in sel}
    assert len(sel) == len(by) == 30, (label, variant, len(sel), len(by))
    return by


def changed_groups(a: dict[str, dict], b: dict[str, dict]) -> dict[str, list[str]]:
    """Groups both runs completed whose status or any category's ride signature differs, with
    the categories that differ (a category present in only one run counts as a difference)."""
    out = {}
    for g in sorted(a):
        if a[g]["ended"] != "completed" or b[g]["ended"] != "completed":
            continue
        u, v = a[g]["categories"], b[g]["categories"]
        diff = [c for c in sorted(u.keys() | v.keys()) if u.get(c, {}).get("signature") != v.get(c, {}).get("signature")]
        if diff or a[g]["status"] != b[g]["status"]:
            out[g] = diff
    return out


def summary(by: dict[str, dict]) -> dict:
    walls = [r["wall_ms"] / 1000 if r["ended"] == "completed" else None for r in by.values()]
    budget = next(iter(by.values()))["budget_sec"]
    cats = Counter(c for r in by.values() for c in r["categories"])
    return {"completed": sum(r["ended"] == "completed" for r in by.values()), "groups": len(by),
            "statuses": dict(Counter(r["status"] for r in by.values())),
            "p50": censored_quantile(walls, 0.5, budget), "p90": censored_quantile(walls, 0.9, budget),
            "max": censored_quantile(walls, 1.0, budget), "categories": dict(sorted(cats.items())),
            "category_entries": sum(cats.values()),
            "replay_ok": sum(c["replay_ok"] for r in by.values() for c in r["categories"].values())}


def main() -> None:
    rows = [json.loads(x) for x in E14.read_text(encoding="utf-8").splitlines()]
    base, opt = run(rows, "final-baseline"), run(rows, "final-optimised")
    rep = run(rows, "final-optimised", "repeat-2")
    for name, by in (("final-baseline (b4d833e)", base), ("final-optimised (a427739)", opt),
                     ("final-optimised:repeat-2", rep)):
        print(name, json.dumps(summary(by)))
    changed = changed_groups(base, opt)
    print("changed groups (completed pairs, union of categories):", len(changed), json.dumps(changed))
    paired = [g for g in base if base[g]["ended"] == opt[g]["ended"] == "completed"]
    ratio = statistics.median(base[g]["cpu_ms"] / opt[g]["cpu_ms"] for g in paired)
    print(f"paired completed: {len(paired)}; median per-pair CPU ratio {ratio:.3f}")
    print("repeat vs optimised changed:", json.dumps(changed_groups(opt, rep)))
    print("unavailable in legacy rows:", ", ".join(UNAVAILABLE))


if __name__ == "__main__":
    main()
