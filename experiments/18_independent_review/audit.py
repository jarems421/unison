"""Read-only review probes. Run from repository root, optionally with --sweep or --ledger."""

import collections
import glob
import json
import statistics
import sys
from dataclasses import replace

sys.path[:0] = ["src", "tests", "experiments/17_engineering_4_5"]
import pools
from scenario_adapter import compare, to_production
from unison.models import AccessStop
from unison.projection import traveller_view
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex
from unison.routing import native_dp


def person(i, o, d):
    return dict(id=i, origin=o, dest=d, ready=0, slack=600, egress=0)


def plan(raw):
    g, t, c = to_production(raw)
    return plan_collective_journey(CompiledTimetableIndex.build(g), t, c)


delivery = dict(
    stops={},
    trips={
        "T": [("X", 60, 60, 1, 1), ("Y", 300, 300, 1, 1)],
        "U": [("Y", 600, 600, 1, 1), ("W", 900, 900, 1, 1)],
    },
    changes=[("Y", "Z", 120, 120), ("Y", "V", 120, 120), ("Y", "Y", 0, 0)],
    people=[person("A", "X", "W"), person("B", "X", "Z"), person("C", "X", "V")],
    locks=[
        dict(kind="delivery", members=["A", i], recipient=i, min_shared=60)
        for i in "BC"
    ],
)

r = plan(delivery)
print("Two deliveries", r.status, compare(delivery))
for i in "ABC":
    print(i, traveller_view(r, i).get("plan", {}).get("actions"))

linked = dict(
    stops={},
    trips={
        "T": [("X", 60, 60, 1, 1), ("Y", 300, 300, 1, 1)],
        "U": [("Y", 320, 320, 1, 1), ("W", 900, 900, 1, 1)],
    },
    links=[("T", 2, "U", 1, "continuation")],
    people=[person("A", "X", "W"), person("B", "X", "Y"), person("C", "Y", "W")],
)
r = plan(linked)
print("Through", r.frontier[0].events, traveller_view(r, "A")["plan"]["actions"])
g, t, _ = to_production(linked)
for x in (0, 7000):
    a = replace(t[0], destinations=(AccessStop("W", 7000 - x), AccessStop("W", x)))
    result = plan_collective_journey(CompiledTimetableIndex.build(g), (a,))
    print("Last walk", x, result.status, result.conflicts)

from unison.replanning import ActivePlan, StateDelta, propose_change, apply_proposal

pair = dict(
    stops={},
    trips={"T": [(s, t, t, 1, 1) for s, t in zip("XYZW", [60, 600, 1200, 1800])]},
    people=[person("A", "X", "W"), person("B", "X", "Z")],
    locks=[dict(kind="shared_segment", members=["A", "B"], min_shared=60)],
)
g, t, c = to_production(pair)
active = ActivePlan(
    1, g.graph_version, t, c, plan(pair).recommended_by_category["Balanced"]
)
proposal = propose_change(
    CompiledTimetableIndex.build(g),
    active,
    StateDelta(0, destinations={"B": (AccessStop("Y"),)}),
)
print(
    "Earlier split",
    active.plan.events,
    proposal.plan.events,
    proposal.pending,
    apply_proposal(active, proposal, {"B": True})[1],
)


# Exhaust all short movement times for a three-origin convergence with a common tail.
counts = collections.Counter()
import itertools

for durations in itertools.product((0, 1, 60), repeat=3):
    times = list(itertools.accumulate(durations, initial=60))
    case = dict(
        stops={},
        trips={"T": [(s, t, t, 1, 1) for s, t in zip("XYZW", times)]},
        people=[person(i, s, "W") for i, s in zip("ABC", "XYZ")],
        locks=[dict(kind="shared_segment", members=list("ABC"), min_shared=1)],
    )
    rep = compare(case)
    counts[rep["status"]] += 1
    for key in (
        "invalid",
        "inadmissible",
        "false_proof",
        "false_unreachable",
        "wrong_instructions",
        "missing",
    ):
        if rep[key]:
            print(durations, key, rep[key])
print("Convergence", counts)

if native_dp.enabled():
    for obj in native_dp.OBJECTIVES:
        for value in (1, 2**63):
            picks = native_dp.combine(
                [[(0, (), 0, 0, 0), (1, (), value, 0, 0)]], [], [], obj, 2
            )
            print("Positive local gain, expected choice 1", obj, value, picks[:2])


def sweep():
    counts = collections.Counter()
    for pool in pools.SYNTHETIC:
        for raw in pools.scenarios(pool):
            r = compare(raw)
            n = len(raw["people"])
            counts["all"] += 1
            scored = r.get("recall_scored", False)
            counts["scored", n] += int(scored)
            for key in ("links", "prohibited", "locks"):
                if raw.get(key):
                    counts[key] += 1
                    counts[key, "scored"] += int(scored)
            if scored:
                counts["admissible"] += bool(r["admissible"])
                counts["miss"] += bool(r["missing"])
            for k in (
                "invalid",
                "inadmissible",
                "false_proof",
                "false_unreachable",
                "wrong_instructions",
            ):
                if r[k]:
                    print(raw["id"], k, r[k])
    print(counts)


if "--sweep" in sys.argv:
    sweep()

if "--ledger" in sys.argv:

    def rows(name):
        with open(
            glob.glob("experiments/17*/results/" + name + ".jsonl")[0], encoding="utf8"
        ) as f:
            return list(map(json.loads, f))

    rs = rows("ledger")

    def select(label):
        return {
            x["group"]: x
            for x in rs
            if x["label"] == label
            and x["repeat"] == 1
            and x["runner_sha256"].startswith("b60eae")
        }

    def metrics(p):
        o = p["outcome"]
        fares = [x["fare"] for x in o["people"].values()]
        return (
            o["accompanied"],
            o["continuous"],
            o["total_delay"],
            o["max_delay"],
            None if None in fares else sum(fares),
        )

    for suffix in ("", "-blind"):
        old, new = select("e4-control" + suffix), select("e45-final" + suffix)
        for g, x in new.items():
            for k, p in x["categories"].items():
                q = old[g]["categories"].get(k)
                if q and (metrics(q) != metrics(p) or g in ("G20", "G21")):
                    print(g, k, metrics(q), metrics(p))
        if not suffix:
            for n in range(2, 7):
                s = [
                    x["wall_ms"] / old[g]["wall_ms"]
                    for g, x in new.items()
                    if x["travellers"] <= n
                ]
                print(n, len(s), statistics.median(s))
            for a in old, new:
                t = sorted(x["wall_ms"] for x in a.values())
                print(
                    statistics.median(t),
                    t[26:],
                    collections.Counter(x["status"] for x in a.values()),
                )
