"""Cross-injection of reference witnesses (P5): are previously known plans kept or dominated?

For a registered group, rebuild each category plan of a reference trace (Experiment 16's
`data/cache/review16/<G>_<mode>.json`: ride signatures per person) into real journeys from the
timetable: access, the listed rides, the graph's change edges between them (stay-aboard links
where the timetable has them), the final walk. Each rebuilt journey is replayed. The plan then
gets its comparison from the same comparator evidence the current planner fixed, goes through
the final gate, and is compared with the current frontier under the planner's own dominance
order. For each reference plan the output says: retained (an identical plan is in the frontier),
dominated (by which plan, with every person's arrival, accompanied time, fare, changes and
walking side by side), not dominated (a loss to explain) or not rebuildable / not admissible
(and why). The reference is evidence only; it never seeds the planner.

Usage (repository root):  python experiments/17_engineering_4_5/witness_check.py G21[,G22,...] [auto|baseline|ledger:LABEL]
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src")]
_spec = importlib.util.spec_from_file_location("e17_run", HERE / "run.py")
e17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e17)  # type: ignore[union-attr]

from unison.comparison import compare_plan  # noqa: E402
from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import TransferLeg, decision_fare  # noqa: E402
from unison.recommendations import _plan_dominates, _plan_metrics  # noqa: E402
from unison.routing.collective import _action_key, _plan, _priced, plan_collective_journey  # noqa: E402
from unison.routing.exact import _edge_meta, finalise_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg  # noqa: E402
from unison.validation import ComparatorEvidence, finalise_plan, replay_plan, revisits_station  # noqa: E402


def journey_from_rides(index, req, rides: list[str]):
    """The journey that takes exactly these rides, with the graph's own changes and walks."""
    g = index.graph
    legs = []
    for r in rides:
        trip_id, span = r.rsplit(":", 1)
        a, b = (int(x) for x in span.split("-"))
        trip = g.trips[trip_id]
        ia = next(i for i, c in enumerate(trip.calls) if c.seq == a)
        ib = next(i for i, c in enumerate(trip.calls) if c.seq == b)
        legs.append(build_ride_leg(g, trip, ia, ib))
    steps: list = []
    origins = {o.stop_id: o.walk_seconds for o in req.origins}
    first = legs[0]
    if req.onboard is not None:
        # aboard at the request: the first ride continues the vehicle from the previous call
        trip = g.trips[req.onboard.trip_id]
        k = next(i for i, c in enumerate(trip.calls) if c.seq == req.onboard.next_call_seq)
        end = next(i for i, c in enumerate(trip.calls) if c.seq == first.to_seq)
        legs[0] = first = build_ride_leg(g, trip, k - 1, end)
    elif first.from_stop_id in origins:
        w = origins[first.from_stop_id]
        if w:
            steps.append(TransferLeg("access", "ORIGIN", first.from_stop_id, req.ready_time_sec,
                                     req.ready_time_sec + w, w, w))
    else:
        # the origin stop whose access walk and change reach the first boarding soonest (the first
        # origin with any edge there can be too far to make the departure)
        reach = [(req.ready_time_sec + origins[o] + e.board_after_sec, o, e) for o in origins
                 for e in index.outgoing_transfers_with_self(o) if e.to_stop_id == first.from_stop_id]
        if not reach:
            raise ValueError(f"no access from an origin to {first.from_stop_id}")
        _, o, e = min(reach, key=lambda x: (x[0], x[1]))
        t0 = req.ready_time_sec + origins[o]
        if origins[o]:
            steps.append(TransferLeg("access", "ORIGIN", o, req.ready_time_sec, t0, origins[o], origins[o]))
        steps.append(TransferLeg("transfer", o, first.from_stop_id, t0, t0 + e.board_after_sec, e.walk_seconds,
                                 *_edge_meta(index, o, first.from_stop_id)))
    for k, leg in enumerate(legs):
        if k:
            prev = legs[k - 1]
            linked = any(l.to_trip_id == leg.trip_id and l.to_seq == leg.from_seq
                         for l in index.valid_links.get((prev.trip_id, prev.to_seq), ()))
            if linked:
                from dataclasses import replace  # noqa: PLC0415
                leg = replace(leg, in_seat_from_previous=True)
            else:
                e = next(e for e in index.outgoing_transfers_with_self(prev.to_stop_id) if e.to_stop_id == leg.from_stop_id)
                steps.append(TransferLeg("transfer", prev.to_stop_id, leg.from_stop_id, prev.arrival_sec,
                                         prev.arrival_sec + e.board_after_sec, e.walk_seconds,
                                         *_edge_meta(index, prev.to_stop_id, leg.from_stop_id)))
        steps.append(leg)
    dests = {d.stop_id: d.walk_seconds for d in req.destinations}
    last = legs[-1]
    t = last.arrival_sec
    if last.to_stop_id in dests:
        stop = last.to_stop_id
    else:
        e = next(e for e in index.outgoing_transfers_with_self(last.to_stop_id) if e.to_stop_id in dests)
        steps.append(TransferLeg("walk", last.to_stop_id, e.to_stop_id, t, t + e.walk_seconds, e.walk_seconds,
                                 *_edge_meta(index, last.to_stop_id, e.to_stop_id)))
        stop, t = e.to_stop_id, t + e.walk_seconds
    if dests[stop]:
        steps.append(TransferLeg("egress", stop, "DESTINATION", t, t + dests[stop], dests[stop], dests[stop]))
    from dataclasses import replace as _replace  # noqa: PLC0415
    return _replace(finalise_journey(req.traveller_id, req.ready_time_sec, t + dests[stop], tuple(steps)),
                    started_aboard=req.onboard is not None)


VERDICTS: list[dict] = []  # one per reference plan (review I1): saved with --json PATH


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--json")]
    out = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--json=")), None)
    gids = (args[0] if args else "G21").split(",")
    mode = args[1] if len(args) > 1 else "auto"
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    for gid in gids:
        check(gid, mode, graph, index, grid)
    if out:
        Path(out).write_text(json.dumps({"source": mode, "verdicts": VERDICTS}, indent=1), encoding="utf-8")


def check(gid: str, mode: str, graph, index, grid) -> None:
    if mode.startswith("ledger:"):
        # category winners another run recorded (e.g. ledger:e4-control): an available valid plan
        # that a new recommendation must not be dominated by (validation protocol, quality gates)
        sys.path.insert(0, str(HERE))
        from summarise import runs  # noqa: PLC0415
        rec = runs(HERE / "results" / "ledger.jsonl")[mode.split(":", 1)[1]][gid]
        ref = {"cats": {c: [v["outcome"]["accompanied"], [p["delay"] for _, p in sorted(v["outcome"]["people"].items())],
                            v["signature"]] for c, v in rec["categories"].items()}}
    else:
        ref = json.loads((ROOT / f"data/cache/review16/{gid}_{mode}.json").read_text(encoding="utf-8"))
    # registry v1 groups are G01-G30; the London blind pool's groups are B01-B16
    reg = json.loads((HERE / "london_blind.json" if gid.startswith("B") else
                      ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    sc = next(g for g in reg["groups"] if g["id"] == gid)
    trav, locks = e17.travellers(graph, CALIBRATED_POLICY, grid, sc)
    reqs = {t.traveller_id: t for t in trav}
    res = plan_collective_journey(index, trav, locks, budget_sec=300)
    print(gid, res.status, "frontier", len(res.frontier))
    if not res.frontier:
        return
    tids = sorted(reqs)
    any_plan = res.frontier[0]
    ev = {t: ComparatorEvidence(t, res.baselines[t], c.baseline_tie_fares, c.baseline_ties_unpriced, c.cheaper_solo,
                                "witness-check") for t, c in any_plan.comparison.items()}
    deadlines = {t: j.arrival_sec + reqs[t].max_detour_sec for t, j in res.baselines.items()}
    price = (lambda j, r: _priced(graph, j, r).fare)  # noqa: E731
    frontier = [(p, _plan_metrics(p, tids)) for p in res.frontier]
    for cat, (acc, delays, sig) in ref["cats"].items():
        try:
            jmap = {t: _priced(graph, journey_from_rides(index, reqs[t], sig[t]), reqs[t]) for t in tids}
        except (StopIteration, ValueError, KeyError) as exc:
            print(f"{cat}: not rebuildable ({exc})")
            VERDICTS.append({"group": gid, "category": cat, "verdict": "unevaluable", "why": f"not rebuildable: {exc}"})
            continue
        plan = _plan(graph, jmap, res.baselines, "witness")
        rep = replay_plan(graph, reqs, plan, locks, deadlines, index.default_same_stop_transfer_sec)
        if not rep.ok:
            print(f"{cat}: does not replay: {rep.reasons[:2]}")
            VERDICTS.append({"group": gid, "category": cat, "verdict": "unevaluable", "why": f"does not replay: {rep.reasons[:1]}"})
            continue
        from dataclasses import replace  # noqa: PLC0415
        plan = replace(plan, comparison=compare_plan(
            plan, rep.members, {t: e.tie_fares for t, e in ev.items()}, {t: e.ties_unpriced for t, e in ev.items()},
            {t: e.cheaper_solo for t, e in ev.items() if e.cheaper_solo}))
        gate = finalise_plan(graph, reqs, plan, locks, deadlines, ev, price, index.default_same_stop_transfer_sec)
        revisit = [t for t, j in jmap.items() if revisits_station(graph, j)]
        m = _plan_metrics(plan, tids)
        same = [p for p, _ in frontier if all(_action_key(p.journeys[t]) == _action_key(jmap[t]) for t in tids)]
        dom = [p for p, pm in frontier if _plan_dominates(pm, m)]
        verdict = "retained" if same else ("dominated" if dom else "NOT DOMINATED")
        # the protocol's quality gate: no current recommendation may be dominated by an available
        # valid witness (one that replays and passes the final gate)
        beats = [c for c, p in sorted(res.recommended_by_category.items())
                 if not gate and _plan_dominates(m, _plan_metrics(p, tids))]
        # identical actions (retained) are kept apart from an equal outcome by other actions (review I1)
        equal = [p for p, pm in frontier if pm == m and p not in same]
        VERDICTS.append({"group": gid, "category": cat,
                         "verdict": ("gate_rejected" if gate else "retained" if same else "equal_outcome" if equal
                                     else "dominated" if dom else "missing"),
                         "action_key": hashlib.sha256(repr([_action_key(jmap[t]) for t in tids]).encode()).hexdigest()[:16],
                         "accompanied": plan.accompanied_person_moving_sec, "doubles_back": revisit,
                         "dominates_current": beats if not gate else []})
        print(f"{cat}: {verdict}; accompanied {plan.accompanied_person_moving_sec} (reference said {acc}); "
              f"gate {'passes' if not gate else gate[:1]}; doubles back {revisit or 'nobody'}; "
              f"dominates current {beats or 'nothing'}")
        if not dom and not same:
            names = ("arrivals", "durations", "changes", "accompanied", "full party", "continuous", "fares",
                     "unmeasured walk", "fragile", "spare")
            lower = {0, 1, 2, 7, 8}
            near = min(frontier, key=lambda x: sum(abs(a - b) for a, b in zip(x[1][0], m[0])) - x[1][3] / 1000)
            pm = near[1]
            worse = []
            for i, nm in enumerate(names):
                a, b = pm[i], m[i]
                if isinstance(a, tuple):
                    bad = [k for k, (x, y) in enumerate(zip(a, b)) if (x is None) != (y is None)
                           or (x is not None and (x > y if i in lower or i == 6 else x < y))]
                    if bad:
                        worse.append(f"{nm} for {[tids[k] for k in bad]}: {[a[k] for k in bad]} vs {[b[k] for k in bad]}")
                elif (a > b if i in lower else a < b):
                    worse.append(f"{nm}: {a} vs {b}")
            print("   closest current plan is not at least as good on:", "; ".join(worse) or "(nothing: equal vector)")
        for p in (dom or same)[:1]:
            for t in tids:
                a, b = jmap[t], p.journeys[t]
                print(f"   {t}: arrive {a.arrival_sec}->{b.arrival_sec} changes {a.vehicle_changes}->{b.vehicle_changes} "
                      f"walk {a.walking_sec}->{b.walking_sec} fare {decision_fare(a.fare)}->{decision_fare(b.fare)}")
            print(f"   accompanied {plan.accompanied_person_moving_sec}->{p.accompanied_person_moving_sec} "
                  f"full party {plan.full_party_moving_sec}->{p.full_party_moving_sec} "
                  f"continuous {plan.longest_continuous_shared_sec}->{p.longest_continuous_shared_sec}")


if __name__ == "__main__":
    main()
