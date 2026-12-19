"""Summarise Experiment 14 attempts: completion within budget, censored latency percentiles,
and a per-group quality comparison between two labelled runs.

A run stopped by its budget has an unknown latency above the budget, so percentiles treat it as
censored: a percentile that lands on a stopped run is reported as "> budget", never as the
budget itself. Records are never edited; a label with several attempts for one group uses
the latest.

Usage (repository root):
    python experiments/14_performance/summarise.py
    python experiments/14_performance/summarise.py --compare baseline optimised
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATTEMPTS = HERE / "results" / "attempts.jsonl"


def load(path: Path) -> dict[str, dict[str, dict]]:
    """run -> group -> latest record; a run is the label, plus ":variant" for a non-default variant."""
    out: dict[str, dict[str, dict]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        run = rec["label"] + ("" if rec.get("variant", "default") == "default" else f":{rec['variant']}")
        prev = out.setdefault(run, {}).get(rec["group"])
        if prev is None or rec["executed_at_utc"] >= prev["executed_at_utc"]:
            out[run][rec["group"]] = rec
    return out


def censored_percentile(recs: list[dict], q: float, key: str = "wall_ms") -> str:
    vals = sorted(float("inf") if r["ended"] == "budget" else r[key] / 1000 for r in recs)
    if not vals:
        return "-"
    v = vals[min(len(vals) - 1, max(0, int(round(q * (len(vals) - 1)))))]
    return f"> {recs[0]['budget_sec']:.0f} s" if v == float("inf") else f"{v:.1f} s"


def summary_row(label: str, recs: list[dict]) -> str:
    done = [r for r in recs if r["ended"] == "completed"]
    statuses: dict[str, int] = {}
    for r in recs:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    rev = {r["code_revision"][:7] + ("+dirty" if r["code_dirty"] else "") for r in recs}
    menu = {r.get("menu_search", "auto") for r in recs}
    return (f"| {label} | {', '.join(sorted(rev))} | {', '.join(sorted(menu))} | {len(recs)} | {len(done)} | "
            f"{censored_percentile(recs, 0.5)} | {censored_percentile(recs, 0.9)} | "
            f"{censored_percentile(recs, 1.0)} | {censored_percentile(recs, 0.5, 'cpu_ms')} | "
            f"{', '.join(f'{k} {v}' for k, v in sorted(statuses.items()))} |")


def balanced(rec: dict) -> tuple[float, float, float] | None:
    """(accompanied minutes, total extra minutes, worst extra minutes) of the Balanced plan."""
    cat = rec["categories"].get("Balanced")
    if not cat:
        return None
    extra = [p["extra_min"] for p in cat["people"].values()]
    return cat["accompanied_min"], round(sum(extra), 1), max(extra)


def compare(a: dict[str, dict], b: dict[str, dict], la: str, lb: str) -> list[str]:
    rows = [f"| group | pattern | {la} status | {lb} status | {la} wall | {lb} wall | speed-up | "
            f"Balanced {la} (together, extra, worst) | Balanced {lb} | same Balanced plan |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for g in sorted(set(a) & set(b)):
        ra, rb = a[g], b[g]
        wa = f"{ra['wall_ms'] / 1000:.1f}" + ("+" if ra["ended"] == "budget" else "")
        wb = f"{rb['wall_ms'] / 1000:.1f}" + ("+" if rb["ended"] == "budget" else "")
        sp = ra["wall_ms"] / max(1, rb["wall_ms"])
        speed = (f">= {sp:.1f}x" if ra["ended"] == "budget" and rb["ended"] != "budget"
                 else "-" if rb["ended"] == "budget" else f"{sp:.1f}x")
        ba, bb = balanced(ra), balanced(rb)
        same = ("-" if ba is None or bb is None else
                "yes" if ra["categories"]["Balanced"]["signature"] == rb["categories"]["Balanced"]["signature"] else "no")
        rows.append(f"| {g} | {ra['pattern']} | {ra['status']} | {rb['status']} | {wa} | {wb} | {speed} | "
                    f"{ba or '-'} | {bb or '-'} | {same} |")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    ap.add_argument("--attempts", default=str(ATTEMPTS))
    args = ap.parse_args()
    runs = load(Path(args.attempts))
    print("| label | code | menus | groups | completed | p50 wall | p90 wall | max wall | p50 CPU | statuses |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for label, by_group in runs.items():
        print(summary_row(label, list(by_group.values())))
    if args.compare:
        la, lb = args.compare
        print()
        print("\n".join(compare(runs[la], runs[lb], la, lb)))


if __name__ == "__main__":
    main()
