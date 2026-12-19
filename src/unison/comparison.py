"""The per-person comparison every recommendation carries (ROADMAP, "The comparison every
later stage consumes"): what each traveller gains or gives up against their own best
separate journey, on the same readiness, endpoints, graph and payment assumptions."""

from __future__ import annotations

from unison.models import CollectivePlan, PersonComparison, decision_fare
from unison.validation import FRAGILE_MARGIN_SEC, ReplayResult, fragile_connections  # noqa: F401

# Not replay-verified (outside the timetable proof): fares, tie fares, the cheaper separate
# journey and the saving's fare inputs come from the fare engine and the planner's own search.


def compare_person(
    plan: CollectivePlan,
    traveller_id: str,
    replay: ReplayResult | None,
    baseline_tie_fares: tuple[int, ...] = (),
    baseline_ties_unpriced: int = 0,
    cheaper_solo: tuple[int, int] | None = None,
) -> PersonComparison:
    j = plan.journeys[traveller_id]
    base = plan.baselines[traveller_id]
    riders: dict[tuple[str, int], set[str]] = {}
    for t, other in plan.journeys.items():
        for a in other.ride_atoms:
            riders.setdefault((a.trip_id, a.from_seq), set()).add(t)
    shared = sum(
        a.duration_sec for a in j.ride_atoms if len(riders.get((a.trip_id, a.from_seq), ())) >= 2
    )
    companions = sorted(
        {t for a in j.ride_atoms for t in riders.get((a.trip_id, a.from_seq), ())} - {traveller_id}
    )
    fare = j.fare.amount_pence if j.fare else None  # shown, labelled by its basis
    base_fare = base.fare.amount_pence if base.fare else None
    decide, decide_base = decision_fare(j.fare), decision_fare(base.fare)  # a saving needs both
    tight = replay.tightest_connection if replay is not None else None
    connections = tuple(replay.connections) if replay is not None else ()
    # Every change is examined: a tight assumed change is fragile even if a tighter published
    # change exists elsewhere in the journey.
    weak = fragile_connections(connections)
    fragile = bool(weak)
    return PersonComparison(
        traveller_id=traveller_id,
        ready_sec=j.ready_time_sec,
        leave_sec=j.leave_origin_sec,
        arrive_sec=j.arrival_sec,
        baseline_arrive_sec=base.arrival_sec,
        extra_time_sec=j.arrival_sec - base.arrival_sec,
        fare_pence=fare,
        baseline_fare_pence=base_fare,
        saving_pence=None if decide is None or decide_base is None or baseline_ties_unpriced else decide_base - decide,
        fare_basis=j.fare.tariff_basis if j.fare else "not priced",
        baseline_tie_fares=tuple(sorted(set(baseline_tie_fares))),
        baseline_ties_unpriced=baseline_ties_unpriced,
        companions=tuple(companions),
        shared_moving_sec=shared,
        alone_moving_sec=j.riding_sec - shared,
        walking_sec=j.walking_sec,
        waiting_sec=j.waiting_and_dwell_sec,
        changes=j.vehicle_changes,
        tightest_connection=tight,
        fragile=fragile,
        connections=connections,
        fragile_connections=weak,
        cheaper_solo=cheaper_solo,
    )


def compare_plan(
    plan: CollectivePlan,
    replays: dict[str, ReplayResult],
    tie_fares: dict[str, tuple[int, ...]] | None = None,
    ties_unpriced: dict[str, int] | None = None,
    cheaper_solo: dict[str, tuple[int, int]] | None = None,
) -> dict[str, PersonComparison]:
    return {
        t: compare_person(plan, t, replays.get(t), (tie_fares or {}).get(t, ()), (ties_unpriced or {}).get(t, 0),
                          (cheaper_solo or {}).get(t))
        for t in sorted(plan.journeys)
    }
