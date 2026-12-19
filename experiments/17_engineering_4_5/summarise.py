"""Summarise and pair Experiment 17 attempts.

Per run (label[:variant]): completion within budget, statuses, censored nearest-rank p50/p90/max
of wall and CPU seconds, process high-water memory, category counts and replay. For two runs:
attempts are paired per group only when `ledger.pair` accepts them (the varied fields are named
on the command line), then per group: status change, each category's change in dated actions
and in outcomes (separately: a different action with an equal outcome is reported, not hidden),
per-person delay and fare changes, and paired CPU ratios.

Usage (repository root):
    python experiments/17_engineering_4_5/summarise.py
    python experiments/17_engineering_4_5/summarise.py --compare e4-control p0-instrumented --vary source_sha256
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ledger import Incomparable, censored_quantile, load, pair  # noqa: E402

LEDGER = HERE / "results" / "ledger.jsonl"


def runs(path: Path) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    for rec in load(path):
        name = rec["label"] + ("" if rec["variant"] == "default" else f":{rec['variant']}") + (
            f"#{rec['repeat']}" if rec.get("repeat", 1) != 1 else "")
        prev = out.setdefault(name, {}).get(rec["group"])
        if prev is None or rec["executed_at_utc"] >= prev["executed_at_utc"]:
            out[name][rec["group"]] = rec
    return out


def row(name: str, by: dict[str, dict]) -> str:
    recs = list(by.values())
    budget = recs[0]["budget_sec"]
    wall = [r["wall_ms"] / 1000 if r["ended"] == "completed" else None for r in recs]
    cpu = [r["cpu_ms"] / 1000 if r["ended"] == "completed" else None for r in recs]
    cats = Counter(c for r in recs for c in r["categories"])
    peak = max((r["memory_after"].get("peak_working_set_mb") or 0) for r in recs)
    rev = {r["code_revision"][:7] + ("+dirty" if r["code_dirty"] else "") for r in recs}
    return (f"| {name} | {', '.join(sorted(rev))} | {sum(r['ended'] == 'completed' for r in recs)}/{len(recs)} | "
            f"{censored_quantile(wall, .5, budget)} | {censored_quantile(wall, .9, budget)} | "
            f"{censored_quantile(wall, 1.0, budget)} | {censored_quantile(cpu, .5, budget)} | "
            f"{sum(w for w in wall if w is not None):.1f} | {peak:.0f} | "
            f"{', '.join(f'{k} {v}' for k, v in sorted(Counter(r['status'] for r in recs).items()))} | "
            f"{sum(cats.values())} ({cats.get('Cheapest', 0)} Cheapest) | "
            f"{sum(c['replay_ok'] for r in recs for c in r['categories'].values())} |")


def compare(a: dict[str, dict], b: dict[str, dict], vary: tuple[str, ...]) -> None:
    groups = sorted(set(a) & set(b))
    for g in groups:
        pair(a[g], b[g], vary)  # raises Incomparable on an uncontrolled difference
    done = [g for g in groups if a[g]["ended"] == b[g]["ended"] == "completed"]
    if done:
        ratios = [a[g]["cpu_ms"] / max(1, b[g]["cpu_ms"]) for g in done]
        print(f"paired completed {len(done)}/{len(groups)}; CPU ratio left/right median {statistics.median(ratios):.3f} "
              f"(min {min(ratios):.2f}, max {max(ratios):.2f}); total CPU {sum(a[g]['cpu_ms'] for g in done) / 1000:.1f} s"
              f" -> {sum(b[g]['cpu_ms'] for g in done) / 1000:.1f} s")
    changed = 0
    for g in groups:
        x, y = a[g], b[g]
        notes = []
        if x["status"] != y["status"]:
            notes.append(f"status {x['status']} -> {y['status']}")
        for cat in sorted(x["categories"].keys() | y["categories"].keys()):
            u, v = x["categories"].get(cat), y["categories"].get(cat)
            if u is None or v is None:
                notes.append(f"{cat}: {'added' if u is None else 'removed'}")
                continue
            same_actions = u["actions"] == v["actions"] if "actions" in u and "actions" in v else (
                u["signature"] == v["signature"])
            ou, ov = u.get("outcome"), v.get("outcome")
            if same_actions:
                continue
            if ou and ov:
                delays = {t: (ou["people"][t]["delay"], ov["people"][t]["delay"]) for t in ou["people"]
                          if ou["people"][t]["delay"] != ov["people"][t]["delay"]}
                fares = {t: (ou["people"][t]["fare"], ov["people"][t]["fare"]) for t in ou["people"]
                         if ou["people"][t]["fare"] != ov["people"][t]["fare"]}
                kind = "same outcome, different actions" if (ou["accompanied"], delays, fares) == (
                    ov["accompanied"], {}, {}) else "different outcome"
                notes.append(f"{cat}: {kind}; accompanied {ou['accompanied'] / 60:.1f} -> {ov['accompanied'] / 60:.1f} min"
                             + (f"; delays {delays}" if delays else "") + (f"; fares {fares}" if fares else ""))
            else:
                notes.append(f"{cat}: different rides (legacy record has no outcome)")
        if notes:
            changed += 1
            print(f"{g} ({x['pattern']}, {x['split']}): " + " | ".join(notes))
    print(f"groups with any change: {changed}/{len(groups)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=str(LEDGER))
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--vary", default="source_sha256", help="comma-separated controlled fields deliberately varied")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    by_run = runs(Path(args.ledger))
    only = set(filter(None, args.only.split(",")))
    print("| Run | Code | Completed | p50 wall | p90 wall | max wall | p50 CPU | total wall s | peak MiB | "
          "Statuses | Category entries | Replayed |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, by in sorted(by_run.items()):
        if only:
            by = {g: r for g, r in by.items() if g in only}
        if by:
            print(row(name, by))
    if args.compare:
        a, b = (by_run[n] for n in args.compare)
        if only:
            a, b = ({g: r for g, r in x.items() if g in only} for x in (a, b))
        try:
            compare(a, b, tuple(filter(None, args.vary.split(","))))
        except Incomparable as exc:
            raise SystemExit(f"refusing to pair: {exc}")


if __name__ == "__main__":
    main()
