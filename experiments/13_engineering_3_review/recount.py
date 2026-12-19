"""Recount committed rows without rerouting or using the authors' summaries."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parents[1]


def rows(pattern):
    return json.loads(next(BASE.glob(pattern)).read_text(encoding="utf8"))["rows"]


def groups(label):
    return {r["id"]: r for r in rows(f"12*/results/groups_{label}.json")}


def balanced(data):
    return {k: r["categories"]["Balanced"] for k, r in data.items() if "Balanced" in r["categories"]}


def main():
    for label in ("before", "after"):
        fares = rows(f"10*/results/fares_{label}.json")
        print(label, Counter(r["verdict"] for r in fares if r["split"] == "heldout" and "verdict" in r))
        print("missing reference", [r["id"] for r in fares if r.get("verdict") == "no_reference"])
    walks = rows("11*/results/osm_circuity.json")
    for kind in ("random", "purposive_river"):
        matched = [r for r in walks if r["tile_kind"] == kind and r["path_m"]]
        for scale, fixed in ((1.3, 0), (1.2, 30)):
            ratio = [(scale*r["straight_m"] + fixed)/r["path_m"] for r in matched]
            print(kind, scale, len(ratio), "<75%, >125%", sum(x < .75 for x in ratio), sum(x > 1.25 for x in ratio))
    for label in ("baseline", "calibrated"):
        changes = rows(f"11*/results/interchanges_{label}.json")
        ambiguous = [r for r in changes if r["verdict"] == "consistent"
                     and r["unison_max_sec"] > r["gap_min"]*60+59]
        print(label, Counter(r["verdict"] for r in changes), "spanning gap", len(ambiguous))
    comparisons = []
    for label in ("baseline", "fixed", "survey_only", "calibrated"):
        comparison = rows(f"09*/results/comparison_{label}.json")
        d = {r["id"]: r["point"]["delta_min"] for r in comparison
             if r["split"] == "heldout" and r["point"].get("delta_min") is not None}
        print(label, len(d), "agree", sum(abs(x) <= 1 for x in d.values()))
        comparisons.append(d)
    a, b = comparisons[0], comparisons[-1]
    print("agreement switches", [(k, x, b[k]) for k, x in a.items() if (abs(x) <= 1) != (abs(b[k]) <= 1)])
    ref = groups("calibrated")
    a = balanced(ref)
    for label in ("calibrated", "plus60", "minus60"):
        run = groups(label)
        b = balanced(run)
        people = [p for cat in b.values() for p in cat["people"].values()]
        cats = [c for r in run.values() for c in r["categories"].values()]
        finished = {k: r["planner_seconds"] for k, r in run.items() if r["planner_seconds"] is not None}
        print(label, Counter(r["status"] for r in run.values()), "completion median", median(finished.values()),
              "above 180s", {k: v for k, v in finished.items() if v > 180})
        print("checked", sum(r.get("replay_checked", 0) for r in run.values()), "category entries",
              len(cats), "failed", sum(not c["replay_ok"] for c in cats))
        print("Balanced people, unknown fares, withheld deltas, fragile people, groups with fragility",
              len(people), sum(p["fare_pence"] is None for p in people),
              sum(p["saving_pence"] is None for p in people), sum(p["fragile"] for p in people),
              sum(any(p["fragile"] for p in c["people"].values()) for c in b.values()))
        for cat in sorted({k for r in run.values() for k in r["categories"]}):
            pairs = [(ref[k]["categories"][cat], r["categories"][cat]) for k, r in run.items()
                     if cat in ref[k]["categories"] and cat in r["categories"]]
            print(cat, sum(u["signature"] != v["signature"] for u, v in pairs), "/", len(pairs))
        print("added", sorted(b.keys() - a.keys()), "absent in attempted", sorted((a.keys() & run.keys()) - b.keys()))


if __name__ == "__main__":
    main()
