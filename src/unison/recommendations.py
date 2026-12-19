"""Shared interval witness extraction, loop safeguards, Pareto frontier filtering,
and Balanced / Fastest / Cheapest / Maximum-Time-Together recommendation views."""

from __future__ import annotations

from dataclasses import replace

from unison.models import (
    CollectivePlan,
    CoordinationEvent,
    IndividualJourney,
    RideAtom,
    RideLeg,
    SharedRideInterval,
    TimetableGraph,
    decision_fare,
)
from unison.validation import WEAK_CERTAINTY


SHARING_DEFINITION = """\
Movement: one dated trip between two consecutive calls, identified by (trip_id, from_seq);
a ride already in progress counts from the request time.
Shared interval: a maximal run of consecutive movements on one trip (each starting at the
call where the previous ended) ridden by the same set of two or more travellers.
Events, per trip, from the riders of consecutive movements m -> n:
  join      riders of n include some of m and some newcomers (n shared): at n's first call
  split     riders of m (shared) include some who stay for n and some who leave: at m's last call
At the end of a shared movement after which nobody of its riders stays on the trip, the riders
part (an event) unless each one's next movement is the same (still together) or none of them
has a next movement and they finish at the same stop:
  handover  if one of them finishes there and another goes on
  split     otherwise (staying_aboard empty)
"""


def extract_shared_intervals_and_events(
    graph: TimetableGraph,
    journeys: dict[str, IndividualJourney],
) -> tuple[tuple[SharedRideInterval, ...], tuple[CoordinationEvent, ...]]:
    """Shared intervals and join/split events, following SHARING_DEFINITION exactly.

    The independent replay (`validation.replay_plan`) derives the same structure from the
    timetable and requires an exact match, so this function and that check must both follow
    the definition above.
    """
    movement: dict[tuple[str, int], RideAtom] = {}
    riders: dict[tuple[str, int], set[str]] = {}
    sequence: dict[str, list[tuple[str, int]]] = {}
    for tid, j in journeys.items():
        sequence[tid] = []
        for a in j.ride_atoms:
            key = (a.trip_id, a.from_seq)
            movement.setdefault(key, a)
            riders.setdefault(key, set()).add(tid)
            sequence[tid].append(key)
    next_of = {(t, k): (seq[i + 1] if i + 1 < len(seq) else None)
               for t, seq in sequence.items() for i, k in enumerate(seq)}
    final_stop = {t: (journeys[t].ride_atoms[-1].to_stop_id if journeys[t].ride_atoms else None) for t in journeys}

    by_trip: dict[str, list[tuple[str, int]]] = {}
    for key in sorted(movement, key=lambda k: (k[0], k[1])):
        by_trip.setdefault(key[0], []).append(key)

    intervals: list[SharedRideInterval] = []
    events: list[CoordinationEvent] = []

    def follows(prev: tuple[str, int], cur: tuple[str, int]) -> bool:
        return movement[prev].to_seq == movement[cur].from_seq

    def label(stop: str) -> str:
        return graph.stop_label(stop)

    for trip_id, keys in by_trip.items():
        run: list[tuple[str, int]] = []

        def close_run() -> None:
            if not run:
                return
            first, last = movement[run[0]], movement[run[-1]]
            intervals.append(SharedRideInterval(
                travellers=tuple(sorted(riders[run[0]])), physical_run_id=trip_id, trip_ids=(trip_id,),
                line_name=first.line_name, mode=first.mode, board_stop_id=first.from_stop_id,
                alight_stop_id=last.to_stop_id, departure_sec=first.departure_sec, arrival_sec=last.arrival_sec,
                moving_seconds=sum(movement[k].duration_sec for k in run)))

        for i, key in enumerate(keys):
            a, here = movement[key], riders[key]
            prev = keys[i - 1] if i and follows(keys[i - 1], key) else None
            nxt = keys[i + 1] if i + 1 < len(keys) and follows(key, keys[i + 1]) else None
            before = riders[prev] if prev else set()
            after = riders[nxt] if nxt else set()

            if len(here) >= 2 and run and riders[run[-1]] == here and prev == run[-1]:
                run.append(key)
            else:
                close_run()
                run = [key] if len(here) >= 2 else []

            if len(here) >= 2 and before & here and here - before:
                stay, new = sorted(before & here), sorted(here - before)
                events.append(CoordinationEvent(
                    "join", a.from_stop_id, a.departure_sec, tuple(stay), tuple(new), trip_id,
                    f"{', '.join(new)} board(s) {a.line_name} at {label(a.from_stop_id)} to join "
                    f"{', '.join(stay)} already aboard."))
            if len(here) >= 2:
                stay, leave = sorted(here & after), sorted(here - after)
                if stay and leave:
                    events.append(CoordinationEvent(
                        "split", a.to_stop_id, a.arrival_sec, tuple(stay), tuple(leave), trip_id,
                        f"At {label(a.to_stop_id)}: {', '.join(leave)} alight(s); "
                        f"{', '.join(stay)} stay(s) seated on {a.line_name}."))
                elif not stay:
                    group = sorted(here)
                    onward = {next_of[(t, key)] for t in group}
                    together = len(onward) == 1 and (
                        None not in onward or len({final_stop[t] for t in group}) == 1)
                    if not together:
                        finishing = [t for t in group if next_of[(t, key)] is None]
                        going = [t for t in group if next_of[(t, key)] is not None]
                        kind = "handover" if finishing and going else "split"
                        tail = (f" ({', '.join(finishing)} at destination; {', '.join(going)} continue onward)."
                                if finishing and going else " and go separate ways.")
                        events.append(CoordinationEvent(
                            kind, a.to_stop_id, a.arrival_sec, (), tuple(group), trip_id,
                            f"At {label(a.to_stop_id)}: {', '.join(group)} alight together from {a.line_name}{tail}"))
        close_run()

    intervals.sort(key=lambda iv: (iv.departure_sec, iv.arrival_sec, iv.physical_run_id))
    events.sort(key=lambda ev: (ev.time_sec, ev.stop_id, ev.kind))
    return tuple(intervals), tuple(events)


def robustness(plan: CollectivePlan) -> tuple[int, int]:
    """(fragile changes across the group, smallest spare seconds on any change resting on an
    estimated, assumed or straight-line time), from the replayed comparison. Fewer fragile
    changes and more spare time are more robust. Plans without a comparison are neutral."""
    weak = [c[0] for comp in plan.comparison.values() for c in comp.connections if c[2] in WEAK_CERTAINTY]
    return sum(len(comp.fragile_connections) for comp in plan.comparison.values()), min(weak, default=10**6)


def content_signature(plan: CollectivePlan) -> tuple:
    """A final tie-break from what each person does (stops and clocks), never opaque trip IDs,
    so renaming trips cannot change a recommendation (review, Engineering 4)."""
    return tuple((t, tuple((s.from_stop_id, s.departure_sec, s.to_stop_id, s.arrival_sec)
                           for s in j.steps if isinstance(s, RideLeg)))
                 for t, j in sorted(plan.journeys.items()))


def filter_pareto_plans(plans: list[CollectivePlan]) -> list[CollectivePlan]:
    """Retain non-dominated collective plans over individual arrivals, shared movement, fares, and changes.

    Respects `07-recommendations.md` §3:
    - Never lets an unknown fare dominate a known fare.
    - Never lets an uncertain transfer dominate a verified/estimated transfer.
    """
    tids = sorted(plans[0].journeys.keys()) if plans else []
    kept: list[CollectivePlan] = []

    for i, cand in enumerate(plans):
        dominated = False
        cand_uncertain = any(j.has_uncertain_transfer for j in cand.journeys.values())
        cand_frag, cand_spare = robustness(cand)
        for j_idx, other in enumerate(plans):
            if i == j_idx:
                continue
            other_uncertain = any(j.has_uncertain_transfer for j in other.journeys.values())
            if other_uncertain and not cand_uncertain:
                continue
            other_frag, other_spare = robustness(other)
            if other_frag > cand_frag or other_spare < cand_spare:
                continue  # a less robust plan never removes a more robust one

            # Compare fares safely: other can only be <= on fare if other has known fare <= cand's known fare,
            # or both have identical unknown status
            fare_le = True
            fare_lt = False
            for t in tids:
                fo = decision_fare(other.journeys[t].fare)
                fc = decision_fare(cand.journeys[t].fare)
                if fo is None and fc is not None:
                    fare_le = False
                    break
                if fo is not None and fc is not None:
                    if fo > fc:
                        fare_le = False
                        break
                    if fo < fc:
                        fare_lt = True
            if not fare_le:
                continue

            arr_le = all(other.journeys[t].arrival_sec <= cand.journeys[t].arrival_sec for t in tids)
            dur_le = all(
                other.journeys[t].duration_after_leaving_sec <= cand.journeys[t].duration_after_leaving_sec
                for t in tids
            )
            chg_le = sum(other.journeys[t].vehicle_changes for t in tids) <= sum(
                cand.journeys[t].vehicle_changes for t in tids
            )
            shr_ge = (
                other.accompanied_person_moving_sec >= cand.accompanied_person_moving_sec
                and other.full_party_moving_sec >= cand.full_party_moving_sec
                and other.longest_continuous_shared_sec >= cand.longest_continuous_shared_sec
            )

            if arr_le and dur_le and chg_le and shr_ge:
                strictly_better = (
                    fare_lt
                    or any(other.journeys[t].arrival_sec < cand.journeys[t].arrival_sec for t in tids)
                    or any(
                        other.journeys[t].duration_after_leaving_sec < cand.journeys[t].duration_after_leaving_sec
                        for t in tids
                    )
                    or other.accompanied_person_moving_sec > cand.accompanied_person_moving_sec
                    or other.longest_continuous_shared_sec > cand.longest_continuous_shared_sec
                    or (not other_uncertain and cand_uncertain)
                )
                if strictly_better:
                    dominated = True
                    break
                if j_idx < i and (
                    other.accompanied_person_moving_sec == cand.accompanied_person_moving_sec
                    and [other.journeys[t].arrival_sec for t in tids] == [cand.journeys[t].arrival_sec for t in tids]
                ):
                    dominated = True
                    break
        if not dominated:
            kept.append(cand)
    return kept


# Provisional recommendation parameters (OPEN-R02). None of these is an approved product
# threshold; they decide only which frontier plan carries the "Balanced" label. Every
# other non-dominated plan stays available. See docs/engineering/01-routing-foundation.md.
MIN_USEFUL_SHARED_SEC = 300  # a plan "shares" if some pair rides together >= 5 continuous minutes
BALANCED_GENTLE_DELAY_MIN = 5.0  # per-person delay up to this costs 2 points per minute...
BALANCED_GENTLE_RATE = 2.0
BALANCED_STEEP_RATE = 6.0  # ...and 6 points per minute beyond it
BALANCED_POINTS_PER_POUND = 15.0


def _delay_penalty(delay_min: float) -> float:
    gentle = min(delay_min, BALANCED_GENTLE_DELAY_MIN)
    steep = max(0.0, delay_min - BALANCED_GENTLE_DELAY_MIN)
    return BALANCED_GENTLE_RATE * gentle + BALANCED_STEEP_RATE * steep


def _balanced_utility(
    plan: CollectivePlan, pessimistic_fare: dict[str, int] | None = None
) -> tuple[float, int, int]:
    """Provisional Balanced score: accompanied passenger-minutes minus delay and fare burden.

    score = accompanied passenger-minutes
            - sum_i [2 x min(delay_i, 5) + 6 x max(0, delay_i - 5)]    (minutes)
            - 15 x sum_i (fare_i - baseline_fare_i)                       (pounds)

    Checked against the founder comparisons in
    docs/product-discovery/03-optimisation-and-recommendations.md (see tests): it picks the
    founder's choice in Example B (the post-clarification time/companionship comparison)
    and Example C (90p cheaper for +5 min), and does NOT reproduce Example A, which was
    elicited before the meaning of "additional time" was clarified. Three hypothetical
    comparisons cannot calibrate a preference model; this is a placeholder to replace
    with participant evidence. An unknown fare is scored at the most expensive known fare
    for that traveller among the candidates, so a missing price can never help a plan win.
    """
    score = plan.accompanied_person_moving_sec / 60.0
    for t, j in plan.journeys.items():
        score -= _delay_penalty(max(0, plan.delay_vs_earliest_sec(t)) / 60.0)
        base = decision_fare(plan.baselines[t].fare)
        cur = decision_fare(j.fare)
        comp = plan.comparison.get(t)
        if cur is not None and base is not None and (comp is None or comp.saving_pence is not None):
            score -= BALANCED_POINTS_PER_POUND * (cur - base) / 100.0  # the saving the person is shown
        elif cur is None and base is not None and pessimistic_fare is not None and t in pessimistic_fare:
            # An unknown or approximate price can only cost points, never earn them (review R5)
            score -= BALANCED_POINTS_PER_POUND * max(0, pessimistic_fare[t] - base) / 100.0
    return (round(score, 4), -plan.max_delay_sec, -plan.latest_arrival_sec)


def pessimistic_fares(plans: list[CollectivePlan]) -> dict[str, int]:
    """Most expensive known fare per traveller among the candidates (imputed for unknowns)."""
    worst: dict[str, int] = {}
    for p in plans:
        for t, j in p.journeys.items():
            if decision_fare(j.fare) is not None:
                worst[t] = max(worst.get(t, 0), decision_fare(j.fare))  # type: ignore[arg-type]
    return worst


def balanced_score(plan: CollectivePlan, pessimistic_fare: dict[str, int] | None = None) -> float:
    """Balanced score alone (travelling separately on earliest routes scores exactly 0).

    Pass the same `pessimistic_fare` used for selection so ranking, the not-worthwhile
    fallback and explanations use one calculation.
    """
    return _balanced_utility(plan, pessimistic_fare)[0]


def is_useful_shared_plan(plan: CollectivePlan) -> bool:
    return plan.longest_continuous_shared_sec >= MIN_USEFUL_SHARED_SEC


CATEGORY_NOTES = {
    "Balanced": "Provisional trade-off of time together, extra time and fare (weights not calibrated).",
    "Fastest": "Least total extra time over everyone's own earliest arrival, among the plans found.",
    "Cheapest": "Cheapest priced plan found. Fares are estimates and price is not a search objective, "
                "so a cheaper plan may exist outside the searched candidates.",
    "Maximum Time Together": "Most time riding together within each person's allowance, among the plans found.",
}


def fragile_warnings(plan: CollectivePlan) -> list[str]:
    """Every fragile change in the plan's comparison, not just each person's tightest."""
    return [f"{t} has {spare}s spare at {stop} ({cert} time)"
            for t, c in sorted(plan.comparison.items()) for spare, stop, cert in c.fragile_connections]


def categorise_collective_plans(
    frontier: list[CollectivePlan],
    require_useful: bool = True,
    pessimistic_fare: dict[str, int] | None = None,
) -> tuple[dict[str, CollectivePlan], tuple[CollectivePlan, ...]]:
    """Assign `Balanced`, `Fastest`, `Cheapest`, and `Maximum Time Together` views (`OPT-09`).

    `require_useful=False` is used when strict companion requirements already define which
    plans are acceptable: a lock satisfied by a short shared ride must not be dropped by
    the 5-minute usefulness threshold and silently replaced with separate travel.
    `pessimistic_fare` should be the map the caller uses for its own Balanced decisions
    (defaults to the frontier's), so ranking and the not-worthwhile fallback agree.
    """
    shared_plans = [p for p in frontier if is_useful_shared_plan(p)] if require_useful else list(frontier)
    if not shared_plans:
        return {}, tuple(frontier)
    worst_known = pessimistic_fare if pessimistic_fare is not None else pessimistic_fares(list(frontier))

    # Ties on each category's criteria go to the more robust plan (fewer fragile changes, more
    # spare time), then to what people do, never to candidate order or trip IDs.
    def sturdy(p: CollectivePlan) -> tuple:
        frag, spare = robustness(p)
        return (-frag, spare)

    def balanced_key(p: CollectivePlan) -> tuple:
        return (*_balanced_utility(p, worst_known), *sturdy(p), content_signature(p))

    # Least total extra time over everyone's earliest arrival, then the worst individual delay,
    # then group completion. Ordering by last arrival first let one late traveller justify
    # large delays for everyone else (Experiment 04, S3).
    fastest = max(
        shared_plans,
        key=lambda p: (
            -p.total_delay_sec,
            -p.max_delay_sec,
            -p.latest_arrival_sec,
            p.accompanied_person_moving_sec,
            *sturdy(p),
            content_signature(p),
        ),
    )
    max_together = max(
        shared_plans,
        key=lambda p: (
            p.accompanied_person_moving_sec,
            p.full_party_moving_sec,
            p.longest_continuous_shared_sec,
            -p.total_delay_sec,
            *sturdy(p),
            content_signature(p),
        ),
    )
    balanced = max(shared_plans, key=balanced_key)

    # Cheapest: strictly among plans where ALL travellers have a known fare (`05-fares.md`).
    # A known fare of zero is a real price, so compare with `is None`, not truthiness.
    known_fare_plans = [p for p in shared_plans if p.all_fares_known]
    cheapest: CollectivePlan | None = None
    if known_fare_plans:
        cheapest = max(
            known_fare_plans,
            key=lambda p: (
                -(p.total_known_fare_pence if p.total_known_fare_pence is not None else 10**9),
                -p.total_delay_sec,
                p.accompanied_person_moving_sec,
                *sturdy(p),
                content_signature(p),
            ),
        )

    selected: dict[str, CollectivePlan] = {
        "Balanced": balanced,
        "Fastest": fastest,
        "Maximum Time Together": max_together,
    }
    if cheapest is not None:
        selected["Cheapest"] = cheapest

    # Annotate category badges and explanations on each frontier plan
    annotated_frontier: list[CollectivePlan] = []
    for p in shared_plans:
        cats = tuple(cat for cat, winner in selected.items() if winner is p)
        ivs = "; ".join(
            f"{','.join(iv.travellers)} on {iv.line_name} ({iv.moving_seconds//60}m)"
            for iv in p.shared_intervals
        )
        delays = ", ".join(
            f"{tid} {p.delay_vs_earliest_sec(tid)//60:+d}m"
            for tid in sorted(p.journeys)
        )
        fare_txt = (
            f"total £{p.total_known_fare_pence / 100:.2f} (estimate)"
            if p.all_fares_known and p.total_known_fare_pence is not None
            else "partial/unknown fare"
        )
        warnings = []
        if any(j.has_uncertain_transfer for j in p.journeys.values()):
            warnings.append("contains an unmeasured street/rail walk")
        warnings += fragile_warnings(p)
        warn_txt = f" [{'; '.join(warnings)}]" if warnings else ""
        updated = replace(
            p,
            categories=cats,
            explanation=f"Shared: {ivs or 'none'} | Delays vs earliest: {delays} | Fare: {fare_txt}{warn_txt}",
        )
        annotated_frontier.append(updated)
        for cat in cats:
            selected[cat] = updated

    annotated_frontier.sort(key=balanced_key, reverse=True)
    return selected, tuple(annotated_frontier)
