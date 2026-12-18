"""Shared interval witness extraction, loop safeguards, Pareto frontier filtering,
and Balanced / Fastest / Cheapest / Maximum-Time-Together recommendation views."""

from __future__ import annotations

from dataclasses import replace

from unison.models import (
    CollectivePlan,
    CoordinationEvent,
    IndividualJourney,
    RideAtom,
    SharedRideInterval,
    TimetableGraph,
)


def extract_shared_intervals_and_events(
    graph: TimetableGraph,
    journeys: dict[str, IndividualJourney],
) -> tuple[tuple[SharedRideInterval, ...], tuple[CoordinationEvent, ...]]:
    """Reconstruct exact physical co-travel intervals and join/split choreography."""
    # Map each dated physical RideAtom key -> (RideAtom, set of traveller_ids, set of trip_ids)
    atom_map: dict[tuple[str, int, int], tuple[RideAtom, set[str], set[str]]] = {}
    for tid, j in journeys.items():
        for atom in j.ride_atoms:
            key = (atom.physical_run_id, atom.departure_sec, atom.arrival_sec)
            if key not in atom_map:
                atom_map[key] = (atom, {tid}, {atom.trip_id})
            else:
                atom_map[key][1].add(tid)
                atom_map[key][2].add(atom.trip_id)

    # Group chronologically by physical_run_id
    by_run: dict[str, list[tuple[RideAtom, tuple[str, ...], set[str]]]] = {}
    for (phys_id, _, _), (atom, riders, tids) in sorted(
        atom_map.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])
    ):
        by_run.setdefault(phys_id, []).append((atom, tuple(sorted(riders)), tids))

    intervals: list[SharedRideInterval] = []
    events: list[CoordinationEvent] = []

    for phys_id, seq in by_run.items():
        # Merge contiguous atoms on the same physical run with identical >=2 rider set
        cur_riders: tuple[str, ...] | None = None
        cur_atoms: list[RideAtom] = []
        cur_tids: set[str] = set()

        for idx, (atom, riders, tids) in enumerate(seq):
            prev_riders = set(seq[idx - 1][1]) if idx > 0 else set()
            now_riders = set(riders)

            # Detect mid-run Join event (someone already aboard, new companion(s) board at atom.from_stop_id)
            already = prev_riders & now_riders
            newly_joined = now_riders - prev_riders
            if already and newly_joined and len(now_riders) >= 2:
                events.append(
                    CoordinationEvent(
                        kind="join",
                        stop_id=atom.from_stop_id,
                        time_sec=atom.departure_sec,
                        staying_aboard=tuple(sorted(already)),
                        joining_or_alighting=tuple(sorted(newly_joined)),
                        physical_run_id=phys_id,
                        description=(
                            f"{', '.join(sorted(newly_joined))} board(s) {atom.line_name} at "
                            f"{graph.stop_label(atom.from_stop_id)} to join {', '.join(sorted(already))} already aboard."
                        ),
                    )
                )

            # Detect Split event at atom.from_stop_id (previous atom had >=2 together, some left, >=1 continues)
            if idx > 0 and len(prev_riders) >= 2:
                alighted = prev_riders - now_riders
                continuing = prev_riders & now_riders
                if alighted and continuing:
                    prev_atom = seq[idx - 1][0]
                    events.append(
                        CoordinationEvent(
                            kind="split",
                            stop_id=prev_atom.to_stop_id,
                            time_sec=prev_atom.arrival_sec,
                            staying_aboard=tuple(sorted(continuing)),
                            joining_or_alighting=tuple(sorted(alighted)),
                            physical_run_id=phys_id,
                            description=(
                                f"At {graph.stop_label(prev_atom.to_stop_id)}: "
                                f"{', '.join(sorted(alighted))} alight(s); "
                                f"{', '.join(sorted(continuing))} stay(s) seated on {prev_atom.line_name}."
                            ),
                        )
                    )

            if len(riders) >= 2:
                if (
                    cur_riders == riders
                    and cur_atoms
                    and cur_atoms[-1].to_stop_id == atom.from_stop_id
                ):
                    cur_atoms.append(atom)
                    cur_tids |= tids
                else:
                    if cur_riders and cur_atoms:
                        intervals.append(
                            SharedRideInterval(
                                travellers=cur_riders,
                                physical_run_id=phys_id,
                                trip_ids=tuple(sorted(cur_tids)),
                                line_name=cur_atoms[0].line_name,
                                mode=cur_atoms[0].mode,
                                board_stop_id=cur_atoms[0].from_stop_id,
                                alight_stop_id=cur_atoms[-1].to_stop_id,
                                departure_sec=cur_atoms[0].departure_sec,
                                arrival_sec=cur_atoms[-1].arrival_sec,
                                moving_seconds=sum(a.duration_sec for a in cur_atoms),
                            )
                        )
                    cur_riders = riders
                    cur_atoms = [atom]
                    cur_tids = set(tids)
            else:
                if cur_riders and cur_atoms:
                    intervals.append(
                        SharedRideInterval(
                            travellers=cur_riders,
                            physical_run_id=phys_id,
                            trip_ids=tuple(sorted(cur_tids)),
                            line_name=cur_atoms[0].line_name,
                            mode=cur_atoms[0].mode,
                            board_stop_id=cur_atoms[0].from_stop_id,
                            alight_stop_id=cur_atoms[-1].to_stop_id,
                            departure_sec=cur_atoms[0].departure_sec,
                            arrival_sec=cur_atoms[-1].arrival_sec,
                            moving_seconds=sum(a.duration_sec for a in cur_atoms),
                        )
                    )
                    cur_riders = None
                    cur_atoms = []
                    cur_tids = set()

        if cur_riders and cur_atoms:
            intervals.append(
                SharedRideInterval(
                    travellers=cur_riders,
                    physical_run_id=phys_id,
                    trip_ids=tuple(sorted(cur_tids)),
                    line_name=cur_atoms[0].line_name,
                    mode=cur_atoms[0].mode,
                    board_stop_id=cur_atoms[0].from_stop_id,
                    alight_stop_id=cur_atoms[-1].to_stop_id,
                    departure_sec=cur_atoms[0].departure_sec,
                    arrival_sec=cur_atoms[-1].arrival_sec,
                    moving_seconds=sum(a.duration_sec for a in cur_atoms),
                )
            )
            # Only emit a split/handover event if cur_riders DO NOT all board the exact same next vehicle run together!
            end_stop = cur_atoms[-1].to_stop_id
            end_t = cur_atoms[-1].arrival_sec
            next_run_by_rider: dict[str, str | None] = {}
            for tid in cur_riders:
                later_atoms = [
                    a for a in journeys[tid].ride_atoms
                    if a.departure_sec >= end_t and a.physical_run_id != phys_id
                ]
                next_run_by_rider[tid] = later_atoms[0].physical_run_id if later_atoms else None

            distinct_next = set(next_run_by_rider.values())
            if len(distinct_next) > 1 or (
                distinct_next == {None}
                and len({journeys[t].steps[-1].to_stop_id for t in cur_riders if journeys[t].steps}) > 1
            ):
                continuing_elsewhere = [t for t, nr in next_run_by_rider.items() if nr is not None]
                finishing_here = [t for t, nr in next_run_by_rider.items() if nr is None]
                events.append(
                    CoordinationEvent(
                        kind="handover" if finishing_here else "split",
                        stop_id=end_stop,
                        time_sec=end_t,
                        staying_aboard=(),
                        joining_or_alighting=cur_riders,
                        physical_run_id=phys_id,
                        description=(
                            f"At {graph.stop_label(end_stop)}: {', '.join(cur_riders)} alight together from {cur_atoms[0].line_name}"
                            + (
                                f" ({', '.join(finishing_here)} at destination; {', '.join(continuing_elsewhere)} continue onward)."
                                if finishing_here and continuing_elsewhere
                                else " and transfer to separate onward services."
                            )
                        ),
                    )
                )

    intervals.sort(key=lambda iv: (iv.departure_sec, iv.arrival_sec, iv.physical_run_id))
    events.sort(key=lambda ev: (ev.time_sec, ev.stop_id))
    return tuple(intervals), tuple(events)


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
        for j_idx, other in enumerate(plans):
            if i == j_idx:
                continue
            other_uncertain = any(j.has_uncertain_transfer for j in other.journeys.values())
            if other_uncertain and not cand_uncertain:
                continue

            # Compare fares safely: other can only be <= on fare if other has known fare <= cand's known fare,
            # or both have identical unknown status
            fare_le = True
            fare_lt = False
            for t in tids:
                fo = other.journeys[t].fare.amount_pence if other.journeys[t].fare else None
                fc = cand.journeys[t].fare.amount_pence if cand.journeys[t].fare else None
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
        base = plan.baselines[t].fare.amount_pence if plan.baselines[t].fare else None
        cur = j.fare.amount_pence if j.fare else None
        if cur is None and pessimistic_fare is not None:
            cur = pessimistic_fare.get(t)
        if cur is not None and base is not None:
            score -= BALANCED_POINTS_PER_POUND * (cur - base) / 100.0
    return (round(score, 4), -plan.max_delay_sec, -plan.latest_arrival_sec)


def pessimistic_fares(plans: list[CollectivePlan]) -> dict[str, int]:
    """Most expensive known fare per traveller among the candidates (imputed for unknowns)."""
    worst: dict[str, int] = {}
    for p in plans:
        for t, j in p.journeys.items():
            if j.fare and j.fare.amount_pence is not None:
                worst[t] = max(worst.get(t, 0), j.fare.amount_pence)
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


def categorise_collective_plans(
    frontier: list[CollectivePlan],
    require_useful: bool = True,
) -> tuple[dict[str, CollectivePlan], tuple[CollectivePlan, ...]]:
    """Assign `Balanced`, `Fastest`, `Cheapest`, and `Maximum Time Together` views (`OPT-09`).

    `require_useful=False` is used when strict companion requirements already define which
    plans are acceptable: a lock satisfied by a short shared ride must not be dropped by
    the 5-minute usefulness threshold and silently replaced with separate travel.
    """
    shared_plans = [p for p in frontier if is_useful_shared_plan(p)] if require_useful else list(frontier)
    if not shared_plans:
        return {}, tuple(frontier)
    worst_known = pessimistic_fares(shared_plans)

    def balanced_key(p: CollectivePlan) -> tuple[float, int, int]:
        return _balanced_utility(p, worst_known)

    # Least total extra time over everyone's earliest arrival, then the worst individual delay,
    # then group completion. Ordering by last arrival first let one late traveller justify
    # large delays for everyone else (Experiment 04, S3).
    fastest = min(
        shared_plans,
        key=lambda p: (
            p.total_delay_sec,
            p.max_delay_sec,
            p.latest_arrival_sec,
            -p.accompanied_person_moving_sec,
        ),
    )
    max_together = max(
        shared_plans,
        key=lambda p: (
            p.accompanied_person_moving_sec,
            p.full_party_moving_sec,
            p.longest_continuous_shared_sec,
            -p.total_delay_sec,
        ),
    )
    balanced = max(shared_plans, key=balanced_key)

    # Cheapest: strictly among plans where ALL travellers have a known fare (`05-fares.md`).
    # A known fare of zero is a real price, so compare with `is None`, not truthiness.
    known_fare_plans = [p for p in shared_plans if p.all_fares_known]
    cheapest: CollectivePlan | None = None
    if known_fare_plans:
        cheapest = min(
            known_fare_plans,
            key=lambda p: (
                p.total_known_fare_pence if p.total_known_fare_pence is not None else 10**9,
                p.total_delay_sec,
                -p.accompanied_person_moving_sec,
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
        for t, c in sorted(p.comparison.items()):
            if c.fragile and c.tightest_connection is not None:
                spare, stop, cert = c.tightest_connection
                warnings.append(f"{t} has {spare}s spare at {stop} ({cert} time)")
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
