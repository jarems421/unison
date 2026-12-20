"""Collective planner: bounds, candidate generation, independent replay and categories.

Stages (each kept separate so a failure is attributable):

1. Validate the request. A traveller already aboard is represented explicitly; anything
   the model cannot represent returns `unsupported_request`, never `unreachable`.
2. Exact bounds per traveller (`routing.exact`): earliest arrival, detour deadline, exact
   profile, viable connections. The individual comparator is chosen among tied earliest
   journeys, cheapest known fare first, so savings are never inflated by an expensive tie.
3. Candidates: the exact split-tree search where the shape allows (one origin, k <= 4),
   bounded menus otherwise or when strict companions are requested, plus fare-class
   alternatives (bus/tram only, Zone-1-avoiding, TfL-only) so a cheaper option cannot
   disappear before pricing. Menu combination keeps strict locks inside the search.
4. Independent replay of every baseline and candidate (`validation.replay_plan`); anything
   that fails is removed before ranking, and a failing baseline stops the request.
5. Outcome: proven conflicts, plans not found within the searched candidates, no
   worthwhile sharing under the stated policy and successful plans are distinct statuses,
   and every result states its coverage. Nothing is relaxed automatically.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from itertools import product
import time

from unison.comparison import compare_plan
from unison.fares import evaluate_journey_fare
from unison.models import (
    COMPANION_MODES,
    TransferLeg,
    seated_successors,
    SHARED_MEASURES,
    CollectivePlan,
    format_clock_hhmm,
    CollectiveResult,
    CompanionConstraint,
    FareEstimate,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TravellerRequest,
    decision_fare,
)
from unison.recommendations import (
    CATEGORY_NOTES,
    balanced_score,
    categorise_collective_plans,
    extract_shared_intervals_and_events,
    filter_pareto_plans,
    fragile_warnings,
    pessimistic_fares,
)
from unison.routing.budget import Budget, BudgetExceeded
from unison.routing.exact import (
    FARE_CLASSES,
    PRICED_FAMILY,
    INF,
    Riding,
    TravellerBounds,
    compact,
    earliest_tie_alternatives,
    fare_class_mask,
    fewest_rides_journey,
    forward_earliest,
    later_boarding_ties,
    journeys_via_trip,
    journeys_via_trips,
    ride_key,
    origin_states,
    traveller_bounds,
)
from unison.routing import native_dp
from unison.routing.individual import CompiledTimetableIndex, find_individual_journeys
from unison.routing.split_tree import SplitTreeSolver
from unison.routing.witness import escort_journeys
from unison.validation import (
    ComparatorEvidence,
    PlanReplay,
    check_comparison,
    finalise_plan,
    replay_journey,
    replay_plan,
    revisits_station,
)

MAX_PARTY = 12
# Request bounds (Engineering 4.6, review C2): service limits on what a request may state, not product
# thresholds. A value outside them is refused, never clipped.
MAX_READY_SEC = 48 * 3600  # a ready time on the snapshot's service day (after-midnight times run past 24 h)
MAX_WALK_SEC = 3600  # an access or egress walk
MAX_DETOUR_SEC = 4 * 3600  # a detour allowance, and an escort's extra allowance
MAX_SHARED_SEC = 24 * 3600  # a companion requirement's minimum shared time
MENU_LIMIT = 24
ANCHORED_RUNS = 18
LOCK_COMBINATION_BUDGET = 200_000
DP_BEAM = 25_000
NEIGHBOURHOOD_LIMIT = 24  # plans one substitution away from a DP winner, kept per request
CHAIN_ANCHORS = 4  # a person's top shared runs that start a chain of two runs
CHAIN_LIMIT = 6  # chains kept per person (most time on runs others could share)
PEER_RUNS = 6  # runs other members' candidate journeys ride, anchored per person in a second pass
LOCK_ANCHORS = 6  # runs every member of a locked group could ride, anchored for each of them
PRICED_LIMIT = 6  # priced-family journeys per person outside the cap (cheapest, then most shareable)
CHANGE_SIBLINGS = 2  # per kept journey: the same vehicles and clocks, changing between them elsewhere


def _start_states(index: CompiledTimetableIndex, req: TravellerRequest) -> tuple[list, str | None]:
    """Start states for a traveller, or a reason the request cannot be represented."""
    if req.onboard is None:
        if not req.origins:
            return [], "no origin stops"
        return origin_states(req.origins, req.ready_time_sec), None
    if req.onboard.basis != "schedule":
        return [], ("a live vehicle match is not supported yet; give the dated trip and next call from the "
                    "timetable instead")
    trip = index.graph.trips.get(req.onboard.trip_id)
    if trip is None:
        return [], f"onboard trip {req.onboard.trip_id} is not in the timetable"
    if trip.trip_id not in index.trips_by_physical_run.get(index.graph.physical_run_id(trip.trip_id), ()):
        return [], f"onboard trip {req.onboard.trip_id} was left out of the index (its clocks are inconsistent)"
    for idx, call in enumerate(trip.calls):
        if call.seq == req.onboard.next_call_seq:
            if idx == 0:
                return [], "onboard state names the first call of its trip"
            prev = trip.calls[idx - 1]
            # The rider is aboard the movement prev -> call: the vehicle has reached prev (it may
            # still be standing there) and has not yet arrived at call (review F10).
            if req.ready_time_sec < prev.arrival_sec:
                return [], (f"the vehicle has not reached call {prev.seq} ({prev.stop_id}) at the request time, so "
                            f"nobody can be aboard between it and call {call.seq} yet")
            if call.arrival_sec < req.ready_time_sec:
                return [], "the next call was already passed at the request time"
            return [Riding(trip.trip_id, idx)], None
    return [], f"onboard trip has no call {req.onboard.next_call_seq}"


def _is_count(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _validate_request(
    travellers: tuple[TravellerRequest, ...], constraints: tuple[CompanionConstraint, ...],
    graph: TimetableGraph | None = None, allow_delivery: bool = False,
) -> str | None:
    """A reason the request cannot be planned as stated, or None. Annotations are not validation:
    every field a search or a promise depends on is checked here (review F3, Engineering 4.6 C1-C2)."""
    if not travellers:
        return "no travellers"
    if not all(isinstance(t, TravellerRequest) for t in travellers):
        return "every traveller must be a TravellerRequest"
    if not all(isinstance(c, CompanionConstraint) for c in constraints):
        return "every companion requirement must be a CompanionConstraint"
    ids = [t.traveller_id for t in travellers]
    if not all(isinstance(i, str) and i.strip() for i in ids):
        return "traveller ids must be non-empty strings"
    if len(ids) != len(set(ids)):
        return "traveller ids are not unique"
    if len(travellers) > MAX_PARTY:
        return f"party of {len(travellers)} exceeds the supported {MAX_PARTY}"
    for t in travellers:
        if not t.destinations:
            return f"{t.traveller_id} has no destination stops"
        if not _is_count(t.ready_time_sec) or not _is_count(t.max_detour_sec):
            return f"{t.traveller_id}: ready time and detour allowance must be whole non-negative seconds"
        if t.ready_time_sec > MAX_READY_SEC or t.max_detour_sec > MAX_DETOUR_SEC:
            return f"{t.traveller_id}: ready time or detour allowance is out of range"
        if any(not _is_count(a.walk_seconds) or a.walk_seconds > MAX_WALK_SEC for a in (*t.origins, *t.destinations)):
            return f"{t.traveller_id}: walking times must be whole seconds from 0 to {MAX_WALK_SEC}"
        # One entry per stop on each side (review C2): with two walking times for one stop, the
        # search kept the last one, so the order of a list could turn reachable into a proof of
        # the opposite. A stop is an access point; its walk is a fact, not an alternative.
        for side, stops in (("origin", t.origins), ("destination", t.destinations)):
            names = [a.stop_id for a in stops]
            if not all(isinstance(n, str) and n for n in names):
                return f"{t.traveller_id}: {side} stop ids must be non-empty strings"
            if len(names) != len(set(names)):
                return f"{t.traveller_id}: a {side} stop is listed twice"
            if graph is not None and any(n not in graph.stops for n in names):
                return f"{t.traveller_id}: {side} stop {next(n for n in names if n not in graph.stops)} is not in the timetable"
        if t.onboard is not None and t.origins:
            return f"{t.traveller_id} is described both as aboard a vehicle and as starting from origin stops"
        if t.onboard is not None and (not isinstance(t.onboard.trip_id, str) or not _is_count(t.onboard.next_call_seq)):
            return f"{t.traveller_id}: an onboard state needs a trip id and a whole call number"
    # Shared time is counted from each person's readiness, so a request with someone already
    # aboard needs one request moment that nobody is ready before; otherwise the same movement
    # would be clipped differently for different riders.
    moments = {t.ready_time_sec for t in travellers if t.onboard is not None}
    if len(moments) > 1:
        return "travellers already aboard must share one request time"
    if moments:
        early = [t.traveller_id for t in travellers if t.ready_time_sec < min(moments)]
        if early:
            return f"{', '.join(early)} would be ready before the request time of those already aboard"
    seen: set[tuple] = set()
    for c in constraints:
        if c.mode not in COMPANION_MODES:
            return (f"companion requirement {c.traveller_ids} has an unknown mode {c.mode!r}; "
                    f"expected one of {', '.join(COMPANION_MODES)}")
        if c.measure not in SHARED_MEASURES:
            return f"companion requirement {c.traveller_ids} has an unknown measure {c.measure!r}"
        if len(set(c.traveller_ids)) != len(c.traveller_ids):
            return f"companion requirement {c.traveller_ids} names someone twice"
        if len(set(c.traveller_ids)) < 2 or not set(c.traveller_ids) <= set(ids):
            return f"companion requirement {c.traveller_ids} names unknown or too few travellers"
        if not _is_count(c.min_shared_sec) or not _is_count(c.extra_allowance_sec):
            return f"companion requirement {c.traveller_ids}: times must be whole non-negative seconds"
        if c.min_shared_sec > MAX_SHARED_SEC or c.extra_allowance_sec > MAX_DETOUR_SEC:
            return f"companion requirement {c.traveller_ids}: a time is out of range"
        if c.mode == "escort_to_destination" and not allow_delivery:
            # Review C1: a delivery promise was checked by walk duration alone, so one escort could be
            # promised to two doors at once. Until escort actions are bound to a recipient, a door
            # and timed outward and return paths, delivery is refused, never downgraded.
            return (f"companion requirement {c.traveller_ids}: walking someone to their door is not offered in "
                    "this release; ask for a station handoff or a final ride together instead")
        if c.mode == "shared_segment":
            if c.escorted_traveller_id is not None or c.extra_allowance_sec:
                return (f"companion requirement {c.traveller_ids} names someone to escort or an escort allowance, "
                        "but its mode is plain shared riding")
        elif c.escorted_traveller_id not in c.traveller_ids:
            return "escorted traveller must be a member of the escort requirement"
        key = (frozenset(c.traveller_ids), c.mode, c.escorted_traveller_id, c.measure)
        if key in seen:
            return f"companion requirement {c.traveller_ids} ({c.mode}) is declared twice"
        seen.add(key)
    # One escort, one door (review C1): an escort's single out-and-back walk can serve several
    # recipients only if they all end at the same stops with the same walks; equal durations to
    # different doors are different promises.
    doors: dict[str, set] = {}
    by_id = {t.traveller_id: t for t in travellers}
    for c in constraints:
        if c.mode != "escort_to_destination":
            continue
        door = frozenset((a.stop_id, a.walk_seconds) for a in by_id[c.escorted_traveller_id].destinations)
        for e in c.escorts:
            doors.setdefault(e, set()).add(door)
    clash = sorted(e for e, ds in doors.items() if len(ds) > 1)
    if clash:
        return f"{', '.join(clash)} cannot walk people to two different doors at once"
    return None


def _priced(graph: TimetableGraph, j: IndividualJourney, req: TravellerRequest) -> IndividualJourney:
    if req.onboard is not None:
        fare = FareEstimate(None, "partial_or_unknown",
                            "Journey began before this request; the fare depends on the original tap")
    else:
        fare = evaluate_journey_fare(graph, j, req)
    return replace(j, fare=fare, started_aboard=req.onboard is not None)


def _ride_signature(j: IndividualJourney) -> tuple:
    return tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)), j.arrival_sec


def _shared_on(j: IndividualJourney, shared_atoms: set) -> int:
    """Seconds of this journey on movements someone else could also ride."""
    return sum(a.duration_sec for a in j.ride_atoms if (a.physical_run_id, a.from_seq, a.to_seq) in shared_atoms)


def _fare_rank(j: IndividualJourney) -> int:
    """A journey's price for ordering: decision-grade pence, unknown last. Approximations never
    order anything (review F6)."""
    f = decision_fare(j.fare)
    return INF if f is None else f


def _action_key(j: IndividualJourney) -> tuple:
    """Everything a person does, in order: rides by trip and calls, every leg on foot with its
    kind, ends and clock, and the arrival (two journeys equal here are the same instructions)."""
    return tuple((s.trip_id, s.from_seq, s.to_seq, s.in_seat_from_previous) if isinstance(s, RideLeg)
                 else (s.kind, s.from_stop_id, s.to_stop_id, s.start_sec, s.end_sec) for s in j.steps) + (j.arrival_sec,)


def _unique(journeys: list[IndividualJourney]) -> list[IndividualJourney]:
    """Distinct journeys by everything the person does (F10: two ties with the same rides but a
    different walk or price are different ties; collapsing them could drop an unpriced one)."""
    seen: dict[tuple, IndividualJourney] = {}
    for j in journeys:
        seen.setdefault(_action_key(j), j)
    return list(seen.values())


def _comparator(
    ties: list[IndividualJourney], req: TravellerRequest
) -> tuple[IndividualJourney, tuple[int, ...], int]:
    """The individual comparator among tied earliest journeys, their known fares and how many
    are unpriced. A tie without a price could be the cheapest, so the most practical tie is
    shown and savings are withheld rather than compared with an expensive tie."""
    fares = [decision_fare(j.fare) for j in ties if decision_fare(j.fare) is not None]
    unpriced = len(ties) - len(fares) if req.onboard is None else 0  # approximate counts as unpriced
    practical = (lambda j: (j.vehicle_changes, j.walking_sec, -j.leave_origin_sec))
    if unpriced or not fares:
        best = min(ties, key=practical)
    else:
        best = min((j for j in ties if decision_fare(j.fare) is not None),
                   key=lambda j: (decision_fare(j.fare), *practical(j)))
    return best, tuple(sorted(set(fares))), unpriced


def _split_tree_eligible(travellers: tuple[TravellerRequest, ...]) -> bool:
    first = travellers[0]
    return 2 <= len(travellers) <= 4 and all(
        t.onboard is None and t.origins == first.origins and t.ready_time_sec == first.ready_time_sec
        for t in travellers
    )


def _movements(j: IndividualJourney) -> dict[tuple[str, int], tuple[int, str]]:
    """Canonical movement identity (trip, from_seq) -> (duration, arrival stop)."""
    return {(a.trip_id, a.from_seq): (a.duration_sec, a.to_stop_id) for a in j.ride_atoms}


def _satisfies_constraint(
    journeys: dict[str, IndividualJourney],
    graph: TimetableGraph,
    constraint: CompanionConstraint,
) -> bool:
    """Whether these journeys keep the requirement (contract: `models.CompanionConstraint`).
    Replay checks the same contract again from the timetable (`validation.contract_problems`)."""
    members = set(constraint.traveller_ids)
    if not members.issubset(journeys.keys()):
        return False
    moves = {t: _movements(journeys[t]) for t in members}
    common = set.intersection(*(set(m) for m in moves.values()))
    any_member = next(iter(members))
    if constraint.measure == "continuous":
        succ = {t: seated_successors(journeys[t]) for t in members}
        best = 0
        for head in common:
            if any(all(succ[t].get(p) == head for t in members) for p in common):
                continue
            total, cur = 0, head
            while cur in common:
                total += moves[any_member][cur][0]
                nxt = {succ[t].get(cur) for t in members}
                if len(nxt) != 1 or None in nxt:
                    break
                cur = nxt.pop()
            best = max(best, total)
        together = best
    else:
        together = sum(moves[any_member][k][0] for k in common)
    if together < constraint.min_shared_sec:
        return False
    if constraint.mode == "shared_segment":
        return True
    r = constraint.escorted_traveller_id
    escorted = journeys[r].ride_atoms
    if not escorted or (escorted[-1].trip_id, escorted[-1].from_seq) not in common:
        return False
    if constraint.mode == "final_ride":
        return True
    handover = _final_alight(journeys[r])
    if handover is None:
        return False
    k_r, leg_r = handover
    r_tail = journeys[r].steps[k_r + 1:]
    for e in constraint.escorts:
        steps = journeys[e].steps
        k = next((i for i, s in enumerate(steps) if isinstance(s, RideLeg) and s.trip_id == leg_r.trip_id
                  and s.to_seq == leg_r.to_seq and not (i + 1 < len(steps) and isinstance(steps[i + 1], RideLeg)
                                                         and steps[i + 1].in_seat_from_previous)), None)
        if k is None:
            return False  # does not get off with the recipient
        if any(isinstance(s, RideLeg) and s.trip_id == leg_r.trip_id and s.from_seq >= leg_r.to_seq for s in steps[k + 1:]):
            return False  # back on the same train: staying aboard in effect
        if constraint.mode == "station_handoff" or journeys[r].arrival_sec == leg_r.arrival_sec:
            continue
        tail = steps[k + 1:]
        same_finish = tuple(tail) == tuple(r_tail) and journeys[e].arrival_sec == journeys[r].arrival_sec
        delivered = bool(tail) and isinstance(tail[0], TransferLeg) and tail[0].kind == "escort" and (
            tail[0].start_sec == leg_r.arrival_sec
            and tail[0].end_sec - tail[0].start_sec == 2 * (journeys[r].arrival_sec - leg_r.arrival_sec))
        if not (same_finish or delivered):
            return False
    return True


def _final_alight(j: IndividualJourney) -> tuple[int, RideLeg] | None:
    """Index and leg of the journey's last ride it gets off (not a stay-aboard continuation)."""
    rides = [(i, s) for i, s in enumerate(j.steps) if isinstance(s, RideLeg)]
    return rides[-1] if rides else None


def _viable_positions(index: CompiledTimetableIndex, req: TravellerRequest, b: TravellerBounds) -> set[int]:
    """Connections some journey of this traveller within their allowance can use (exact), plus
    the movement already in progress for someone aboard, which they ride whatever they choose."""
    positions = set(b.viable)
    if req.onboard is not None:
        (st,) = _start_states(index, req)[0]
        ct = compact(index)
        positions.add(ct.trip_conn_pos[ct.trip_idx[st.trip_id]][st.next_call_idx - 1])
    return positions


def _conflict_proof(
    index: CompiledTimetableIndex,
    req_by_id: dict[str, TravellerRequest],
    viable: dict[str, set[int]],
    c: CompanionConstraint,
) -> str | None:
    """A sound proof that requirement `c` cannot be met, as the sentence to show, or None.

    Every movement the members ride together is one each of them could use within their own
    allowance, so time together can never exceed the summed duration of the movements common
    to all their viable sets, counted from readiness (a ride in progress counts its remainder).
    """
    names = ", ".join(c.traveller_ids)
    common = set.intersection(*(viable[t] for t in c.traveller_ids))
    if not common:
        return (f"No vehicle movement can carry {names} together and still get each of them to their "
                "destination within their allowance (checked exactly over every connection each could use, "
                "including any ride already in progress).")
    ct = compact(index)
    ready = max(req_by_id[t].ready_time_sec for t in c.traveller_ids)
    possible = sum(max(0, ct.arr[p] - max(ct.dep[p], ready)) for p in common)
    if possible < c.min_shared_sec:
        return (f"{names} can ride together for at most {_duration(possible)} within their allowances, "
                f"even using every movement all of them could ride (including any ride already in progress); "
                f"the requirement is {_duration(c.min_shared_sec)} together.")
    return None


def _exact_claims(graph: TimetableGraph, split_tree_ok: bool, diagnostics: dict, gap: str | None,
                  horizon_sec: int) -> list[dict]:
    """What each exact part of the search claims, on which graph, horizon and restrictions."""
    claims = [{"claim": "each person's earliest arrival and viable connections", "graph": graph.graph_version,
               "horizon_sec": horizon_sec, "holds": gap is None, "qualification": gap or ""}]
    if split_tree_ok:
        qual = []
        if diagnostics.get("split_tree_banned_splits"):
            qual.append("a member's split point was excluded for histories whose earliest onward journey doubles "
                        "back; an alternative that does not double back can arrive later and is not searched")
        if diagnostics.get("split_tree_reconstruction_errors"):
            qual.append("reconstruction disagreed with the search; the affected plans were dropped")
        claims.append({"claim": "Pareto-optimal arrivals and accompanied seconds among one-origin split trees",
                       "graph": graph.graph_version, "objectives": ["arrival per person", "accompanied seconds"],
                       "restrictions": ["common origin and readiness", "no rejoining after a split",
                                        "joint paths never revisit a station", "solo legs are earliest arrivals"],
                       "holds": gap is None and not diagnostics.get("split_tree_reconstruction_errors"),
                       "qualification": "; ".join(([gap] if gap else []) + qual)})
    return claims


def _duration(sec: int) -> str:
    return f"{sec // 60} min {sec % 60} s" if sec % 60 else f"{sec // 60} min"


def _lock_components(
    ids: list[str], constraints: tuple[CompanionConstraint, ...]
) -> list[tuple[tuple[str, ...], tuple[CompanionConstraint, ...]]]:
    parent = {t: t for t in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in constraints:
        first = c.traveller_ids[0]
        for other in c.traveller_ids[1:]:
            parent[find(other)] = find(first)
    groups: dict[str, list[str]] = {}
    for t in ids:
        groups.setdefault(find(t), []).append(t)
    out = []
    for members in groups.values():
        cs = tuple(c for c in constraints if set(c.traveller_ids) <= set(members))
        out.append((tuple(members), cs))
    return out


def _assemble_lock_component(
    members: tuple[str, ...],
    cs: tuple[CompanionConstraint, ...],
    menus: dict[str, list[IndividualJourney]],
    graph: TimetableGraph,
    limit: int,
    budget: Budget | None = None,
) -> tuple[list[tuple[IndividualJourney, ...]], bool, int]:
    """Every combination of the component members' options that keeps its requirements, found by
    fail-first backtracking (Engineering 4.5, P6).

    Members in requirements are assigned first, those with fewest options first. A partial
    assignment is pruned when even the most the unassigned members could add cannot reach a
    requirement's shared time: the movements the assigned members share, intersected with the
    union of the movements any option of each unassigned member rides, is an upper bound on what
    the requirement can ever get. The old product enumerated options in menu order and spent its
    first 200,000 combinations on mutually impossible ones. Returns the combinations in member
    order, whether the node `limit` was reached (a bounded failure, never a proof) and the number
    of nodes visited."""
    moves = {t: [_movements(j) for j in menus[t]] for t in members}
    union = {t: set().union(*(set(m) for m in moves[t])) if moves[t] else set() for t in members}
    in_lock = {t for c in cs for t in c.traveller_ids}
    order = sorted(members, key=lambda t: (t not in in_lock, len(menus[t]), t))
    out: list[tuple[IndividualJourney, ...]] = []
    nodes = 0
    hit = False

    def bound_ok(assigned: dict[str, int]) -> bool:
        for c in cs:
            done = [t for t in c.traveller_ids if t in assigned]
            if not done:
                continue
            common = set(moves[done[0]][assigned[done[0]]])
            for t in done[1:]:
                common &= set(moves[t][assigned[t]])
            for t in c.traveller_ids:
                if t not in assigned:
                    common &= union[t]
            first = moves[done[0]][assigned[done[0]]]
            if sum(first[k][0] for k in common) < c.min_shared_sec:
                return False
        return True

    def extend(k: int, assigned: dict[str, int]) -> None:
        nonlocal nodes, hit
        if hit:
            return
        if k == len(order):
            jmap = {t: menus[t][i] for t, i in assigned.items()}
            if all(_satisfies_constraint(jmap, graph, c) for c in cs):
                out.append(tuple(jmap[t] for t in members))
            return
        t = order[k]
        for i in range(len(menus[t])):
            nodes += 1
            if budget is not None:
                budget.tick(1024)
            if nodes > limit:
                hit = True
                return
            assigned[t] = i
            if bound_ok(assigned):
                extend(k + 1, assigned)
            del assigned[t]

    extend(0, {})
    return out, hit, nodes


def _combine_layers_dp(
    layers: list[tuple[tuple[str, ...], list[tuple[IndividualJourney, ...]]]],
    baselines: dict[str, IndividualJourney],
    objective: str,
    budget: Budget | None = None,
    stats: dict[str, int] | None = None,
) -> tuple[dict[str, IndividualJourney] | None, bool]:
    """Occupancy DP over layers; a layer is one traveller or a locked group of travellers
    whose options already satisfy their companion requirements. Occupancy per movement
    shared across layers is capped at 2 (0, 1, >=2), which counts accompanied
    passenger-seconds exactly (research 06); sharing within one layer is counted directly.
    Returns the best assignment for `objective` and whether the beam truncated.

    Engineering 4: an option's movements, local sharing, delay and fare do not depend on the
    state, so they are computed once per option rather than once per state and option, and a
    state is keyed by its nonzero occupancies among movements later layers use (the same
    information as the full occupancy tuple, so the same states, order and result), and
    movements used by exactly the same options are merged into one class.
    """
    holders: dict[tuple[str, int], set[int]] = {}
    dur: dict[tuple[str, int], int] = {}
    # Prices that decide: decision-grade pence; an unknown one is imputed at the dearest known
    # price among that person's options (0 if none is known), so an approximation never changes
    # the result and an unknown price never looks cheaper than a known one (review F6).
    worst: dict[str, int] = {}
    for members, options in layers:
        for combo in options:
            for t, j in zip(members, combo):
                f = decision_fare(j.fare)
                if f is not None:
                    worst[t] = max(worst.get(t, 0), f)
    for li, (_, options) in enumerate(layers):
        for combo in options:
            for j in combo:
                for a in j.ride_atoms:
                    holders.setdefault((a.trip_id, a.from_seq), set()).add(li)
                    dur[(a.trip_id, a.from_seq)] = a.duration_sec
    universe = sorted(k for k, h in holders.items() if len(h) >= 2)
    idx_of = {k: i for i, k in enumerate(universe)}
    raw_rows: list[list[tuple[Counter, int, int, int]]] = []
    users: list[list[tuple[int, int, int]]] = [[] for _ in universe]  # movement -> (layer, option, riders)
    for li, (members, options) in enumerate(layers):
        rows = []
        for oi, combo in enumerate(options):
            counts = Counter(idx_of[(a.trip_id, a.from_seq)] for j in combo for a in j.ride_atoms
                             if (a.trip_id, a.from_seq) in idx_of)
            for a, n in counts.items():
                users[a].append((li, oi, n))
            # Movements no other layer can use still count when members of this (locked)
            # layer share them: n >= 2 riders contribute n x duration.
            local = Counter((a.trip_id, a.from_seq) for j in combo for a in j.ride_atoms
                            if (a.trip_id, a.from_seq) not in idx_of)
            local_inc = sum(dur[k] * n for k, n in local.items() if n >= 2)
            delay = sum(max(0, j.arrival_sec - baselines[t].arrival_sec) for t, j in zip(members, combo))
            fare = sum(decision_fare(j.fare) if decision_fare(j.fare) is not None else worst.get(t, 0)
                       for t, j in zip(members, combo))
            rows.append((counts, local_inc, delay, fare))
        raw_rows.append(rows)
    # Movements used by exactly the same options (with the same riders) have the same occupancy
    # in every state, and the gain is linear in duration, so each such class is one element with
    # their summed duration: the same states, scores and result over far fewer elements.
    class_of: dict[tuple, int] = {}
    cls = [class_of.setdefault(tuple(u), len(class_of)) for u in users]
    dur_u = [0] * len(class_of)
    last_layer = [0] * len(class_of)
    for a, c in enumerate(cls):
        dur_u[c] += dur[universe[a]]
        last_layer[c] = max(li for li, _, _ in users[a])
    def own_part(local_inc: int, delay: int, fare: int) -> float:
        """The objective's score for an option with no shared movement."""
        if objective == "max_together":
            return local_inc - 0.05 * delay
        if objective == "fastest":
            return -delay + 0.05 * local_inc
        if objective == "cheapest":
            return -10.0 * fare + 0.1 * local_inc - 0.2 * delay
        return local_inc - 1.2 * delay - 0.5 * fare

    # Options of a layer with the same shared usage reach the same next state from any state and
    # gain the same shared seconds there, so only the best of them (earliest on a tie) can win
    # it. Each group keeps the place of its first option, so states arise in the same order.
    all_rows: list[list[tuple[int, tuple, int, int, int]]] = []
    for rows in raw_rows:
        groups: dict[tuple, tuple[int, tuple, int, int, int]] = {}
        for oi, (counts, local_inc, delay, fare) in enumerate(rows):
            sig = tuple(sorted({cls[a]: n for a, n in counts.items()}.items()))
            best = groups.get(sig)
            if best is None or own_part(local_inc, delay, fare) > own_part(*best[2:]):
                groups[sig] = (oi, sig, local_inc, delay, fare)
        all_rows.append(list(groups.values()))
    # Engineering 4.5 (P9): the same transitions in the optional native kernel, when built and
    # enabled; this Python loop stays the reference (tests compare the two on every objective).
    if native_dp.enabled():
        try:
            choices, _, st, truncated = native_dp.combine(all_rows, dur_u, last_layer, objective, DP_BEAM, budget)
        except native_dp.NativeRejected:
            choices = "python"  # never trust a kernel that refused its input: use the reference
        if choices != "python":
            if stats is not None:
                stats["dp_transitions"] = stats.get("dp_transitions", 0) + st["dp_transitions"]
                stats["dp_states_max"] = max(stats.get("dp_states_max", 0), st["dp_states_max"])
                stats["dp_states_cut"] = stats.get("dp_states_cut", 0) + st["dp_states_cut"]
                stats["dp_native"] = stats.get("dp_native", 0) + 1
                for k in ("dp_native_prep_ms", "dp_native_kernel_ms"):
                    stats[k] = round(stats.get(k, 0) + st[k], 1)
            if choices is None:
                return None, truncated
            out: dict[str, IndividualJourney] = {}
            for (members, options), oi in zip(layers, choices):
                out.update(zip(members, options[oi]))
            return out, truncated
    choices, truncated = _reference_transitions(all_rows, dur_u, last_layer, objective, DP_BEAM, budget, stats)
    if choices is None:
        return None, truncated
    out: dict[str, IndividualJourney] = {}
    for (members, options), oi in zip(layers, choices):
        out.update(zip(members, options[oi]))
    return out, truncated


def _reference_transitions(all_rows: list, dur_u: list[int], last_layer: list[int], objective: str, beam: int,
                           budget: Budget | None = None, stats: dict | None = None) -> tuple[list[int] | None, bool]:
    """The DP's transition loop on prepared rows: the Python reference the native kernel reproduces
    (tests/test_native_dp.py and `native_dp.self_test` compare them). Returns the chosen option of
    each layer (None when no state survives) and whether the beam truncated."""
    # A state is its occupancy (0, 1 or 2) of every class a later layer uses, packed two bits
    # per class into one integer: cheap to update, hash and compare.
    states: dict[int, tuple[float, tuple[int, ...]]] = {0: (0.0, ())}
    truncated = False
    for li in range(len(all_rows)):
        rows = [(oi, tuple((2 * c, n, dur_u[c]) for c, n in sig), local_inc, delay, fare)
                for oi, sig, local_inc, delay, fare in all_rows[li]]
        later = 0
        for c, last in enumerate(last_layer):
            if last > li:
                later |= 3 << (2 * c)
        nxt: dict[int, tuple[float, tuple[int, ...]]] = {}
        for occ, (score, choices) in states.items():
            for oi, counts, local_inc, delay, fare in rows:
                if budget is not None:
                    budget.tick(4096)
                inc = local_inc
                key = occ
                for sh, n, d in counts:
                    o = (occ >> sh) & 3
                    key += ((o + n if o + n < 2 else 2) - o) << sh
                    for _ in range(n):
                        inc += (0, 2 * d, d)[o if o < 2 else 2]
                        o += 1
                key &= later
                if objective == "max_together":
                    delta = inc - 0.05 * delay
                elif objective == "fastest":
                    delta = -delay + 0.05 * inc
                elif objective == "cheapest":
                    delta = -10.0 * fare + 0.1 * inc - 0.2 * delay
                else:
                    delta = inc - 1.2 * delay - 0.5 * fare
                cand = (score + delta, choices + (oi,))
                if key not in nxt or cand[0] > nxt[key][0]:
                    nxt[key] = cand
        if stats is not None:
            stats["dp_transitions"] = stats.get("dp_transitions", 0) + len(states) * len(rows)
            stats["dp_states_max"] = max(stats.get("dp_states_max", 0), len(nxt))
            stats["dp_states_cut"] = stats.get("dp_states_cut", 0) + max(0, len(nxt) - beam)
        if len(nxt) > beam:
            truncated = True
            nxt = dict(sorted(nxt.items(), key=lambda kv: kv[1][0], reverse=True)[:beam])
            if budget is not None:
                budget.check()  # the cut is one sort, the longest step that cannot poll (Python reference)
        states = nxt
    if not states:
        return None, truncated
    _, choices = max(states.values(), key=lambda v: v[0])
    return list(choices), truncated


def _quick_outcome(jmap: dict[str, IndividualJourney], ids: list[str]) -> tuple:
    """Arrivals, time travelling, changes, accompanied seconds and decision-grade fares: the parts
    of the dominance vector that need no replay (recommendations._plan_metrics has them all)."""
    riders: Counter = Counter()
    dur: dict[tuple[str, int], int] = {}
    for j in jmap.values():
        for a in j.ride_atoms:
            riders[(a.trip_id, a.from_seq)] += 1
            dur[(a.trip_id, a.from_seq)] = a.duration_sec
    return (tuple(jmap[t].arrival_sec for t in ids), tuple(jmap[t].duration_after_leaving_sec for t in ids),
            sum(jmap[t].vehicle_changes for t in ids), sum(dur[k] * n for k, n in riders.items() if n >= 2),
            tuple(decision_fare(jmap[t].fare) for t in ids))


def _quick_dominates(a: tuple, b: tuple) -> bool:
    strict = False
    for x, y in (*zip(a[0], b[0]), *zip(a[1], b[1]), (a[2], b[2]), (b[3], a[3])):  # lower is better
        if x > y:
            return False
        strict |= x < y
    for x, y in zip(a[4], b[4]):
        if (x is None) != (y is None) or (x is not None and x > y):
            return False
        strict |= x is not None and x < y
    return strict


def _substitution_neighbourhood(
    layers: list[tuple[tuple[str, ...], list[tuple[IndividualJourney, ...]]]],
    winners: list[dict[str, IndividualJourney]],
    limit: int,
    budget: Budget | None = None,
) -> list[dict[str, IndividualJourney]]:
    """Plans one substitution away from each DP winner: one layer (a person, or a locked group as a
    whole, so its requirement still holds) takes another of its options. Those not dominated by
    their winner or by each other are kept, up to `limit`, most companionship first.

    A proxy objective returns one plan; a trade it does not price, such as a little less shared
    time for a later start and one change fewer, is then never offered (Engineering 4.5, P5: G21's
    earlier Balanced plan differed from the new one in one person only)."""
    if not winners:
        return []
    ids = sorted(winners[0])
    seen = {tuple(_action_key(w[t]) for t in ids) for w in winners}
    pool: list[tuple[tuple, dict[str, IndividualJourney]]] = [(_quick_outcome(w, ids), w) for w in winners]
    found: list[tuple[tuple, dict[str, IndividualJourney]]] = []
    for w in winners:
        base = _quick_outcome(w, ids)
        for members, options in layers:
            for combo in options:
                if budget is not None:
                    budget.tick(256)
                if all(w[t] is j for t, j in zip(members, combo)):
                    continue
                jm = dict(w)
                jm.update(zip(members, combo))
                key = tuple(_action_key(jm[t]) for t in ids)
                if key in seen:
                    continue
                seen.add(key)
                q = _quick_outcome(jm, ids)
                if not _quick_dominates(base, q):
                    found.append((q, jm))
    kept = []
    for q, jm in found:
        if budget is not None:
            budget.tick(16)
        if not any(_quick_dominates(o, q) for o, _ in pool + found):
            kept.append((q, jm))
    # One plan per outcome, practical trades first: the proxies already pursue companionship, so
    # what they miss is giving a little of it back for fewer changes or less time travelling.
    kept.sort(key=lambda x: (x[0][2], sum(x[0][1]), -x[0][3], sum(x[0][0]), tuple(_action_key(x[1][t]) for t in ids)))
    out, outcomes = [], set()
    for q, jm in kept:
        if q not in outcomes:
            outcomes.add(q)
            out.append(jm)
    return out[:limit]


def _change_point_siblings(kept: list[IndividualJourney], pool: list[IndividualJourney],
                           limit: int = CHANGE_SIBLINGS) -> list[IndividualJourney]:
    """Journeys from `pool` on the same vehicles as a kept journey, leaving and arriving at the same
    moments, that change between those vehicles at other calls (up to `limit` per kept journey).

    They are equal for the person, so a menu cap keeps whichever ranks first; but a companion changes
    at one particular call, and only the variant that changes there too keeps the two together across
    it (P10: G20's Engineering 4 Balanced plan was lost this way, a later change point that matched C's
    having lost its slot to new candidates)."""
    def vehicles(j: IndividualJourney) -> tuple:
        return tuple(s.trip_id for s in j.steps if isinstance(s, RideLeg)), j.leave_origin_sec, j.arrival_sec

    by_vehicles: dict[tuple, list[IndividualJourney]] = {}
    for j in pool:
        by_vehicles.setdefault(vehicles(j), []).append(j)
    have = {_action_key(j) for j in kept}
    out: list[IndividualJourney] = []
    for j in kept:
        added = 0
        for x in by_vehicles.get(vehicles(j), ()):
            if added == limit:
                break
            if _action_key(x) not in have:
                have.add(_action_key(x))
                out.append(x)
                added += 1
    return out


def _align_change_points(plans: list[dict[str, IndividualJourney]], menus: dict[str, list[IndividualJourney]],
                         limit: int = CHANGE_SIBLINGS, budget: Budget | None = None) -> list[dict[str, IndividualJourney]]:
    """Plans in which everyone changing between the same two vehicles at the same calls changes at
    another call instead, together, using change-point siblings from their own menus (the same
    vehicles and clocks, every other ride the same).

    Time together is then unchanged, but the longest uninterrupted ride (a dominance component) can
    grow; the DP's proxies do not price it and the neighbourhood moves one person at a time, so
    neither reaches such a plan (P10: G20's Engineering 4 Balanced plan has B and C change at the
    next call pair, 86 s more of one continuous ride). The full dominance order decides afterwards."""
    def legs(j: IndividualJourney) -> list[RideLeg]:
        return [x for x in j.steps if isinstance(x, RideLeg)]

    def vehicles(j: IndividualJourney) -> tuple:
        return tuple(x.trip_id for x in legs(j)), j.leave_origin_sec, j.arrival_sec

    by_vehicles: dict[tuple, list[IndividualJourney]] = {}
    for t, m in menus.items():
        for j in m:
            by_vehicles.setdefault((t, vehicles(j)), []).append(j)
    out: list[dict[str, IndividualJourney]] = []
    seen: set[tuple] = set()
    for jm in plans:
        groups: dict[tuple, list[tuple[str, int]]] = {}
        for t, j in jm.items():
            ls = legs(j)
            for k in range(len(ls) - 1):
                groups.setdefault((ls[k].trip_id, ls[k + 1].trip_id, ls[k].to_seq, ls[k + 1].from_seq), []).append((t, k))
        for (_, _, at_a, at_b), members in sorted(groups.items()):
            if len(members) < 2:
                continue
            common: set[tuple[int, int]] | None = None
            alternatives: dict[str, dict[tuple[int, int], IndividualJourney]] = {}
            for t, k in members:
                j = jm[t]
                ls = legs(j)
                mine: dict[tuple[int, int], IndividualJourney] = {}
                for x in by_vehicles.get((t, vehicles(j)), ()):
                    if budget is not None:
                        budget.tick(64)
                    lx = legs(x)
                    if len(lx) != len(ls) or (lx[k].from_seq, lx[k + 1].to_seq) != (ls[k].from_seq, ls[k + 1].to_seq):
                        continue
                    if any((lx[i].from_seq, lx[i].to_seq) != (ls[i].from_seq, ls[i].to_seq)
                           for i in range(len(ls)) if i not in (k, k + 1)):
                        continue
                    point = (lx[k].to_seq, lx[k + 1].from_seq)
                    if point != (at_a, at_b):
                        mine.setdefault(point, x)
                alternatives[t] = mine
                common = set(mine) if common is None else common & set(mine)
            for point in sorted(common or ())[:limit]:
                new = dict(jm)
                new.update({t: alternatives[t][point] for t, _ in members})
                key = tuple(_action_key(new[t]) for t in sorted(new))
                if key not in seen:
                    seen.add(key)
                    out.append(new)
    return out


def _merge_identical_plans(plans: list[CollectivePlan], budget: Budget | None = None) -> list[CollectivePlan]:
    """Collapse plans whose travellers do exactly the same things (rides, every leg on foot and its
    clock, arrival), recording every source. Equal rides with different walks stay apart (F10)."""
    merged: dict[tuple, CollectivePlan] = {}
    for p in plans:
        if budget is not None:
            budget.tick(256)
        key = tuple((t, _action_key(p.journeys[t])) for t in sorted(p.journeys))
        prev = merged.get(key)
        if prev is None:
            merged[key] = p
        elif p.source not in prev.source.split("+"):
            merged[key] = replace(prev, source=f"{prev.source}+{p.source}")
    return list(merged.values())


def _plan(graph: TimetableGraph, jmap: dict[str, IndividualJourney],
          baselines: dict[str, IndividualJourney], source: str) -> CollectivePlan:
    intervals, events = extract_shared_intervals_and_events(graph, jmap)
    return CollectivePlan(journeys=jmap, baselines=baselines, shared_intervals=intervals,
                          events=events, source=source)


def _result(status: str, graph: TimetableGraph, **kw) -> CollectiveResult:
    base = dict(baselines={}, recommended_by_category={}, alternatives=(), fallback_separate={})
    base.update(kw)
    return CollectiveResult(status=status, graph_version=graph.graph_version,  # type: ignore[arg-type]
                            service_date=graph.service_date, **base)


def plan_collective_journey(
    index: CompiledTimetableIndex,
    travellers: tuple[TravellerRequest, ...],
    companion_constraints: tuple[CompanionConstraint, ...] = (),
    horizon_padding_sec: int = 7200,
    max_changes: int = 4,
    cartesian_exact_limit: int = 12000,
    use_split_tree: bool = True,
    menu_search: str = "runs",
    budget_sec: float | None = None,
    trace: dict | None = None,
    budget: Budget | None = None,
    memory_mb: float | None = None,
    allow_delivery: bool = False,
) -> CollectiveResult:
    """Plan coordinated journeys for 1..12 travellers (see the module docstring).

    `menu_search` (menus run when the split tree does not cover the request or a strict
    companion requirement is present):
    - "runs" (default since Engineering 4): each menu holds the traveller's tied earliest and
      fare-class journeys plus, for each candidate shared run, the exact earliest and longest
      journeys through it, built from the forward scan and profile already computed.
    - "auto": the Engineering 1-3 menus from bounded label searches ("never" is an alias).
    - "always": the label-search menus even when the split tree covers the request (validation).
    Coverage of whatever ran is reported in `result.coverage`.

    Heuristic knobs, not guarantees (Engineering 4.5): `max_changes` caps changes only inside the
    label-search menus (`menu_search="auto"`/`"always"`); run-anchored menus and the split tree are
    bounded by each person's detour allowance instead, so a plan may contain more changes.
    `cartesian_exact_limit` decides when menus are combined exhaustively rather than by the DP.

    `budget_sec` bounds planner wall time cooperatively. A search that reaches it returns
    `search_incomplete`, naming the stage, and claims nothing about what exists. Every result
    records wall milliseconds per stage in `search_diagnostics` (`stage_ms_*`).

    `trace` (diagnostics only, off by default): a dict the planner fills with the objects seen
    at each stage (menus, combined candidates, replayed, frontier), so an experiment can report
    which witnesses each stage removed or added. It retains every candidate; never use it in
    a performance run.

    `allow_delivery` (experimental, never set by the trial service): accept escort_to_destination
    requirements. Refused by default (review C1) until escort actions are bound to a door.

    `budget` (instead of `budget_sec`) lets a caller cancel the search from elsewhere or inject a
    clock; `memory_mb` stops a search whose process grows past that ceiling. However it stops, the
    result is `search_incomplete`, naming the stage and the cause, and nothing found so far is
    published: the budget is checked once more just before a result is returned.
    """
    budget = budget or Budget(budget_sec, memory_mb=memory_mb)
    # One canonical order (Engineering 4.5 validation): menus, combination layers and beam ties follow
    # traveller order, so the order a caller lists people in must not change the result.
    travellers = tuple(sorted(travellers, key=lambda t: str(getattr(t, "traveller_id", ""))))
    companion_constraints = tuple(companion_constraints)
    try:
        res = _plan_collective_journey(index, travellers, companion_constraints, horizon_padding_sec, max_changes,
                                       cartesian_exact_limit, use_split_tree, menu_search, budget, trace,
                                       allow_delivery)
        budget.check()  # nothing is published after expiry or cancellation (review F9)
    except BudgetExceeded as stop:
        stages = budget.finish()
        cause = {"time": f"reached its {budget.seconds or 0:g} s budget", "cancelled": "was cancelled",
                 "memory": f"passed its {budget.memory_mb or 0:g} MB memory ceiling"}[stop.cause]
        res = _result("search_incomplete", index.graph, conflicts=(
            f"The search {cause} during {stop.stage} and stopped. Nothing is claimed about which plans exist; "
            "run again without the limit or with a larger one.",),
            coverage={"search": f"stopped ({stop.cause})", "complete": False, "proof_eligible": False,
                      "limits": [f"Stopped: {cause}"]},
            search_diagnostics={"stopped_in_stage": stop.stage, "stopped_because": stop.cause})
        res.search_diagnostics.update({f"stage_ms_{k}": v for k, v in stages.items()})
        res.search_diagnostics["max_poll_gap_ms"] = round(budget.max_poll_gap_ms, 1)
        return replace(res, requests=travellers, constraints=companion_constraints)
    res.search_diagnostics.update({f"stage_ms_{k}": v for k, v in budget.finish().items()})
    res.search_diagnostics["max_poll_gap_ms"] = round(budget.max_poll_gap_ms, 1)
    return replace(res, requests=travellers, constraints=companion_constraints)


def _plan_collective_journey(
    index: CompiledTimetableIndex,
    travellers: tuple[TravellerRequest, ...],
    companion_constraints: tuple[CompanionConstraint, ...],
    horizon_padding_sec: int,
    max_changes: int,
    cartesian_exact_limit: int,
    use_split_tree: bool,
    menu_search: str,
    budget: Budget,
    trace: dict | None = None,
    allow_delivery: bool = False,
) -> CollectiveResult:
    t_start = time.perf_counter()
    graph = index.graph
    problem = _validate_request(travellers, companion_constraints, graph, allow_delivery)
    if problem:
        return _result("unsupported_request", graph, conflicts=(problem,))
    window = graph.time_window_sec
    if window is not None:
        outside = [t.traveller_id for t in travellers if not window[0] <= t.ready_time_sec <= window[1]]
        if outside:
            return _result("unsupported_request", graph, conflicts=(
                f"{', '.join(outside)}: ready outside the timetable window "
                f"({format_clock_hhmm(window[0])}-{format_clock_hhmm(window[1])}); this snapshot cannot plan it.",))

    def proof_gap(until: int) -> str | None:
        """Why a negative verdict about service up to `until` cannot be proven, or None.
        A search over an incomplete timetable or an unordered zero-time cycle finds less than
        exists, so it may report a gap but never an impossibility (Engineering 4.5, F1)."""
        if not index.proof_eligible:
            return "the timetable has zero-second connections that depend on each other in a cycle"
        if window is not None and until > window[1]:
            return (f"the timetable window ends at {format_clock_hhmm(window[1])}, before "
                    f"{format_clock_hhmm(until)}; later service is not in this snapshot")
        return None

    # Stage 2: exact bounds and a fairly priced individual comparator per traveller
    budget.stage("individual")
    req_by_id = {r.traveller_id: r for r in travellers}
    # An escort may knowingly take extra time to accompany someone (GRP-10): their deadline grows
    allowance = {t: r.max_detour_sec + max((c.extra_allowance_sec for c in companion_constraints if t in c.escorts),
                                          default=0) for t, r in req_by_id.items()}
    bounds: dict[str, TravellerBounds] = {}
    baselines: dict[str, IndividualJourney] = {}
    tie_fares: dict[str, tuple[int, ...]] = {}
    ties_unpriced: dict[str, int] = {}
    tie_pool: dict[str, list[IndividualJourney]] = {}
    class_journeys: dict[str, dict[str, IndividualJourney]] = {}
    for req in travellers:
        budget.check()
        starts, why = _start_states(index, req)
        if why:
            return _result("unsupported_request", graph, conflicts=(f"{req.traveller_id}: {why}",))
        dest = {d.stop_id: d.walk_seconds for d in req.destinations}
        b = traveller_bounds(index, req.traveller_id, starts, dest,
                             req.ready_time_sec, allowance[req.traveller_id], horizon_padding_sec, budget=budget)
        if b.baseline is None:
            gap = proof_gap(req.ready_time_sec + horizon_padding_sec)
            if gap:
                return _result("no_plan_found", graph, conflicts=(
                    f"No journey was found for {req.traveller_id} within {horizon_padding_sec // 60} minutes of being "
                    f"ready, but this is not proven: {gap}.",),
                    coverage={"search": "exact scan", "complete": False, "proof_eligible": False, "limits": [gap]})
            return _result("unreachable_traveller", graph, conflicts=(
                f"{req.traveller_id} has no journey within {horizon_padding_sec // 60} minutes of being ready.",),
                coverage={"search": "exact scan", "complete": True, "proof_eligible": True})
        bounds[req.traveller_id] = b
        options = [b.baseline]
        classes: dict[str, IndividualJourney] = {}
        if req.onboard is None:
            options += earliest_tie_alternatives(index, req.traveller_id, req.origins,
                                                 req.ready_time_sec, b, dest)
            fewest = fewest_rides_journey(index, req.traveller_id, starts, dest, req.ready_time_sec,
                                          b.earliest_arrival, positions=b.viable_sorted)
            if fewest is not None:
                options.append(fewest)
            # boarding the last vehicle later by another feeder (P5), from the scan's earliest
            # journey and the fewest-rides one only, so menus do not grow with every origin stop
            for j in [b.baseline] + ([fewest] if fewest is not None else []):
                options.extend(later_boarding_ties(index, req.traveller_id, b, j, req.ready_time_sec, dest))
            for name in FARE_CLASSES:
                res = forward_earliest(index, req.traveller_id, starts, dest, req.ready_time_sec,
                                       ready_time_sec=req.ready_time_sec, mask=fare_class_mask(index, name),
                                       cutoff_sec=b.deadline, positions=b.viable_sorted)
                if res.journey is not None and res.arrival_sec <= b.deadline:
                    classes[name] = _priced(graph, res.journey, req)
                    if res.arrival_sec == b.earliest_arrival:
                        options.append(res.journey)
        tie_pool[req.traveller_id] = _unique([_priced(graph, j, req) for j in options])
        baselines[req.traveller_id], tie_fares[req.traveller_id], ties_unpriced[req.traveller_id] = (
            _comparator(tie_pool[req.traveller_id], req))
        class_journeys[req.traveller_id] = classes
    deadlines = {t: b.deadline for t, b in bounds.items()}

    # Every baseline must survive independent replay before anything is compared with it, and so
    # must every tied journey a comparison will cite (a tie that does not replay is not evidence)
    budget.stage("baseline_replay")
    for t in tie_pool:
        good = [j for j in tie_pool[t] if replay_journey(graph, req_by_id[t], j, deadlines[t],
                                                       index.default_same_stop_transfer_sec).ok]
        if len(good) != len(tie_pool[t]):
            tie_pool[t] = good or tie_pool[t][:1]  # the baseline itself is checked just below
            baselines[t], tie_fares[t], ties_unpriced[t] = _comparator(tie_pool[t], req_by_id[t])
    for t, j in baselines.items():
        rep = replay_journey(graph, req_by_id[t], j, deadlines[t], index.default_same_stop_transfer_sec)
        if not rep.ok:
            return _result("search_error", graph, conflicts=tuple(f"baseline {t}: {r}" for r in rep.reasons[:5]),
                           search_diagnostics={"failing_trace": " | ".join(rep.trace[-4:])})

    if len(travellers) == 1:
        req = travellers[0]
        best = baselines[req.traveller_id]
        rep = replay_journey(graph, req, best, None, index.default_same_stop_transfer_sec)
        plan = replace(_plan(graph, {req.traveller_id: best}, baselines, "exact"),
                       categories=("Fastest", "Balanced"),
                       explanation="Earliest arrival; cheapest of the tied earliest journeys found.")
        plan = replace(plan, comparison=compare_plan(plan, {req.traveller_id: rep}, tie_fares, ties_unpriced))
        check = replay_plan(graph, req_by_id, plan, (), deadlines, index.default_same_stop_transfer_sec)
        if not check.ok:
            return _result("search_error", graph, conflicts=tuple(check.reasons[:5]))
        if fragile_warnings(plan):
            plan = replace(plan, explanation=f"{plan.explanation} [{'; '.join(fragile_warnings(plan))}]")
        gap = proof_gap(deadlines[req.traveller_id])
        return _result("ok", graph, baselines=baselines, recommended_by_category={"Balanced": plan, "Fastest": plan},
                       alternatives=(plan,), fallback_separate=baselines,
                       coverage={"search": "exact earliest arrival", "complete": gap is None, "proof_eligible": gap is None,
                                 "limits": ["Earliest arrival is exact for this graph and transfer policy."
                                            if gap is None else f"Earliest arrival is not proven: {gap}."]})

    # Product rule (founder, Round 1): no doubling back unless it is genuinely faster, i.e. unless
    # every earliest journey known for that person doubles back. One verdict for every search.
    revisit_exempt = {t for t in req_by_id if all(revisits_station(graph, j) for j in tie_pool[t])}

    # Stage 3: candidates
    budget.stage("menus")
    # The split tree's plans cannot get an escort off with the person they hand over to, or walk
    # them to the door (it has no such legs): with such a requirement it only costs time (G27 spent
    # minutes there; Engineering 4.5, research 15). Menus with escort witnesses cover the request.
    escorting = any(c.mode in ("station_handoff", "escort_to_destination") for c in companion_constraints)
    split_tree_ok = use_split_tree and _split_tree_eligible(travellers) and not escorting
    run_menu = menu_search == "always" or not split_tree_ok or bool(companion_constraints)
    limits: list[str] = []
    candidate_plans: list[CollectivePlan] = []
    search_parts: list[str] = []
    diagnostics: dict[str, int | float | str] = {}
    lock_budget_hit = False
    menus: dict[str, list[IndividualJourney]] = {}
    priced_family: dict[str, list[IndividualJourney]] = {}

    if run_menu:
        search_parts.append("bounded_menus")
        earliest_arr = {t: b.earliest_arrival for t, b in bounds.items()}
        ct = compact(index)
        viable_conns_by_traveller: dict[str, list] = {}
        viable_atoms_by_traveller: dict[str, set[tuple[str, int, int]]] = {}
        for req in travellers:
            positions = _viable_positions(index, req, bounds[req.traveller_id])
            conns = [index.connections_fwd[pos] for pos in sorted(positions)]
            viable_conns_by_traveller[req.traveller_id] = conns
            viable_atoms_by_traveller[req.traveller_id] = {
                (c.physical_run_id, c.atom.from_seq, c.atom.to_seq) for c in conns
            }
        menu_gap_sec: dict[str, int] = {}
        # Step 2: Intersect Viable RideAtoms Across Travellers to Discover All Shareable Runs
        atom_frequency: Counter[tuple[str, int, int]] = Counter()
        for aset in viable_atoms_by_traveller.values():
            for ak in aset:
                atom_frequency[ak] += 1

        shared_viable_atoms = {ak for ak, cnt in atom_frequency.items() if cnt >= 2}
        candidate_shared_runs_by_traveller: dict[str, list[str]] = {}
        run_shared_duration: Counter[str] = Counter()
        for phys_id, tids in index.trips_by_physical_run.items():
            for tid in tids:
                tr = graph.trips[tid]
                for idx in range(len(tr.calls) - 1):
                    ak = (phys_id, tr.calls[idx].seq, tr.calls[idx + 1].seq)
                    if ak in shared_viable_atoms:
                        run_shared_duration[phys_id] += (
                            tr.calls[idx + 1].arrival_sec - tr.calls[idx].departure_sec
                        )

        # Anchor slots are reserved by companion (P5, "distinct companion opportunity"): for each
        # other person, the runs both could ride, by the time both could share on them, taken in
        # turn. Ranking all runs by shared time across everyone filled the slots with long
        # parallel trains and left out the one a particular companion takes (G19: Central 167).
        atom_dur = {(c.physical_run_id, c.atom.from_seq, c.atom.to_seq): c.atom.duration_sec
                    for conns in viable_conns_by_traveller.values() for c in conns}
        for req in travellers:
            me = req.traveller_id
            per_companion: list[list[str]] = []
            for other in sorted(viable_atoms_by_traveller):
                if other == me:
                    continue
                both: Counter[str] = Counter()
                for ak in viable_atoms_by_traveller[me] & viable_atoms_by_traveller[other]:
                    both[ak[0]] += atom_dur[ak]
                per_companion.append(sorted(both, key=lambda r: (-both[r], -run_shared_duration[r], r)))
            ranked_runs: list[str] = []
            depth = 0
            while len(ranked_runs) < ANCHORED_RUNS and any(depth < len(x) for x in per_companion):
                for runs in per_companion:
                    if depth < len(runs) and runs[depth] not in ranked_runs and len(ranked_runs) < ANCHORED_RUNS:
                        ranked_runs.append(runs[depth])
                depth += 1
            candidate_shared_runs_by_traveller[me] = ranked_runs
        # Required before optional (P6): for each locked group, the runs all its members could ride,
        # by the time all of them could share on them, join every member's anchors.
        for members, cs in _lock_components([r.traveller_id for r in travellers], companion_constraints):
            if not cs or len(members) < 2:
                continue
            together: Counter[str] = Counter()
            for ak in set.intersection(*(viable_atoms_by_traveller[t] for t in members)):
                together[ak[0]] += atom_dur[ak]
            for run in sorted(together, key=lambda r: (-together[r], r))[:LOCK_ANCHORS]:
                for t in members:
                    if run not in candidate_shared_runs_by_traveller[t]:
                        candidate_shared_runs_by_traveller[t].append(run)

        # Step 3: Build Enriched Candidate Menu per Traveller (Baselines + Ties + Fare Diversity + Run-Anchored!)
        has_escort = any(c.mode == "escort_to_destination" for c in companion_constraints)
        generated: dict[str, tuple[list, list, list, dict]] = {}
        if menu_search == "runs":
            # Exact menus (Engineering 4): the traveller's tied earliest and fare-class journeys,
            # and for each candidate shared run the exact earliest and longest journeys through
            # it, from the forward scan and profile already computed. No label search.
            shared_on = (lambda j: sum(a.duration_sec for a in j.ride_atoms  # noqa: E731
                                       if (a.physical_run_id, a.from_seq, a.to_seq) in shared_viable_atoms))

            def anchored(req: TravellerRequest, runs: list[str], top: list[str], roomy: dict,
                         chain_from: set[str] | None = None) -> list:
                tid, b = req.traveller_id, bounds[req.traveller_id]
                dest_t = {d.stop_id: d.walk_seconds for d in req.destinations}
                ok = (lambda j, t=tid: t in revisit_exempt or not revisits_station(graph, j))  # noqa: E731
                out, chains = [], []
                for phys_run in runs:
                    budget.check()
                    via = journeys_via_trip(index, tid, b, b.reach, phys_run, dest_t, req.ready_time_sec,
                                            siblings=roomy, admissible=ok, origins=req.origins)
                    out.extend(via)
                    if (phys_run in top if chain_from is None else phys_run in chain_from) and via:
                        # Paired anchors (P5): aboard this run where the person boards it, on to another
                        # of their top runs; the earliest prefix to the second run rarely uses the first.
                        boardings: dict[int, IndividualJourney] = {}
                        for j in via:  # the scan's earliest boarding and the direct later one
                            leg = next(x for x in j.steps if isinstance(x, RideLeg) and x.trip_id == phys_run)
                            boardings.setdefault(leg.from_seq, j)
                        for j in boardings.values():
                            chains.extend(journeys_via_trips(index, tid, b, j, phys_run, top, dest_t,
                                                             req.ready_time_sec, admissible=ok))
                chains = sorted(_unique(chains), key=lambda j: (-shared_on(j), j.arrival_sec, _action_key(j)))
                diagnostics["menu_chains"] = int(diagnostics.get("menu_chains", 0)) + min(len(chains), CHAIN_LIMIT)
                return out + chains[:CHAIN_LIMIT]

            for req in travellers:
                tid = req.traveller_id
                b = bounds[tid]
                dest_t = {d.stop_id: d.walk_seconds for d in req.destinations}
                roomy: dict[tuple, IndividualJourney] = {}
                runs = candidate_shared_runs_by_traveller[tid]
                generated[tid] = (list(tie_pool[tid]) + list(class_journeys[tid].values()), [],
                                  anchored(req, runs, runs[:CHAIN_ANCHORS], roomy), roomy)
                # A priced family through the same runs (P5): journeys in the priced network are priced
                # from verified tables, so a fully priced shared plan, and Cheapest, exist whenever the
                # runs allow one. Exact within that network, by the person's own deadline.
                if req.onboard is None:
                    starts, _ = _start_states(index, req)
                    ok = (lambda j, t=tid: t in revisit_exempt or not revisits_station(graph, j))  # noqa: E731
                    priced_mask = fare_class_mask(index, PRICED_FAMILY)
                    fb = traveller_bounds(index, tid, starts, dest_t, req.ready_time_sec, allowance[tid],
                                          horizon_padding_sec, mask=priced_mask, deadline_sec=b.deadline,
                                          positions=[q for q in b.viable_sorted if priced_mask[q]])
                    if fb.baseline is not None:
                        budget.check()
                        family = [fb.baseline]
                        for phys_run in runs:
                            ti = ct.trip_idx.get(phys_run)
                            if ti is None or not fare_class_mask(index, PRICED_FAMILY)[ct.trip_conn_pos[ti][0]]:
                                continue
                            family.extend(journeys_via_trip(index, tid, fb, fb.reach, phys_run, dest_t,
                                                            req.ready_time_sec, admissible=ok))
                        priced_family[tid] = family
            # Peer runs (P5, targeted shared prefixes): the vehicles the others' candidate journeys
            # actually ride, which this person could board too, by the time both could share on them.
            # Among parallel trains the useful one is the one a companion takes (G19: A's Central
            # 167 to the District train C rides; B's own anchors were other Central trains).
            rides_of = {t: {x.trip_id for j in g[0] + g[2] for x in j.steps if isinstance(x, RideLeg)}
                        for t, g in generated.items()}
            for req in travellers:
                tid = req.traveller_id
                b = bounds[tid]
                mine = set(candidate_shared_runs_by_traveller[tid])
                score: Counter[str] = Counter()
                for other, rides in rides_of.items():
                    if other == tid:
                        continue
                    both = viable_atoms_by_traveller[tid] & viable_atoms_by_traveller[other]
                    for ak in both:
                        if ak[0] in rides and ak[0] not in mine:
                            score[ak[0]] += atom_dur[ak]
                peers = sorted(score, key=lambda r: (-score[r], r))[:PEER_RUNS]
                # Chains between the vehicles companions take: from this person's runs that others
                # ride (or the new peer runs) on to any other run others ride.
                others = set().union(*(r for t, r in rides_of.items() if t != tid)) if len(rides_of) > 1 else set()
                reach_ok = {r for r in others if ct.trip_idx.get(r) in b.reach.boarded_call}
                ranked = sorted(reach_ok, key=lambda r: (-run_shared_duration[r], r))[:PEER_RUNS + CHAIN_ANCHORS]
                own = sorted(mine & others, key=lambda r: (-run_shared_duration[r], r))[:CHAIN_ANCHORS]
                starts_from = set(peers) | set(own)
                if peers or starts_from:
                    base, guided, anch, roomy = generated[tid]
                    runs = peers + sorted(starts_from - set(peers))
                    anch.extend(anchored(req, runs, ranked, roomy, chain_from=starts_from))
                    diagnostics["menu_peer_runs"] = int(diagnostics.get("menu_peer_runs", 0)) + len(peers)
        for req in travellers:
            tid = req.traveller_id
            deadline = bounds[tid].deadline
            v_slice = viable_conns_by_traveller[tid]

            if menu_search == "runs":
                base_candidates, guided_candidates, anchored_candidates, roomy = generated[tid]
            else:
                # 3a. Unconstrained individual journeys (retaining earliest ties + Zone-1-free options)
                base_candidates = find_individual_journeys(
                    index=index,
                    req=req,
                    max_arrival_sec=deadline,
                    max_changes=max_changes,
                    slack_sec=min(req.max_detour_sec, 420),
                    shared_atoms_bonus=None,
                    allow_hub_revisit=False,
                    connections_slice=v_slice,
                    budget=budget,
                )
                # 3b. Shared-atom-guided search (surfaces multi-leg shared trunks automatically)
                guided_candidates = (
                    find_individual_journeys(
                        index=index,
                        req=req,
                        max_arrival_sec=deadline,
                        max_changes=max_changes,
                        slack_sec=req.max_detour_sec,
                        shared_atoms_bonus=shared_viable_atoms,
                        allow_hub_revisit=has_escort,
                        connections_slice=v_slice,
                        budget=budget,
                    )
                    if shared_viable_atoms
                    else []
                )

                # 3c. Explicit Run-Conditioned queries for top candidate shared physical runs
                # Guarantees recovery of individually Pareto-dominated shared services (`02-code-and-reuse.md`)!
                anchored_candidates: list[IndividualJourney] = []
                existing_runs = {
                    s.physical_run_id
                    for j in (base_candidates + guided_candidates)
                    for s in j.steps
                    if isinstance(s, RideLeg)
                }
                for phys_run in candidate_shared_runs_by_traveller[tid]:
                    if phys_run in existing_runs and not has_escort:
                        continue
                    forced = find_individual_journeys(
                        index=index,
                        req=req,
                        max_arrival_sec=deadline,
                        max_changes=max_changes,
                        slack_sec=req.max_detour_sec,
                        shared_atoms_bonus=shared_viable_atoms,
                        required_physical_run_id=phys_run,
                        allow_hub_revisit=has_escort,
                        connections_slice=v_slice,
                        budget=budget,
                    )
                    anchored_candidates.extend(forced[:3])
            # Merge, deduplicate, and price whole-path itineraries
            merged: dict[tuple, IndividualJourney] = {}
            for j in base_candidates + guided_candidates + anchored_candidates:
                sig = (
                    tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)),
                    j.arrival_sec,
                )
                prev = merged.get(sig)
                if prev is None or j.leave_origin_sec > prev.leave_origin_sec:
                    merged[sig] = _priced(graph, j, req)

            # Admission before any slot is spent (P5, review F8): a journey that doubles back can never
            # be part of an acceptable plan for this person, so it never takes a menu, beam or lock
            # slot from one that can.
            admitted = [j for j in merged.values() if tid in revisit_exempt or not revisits_station(graph, j)]
            diagnostics["menu_inadmissible_dropped"] = (int(diagnostics.get("menu_inadmissible_dropped", 0))
                                                        + len(merged) - len(admitted))
            menu_list = sorted(
                admitted,
                key=lambda j: (
                    j.arrival_sec,
                    j.vehicle_changes,
                    -j.leave_origin_sec,
                    _fare_rank(j),
                    _action_key(j),
                ),
            )
            menu_earliest = min((j.arrival_sec for j in base_candidates), default=INF)
            menu_gap_sec[tid] = menu_earliest - baselines[tid].arrival_sec
            diagnostics["menu_raw_total"] = int(diagnostics.get("menu_raw_total", 0)) + len(menu_list)
            if trace is not None:
                trace.setdefault("raw", {})[tid] = list(menu_list)

            # Keep bounded diverse menu per traveller (preserving all earliest ties + shared-atom options + lowest-fare)
            uncapped = list(menu_list)
            if len(menu_list) > MENU_LIMIT:
                earliest_ties = [j for j in menu_list if j.arrival_sec == baselines[tid].arrival_sec]
                # decision-grade prices only: an approximation must not decide which journeys stay (F6)
                cheapest_opts = sorted(
                    [j for j in menu_list if decision_fare(j.fare) is not None],
                    key=lambda j: (decision_fare(j.fare), j.arrival_sec, _action_key(j)),  # type: ignore[arg-type]
                )[:4]
                shared_rich = sorted(
                    menu_list,
                    key=lambda j: (
                        -sum(
                            a.duration_sec
                            for a in j.ride_atoms
                            if (a.physical_run_id, a.from_seq, a.to_seq) in shared_viable_atoms
                        ),
                        j.arrival_sec,
                    ),
                )[:14]
                keep_map = {
                    (tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)), j.arrival_sec): j
                    for j in (earliest_ties + cheapest_opts + shared_rich)
                }
                menu_list = list(keep_map.values())
            if menu_search == "runs":
                # A kept journey's roomier sibling (same rides to its alighting point, same arrival,
                # more spare time at the next change) joins outside the cap, so offering a robust
                # continuation never displaces another journey (review A).
                kept = {ride_key(j) for j in menu_list}
                for j in list(menu_list):
                    r = roomy.get(ride_key(j))
                    if r is not None and ride_key(r) not in kept:
                        kept.add(ride_key(r))
                        menu_list.append(_priced(graph, r, req))
                # The priced family joins outside the cap too, decision-grade journeys only, so a
                # priced alternative never displaces a shared one and is never displaced by it.
                have = {_action_key(j) for j in menu_list}
                fam = [_priced(graph, j, req) for j in priced_family.get(tid, ())]
                fam = sorted((pj for pj in fam if decision_fare(pj.fare) is not None and _action_key(pj) not in have
                              and (tid in revisit_exempt or not revisits_station(graph, pj))),
                             key=lambda j: (decision_fare(j.fare), -_shared_on(j, shared_viable_atoms), j.arrival_sec,
                                            _action_key(j)))
                for pj in _unique(fam)[:PRICED_LIMIT]:
                    menu_list.append(pj)
                    diagnostics["menu_priced_family"] = int(diagnostics.get("menu_priced_family", 0)) + 1
                # Change-point siblings of every journey kept so far join outside the cap as well (P10),
                # so where two people ride the same two vehicles they can also change at the same call.
                siblings = _change_point_siblings(menu_list, uncapped)
                menu_list.extend(siblings)
                diagnostics["menu_change_siblings"] = int(diagnostics.get("menu_change_siblings", 0)) + len(siblings)
            menus[tid] = menu_list

        # Obligations before options: an escort's menu holds, for every journey of the person they
        # escort, a journey getting off with them there (and for delivery, walking them to the door
        # and back), outside the cap, so a handover or delivery is never lost to menu size.
        witnesses = 0
        for c in companion_constraints:
            if c.mode not in ("station_handoff", "escort_to_destination"):
                continue
            r = c.escorted_traveller_id
            for e in c.escorts:
                have = {_action_key(j) for j in menus[e]}
                for rj in menus[r]:
                    for j in escort_journeys(index, req_by_id[e], bounds[e], rj, c.mode == "escort_to_destination",
                                             budget):
                        key = _action_key(j)
                        if key not in have:
                            have.add(key)
                            menus[e].append(_priced(graph, j, req_by_id[e]))
                            witnesses += 1
        if witnesses:
            diagnostics["escort_witnesses"] = witnesses

        t_ids = [r.traveller_id for r in travellers]
        menu_product = 1
        for tid in t_ids:
            menu_product *= max(1, len(menus[tid]))
        diagnostics["menu_product_size"] = menu_product
        diagnostics["menu_options_total"] = sum(len(m) for m in menus.values())
        if trace is not None:
            trace["menus"] = {t: list(m) for t, m in menus.items()}
        diagnostics.update({f"menu_missed_earliest_sec_{t}": g for t, g in menu_gap_sec.items() if g})
        largest = max((len(m) for m in menus.values()), default=0)
        if menu_search == "runs":
            limits.append("The max_changes setting applies only to label-search menus; these menus are bounded by "
                          "each person's detour allowance, not by a number of changes.")
            limits.append(f"Menus hold up to {largest} journey{'' if largest == 1 else 's'} per traveller: tied earliest "
                          f"and fare-class journeys; for up to {ANCHORED_RUNS} shared runs, exact journeys through each "
                          "(earliest, latest admissible and longest exits, later boardings); chains of two runs from "
                          f"the top {CHAIN_ANCHORS}; up to {PEER_RUNS} runs other members ride; and up to {PRICED_LIMIT} "
                          "journeys in the priced network. A better or feasible plan can exist outside them.")
        else:
            limits.append(f"Menus are bounded (up to {largest} journeys per traveller: {MENU_LIMIT} diverse plus "
                          f"every tied earliest journey; {ANCHORED_RUNS} shared runs forced, 3 journeys each): a "
                          "better or feasible plan can exist outside them.")
        if menu_product <= cartesian_exact_limit:
            budget.stage("combination")
            for combo in product(*(menus[t] for t in t_ids)):
                budget.tick(256)
                jmap = dict(zip(t_ids, combo))
                if all(_satisfies_constraint(jmap, graph, c) for c in companion_constraints):
                    candidate_plans.append(_plan(graph, jmap, baselines, "menu"))
        else:
            # Locked travellers are combined first and only lock-satisfying combinations enter
            # the DP, so a requirement can never be lost before it is checked (review R5).
            layers: list[tuple[tuple[str, ...], list[tuple[IndividualJourney, ...]]]] = []
            lock_checked = 0
            budget.stage("lock_assembly")
            for members, cs in _lock_components(t_ids, companion_constraints):
                if not cs:
                    layers.append((members, [(j,) for j in menus[members[0]]]))
                    continue
                options, hit, nodes = _assemble_lock_component(members, cs, menus, graph, LOCK_COMBINATION_BUDGET,
                                                               budget)
                lock_checked += nodes
                lock_budget_hit |= hit
                layers.append((members, options))
            if companion_constraints:
                diagnostics["lock_combinations_checked"] = lock_checked
                diagnostics["lock_combinations_kept"] = sum(len(o) for m, o in layers if len(m) > 1)
            truncated_any = False
            dp_stats: dict[str, int] = {}
            if all(opts for _, opts in layers):
                seen: set[tuple] = set()
                budget.stage("combination")
                # Protected lanes (P5): before scalar compression can discard them, the best plan in
                # which nobody is delayed, and the cheapest in which every price is decision-grade,
                # are searched on their own restricted menus.
                lanes = [(objective, layers) for objective in ("balanced", "fastest", "cheapest", "max_together")]
                no_delay = [(m, [o for o in opts if all(j.arrival_sec == baselines[t].arrival_sec for t, j in zip(m, o))])
                            for m, opts in layers]
                if all(opts for _, opts in no_delay):
                    lanes.append(("max_together", no_delay))
                known = [(m, [o for o in opts if all(decision_fare(j.fare) is not None for j in o)]) for m, opts in layers]
                if all(opts for _, opts in known):
                    lanes.append(("cheapest", known))
                winners: list[dict[str, IndividualJourney]] = []
                for objective, lane in lanes:
                    budget.check()
                    sol, truncated = _combine_layers_dp(lane, baselines, objective, budget, dp_stats)
                    truncated_any |= truncated
                    if sol is None:
                        continue
                    sig = tuple((t, _action_key(sol[t])) for t in t_ids)  # full actions (F10)
                    if sig not in seen:
                        seen.add(sig)
                        winners.append(sol)
                        candidate_plans.append(_plan(graph, sol, baselines, "menu"))
                neighbours = _substitution_neighbourhood(layers, winners, NEIGHBOURHOOD_LIMIT, budget)
                diagnostics["neighbourhood_plans"] = len(neighbours)
                aligned = _align_change_points(winners + neighbours, menus, budget=budget)
                diagnostics["aligned_change_plans"] = len(aligned)
                neighbours = neighbours + aligned
                for jm in neighbours:
                    budget.tick(4)
                    candidate_plans.append(_plan(graph, jm, baselines, "menu"))
            diagnostics.update(dp_stats)
            limits.append("Large groups are combined by dynamic programming, one plan per proxy objective.")
            if truncated_any:
                limits.append(f"The combination search was truncated at {DP_BEAM} states.")
            if lock_budget_hit:
                limits.append(f"The search for combinations keeping the companion requirements stopped after "
                              f"{LOCK_COMBINATION_BUDGET} steps; a combination may exist beyond them.")

    if split_tree_ok:
        search_parts.append("exact_split_tree")
        budget.stage("split_tree")
        solver = SplitTreeSolver(index, travellers, precomputed_bounds=bounds, revisit_exempt=revisit_exempt)
        solver.budget = budget
        st_res = solver.solve()
        diagnostics["split_tree_status"] = st_res.status
        diagnostics["split_tree_reconstruction_errors"] = len(st_res.consistency_errors)
        for key in ("pareto_outcomes", "banned_splits", "backtrack_iterations"):
            if key in st_res.diagnostics:
                diagnostics[f"split_tree_{key}"] = st_res.diagnostics[key]
        for ep in st_res.plans:
            jmap = {t: _priced(graph, j, req_by_id[t]) for t, j in ep.journeys.items()}
            if all(_satisfies_constraint(jmap, graph, c) for c in companion_constraints):
                candidate_plans.append(_plan(graph, jmap, baselines, "split_tree"))
        limits.append("Split-tree search is exact for one-origin plans on each person's arrival and minutes "
                      "together; fares, changes and walking are not search objectives.")
        if st_res.diagnostics.get("banned_splits"):
            limits.append("Travellers may not double back after leaving the group; this conservative rule can "
                          "remove a valid plan.")

    # Fare-class alternatives: everyone on their bus-only / Zone-1-avoiding / TfL-only journey,
    # and everyone on their individually cheapest journey found. Shared riding is credited
    # wherever those journeys coincide.
    budget.stage("fare_class_plans")
    fare_sets: list[dict[str, IndividualJourney]] = []
    for name in FARE_CLASSES:
        fare_sets.append({t: class_journeys[t].get(name, baselines[t]) for t in req_by_id})
    cheapest_each = {}
    for t in req_by_id:
        pool = [baselines[t], *class_journeys[t].values()]
        cheapest_each[t] = min(pool, key=lambda j: (_fare_rank(j), j.arrival_sec, _action_key(j)))
    fare_sets.append(cheapest_each)
    for jmap in fare_sets:
        if all(_satisfies_constraint(jmap, graph, c) for c in companion_constraints):
            candidate_plans.append(_plan(graph, jmap, baselines, "fare_class"))

    candidate_plans = _merge_identical_plans(candidate_plans, budget)
    if trace is not None:
        trace["combined"] = list(candidate_plans)
    backtracking_base = revisit_exempt
    before = len(candidate_plans)
    admissible_plans = []
    for p in candidate_plans:
        budget.tick(64)
        if not any(revisits_station(graph, j) and t not in backtracking_base for t, j in p.journeys.items()):
            admissible_plans.append(p)
    candidate_plans = admissible_plans
    diagnostics["dropped_backtracking_plans"] = before - len(candidate_plans)
    if trace is not None:
        trace["admissible"] = list(candidate_plans)

    # Stage 4: independent replay gate
    budget.stage("replay_gate")
    replayed: list[tuple[CollectivePlan, PlanReplay]] = []
    rejected: Counter[str] = Counter()
    replay_cache: dict = {}  # member replays are shared by thousands of candidate plans
    for p in candidate_plans:
        budget.tick(16)
        rep = replay_plan(graph, req_by_id, p, companion_constraints, deadlines,
                          index.default_same_stop_transfer_sec, cache=replay_cache)
        if rep.ok:
            replayed.append((p, rep))
        else:
            rejected[rep.reasons[0].split(": ", 1)[-1][:80]] += 1

    # A journey the group search found that reaches someone's earliest arrival is one of their
    # tied individual options too, so it joins the comparator pool before any saving is
    # stated. Each such journey has just passed replay as a plan member. Plans share the
    # `baselines` dict, so a changed comparator is seen by every plan.
    cheaper_solo: dict[str, tuple[int, int]] = {}
    for t, req in req_by_id.items():
        if req.onboard is not None:
            continue
        found = [p.journeys[t] for p, _ in replayed]
        tie_pool[t] = _unique(tie_pool[t] + [j for j in found if j.arrival_sec == bounds[t].earliest_arrival])
        baselines[t], tie_fares[t], ties_unpriced[t] = _comparator(tie_pool[t], req)
        base_fare = decision_fare(baselines[t].fare)
        priced_found = [j for j in found if decision_fare(j.fare) is not None]
        if base_fare is not None and priced_found:
            cheap = min(priced_found, key=lambda j: (decision_fare(j.fare), j.arrival_sec))
            if decision_fare(cheap.fare) < base_fare:  # type: ignore[operator]
                cheaper_solo[t] = (decision_fare(cheap.fare), cheap.arrival_sec)  # type: ignore[assignment]
    # Comparator evidence is fixed here, once, before anything is ranked; every comparison is built
    # from it and the final gate re-derives each one from it independently.
    version = f"{graph.graph_version}|comparator:tied-earliest+group-found|policy:{index.default_same_stop_transfer_sec}"
    evidence = {t: ComparatorEvidence(t, baselines[t], tie_fares[t], ties_unpriced[t], cheaper_solo.get(t), version)
                for t in req_by_id}
    # The comparison is built from replay results, then replayed too, so every number a person
    # is shown has been checked against the timetable and the plan's own data.
    valid: list[CollectivePlan] = []
    for p, rep in replayed:
        budget.tick(16)
        p = replace(p, comparison=compare_plan(p, rep.members, tie_fares, ties_unpriced, cheaper_solo))
        # The journeys, sharing and locks were replayed above for this very plan; only the new
        # comparison needs checking, against the same replayed members.
        problems = check_comparison(p, req_by_id, rep.members)
        if not problems:
            valid.append(p)
        else:
            rejected[problems[0].split(": ", 1)[-1][:80]] += 1
    diagnostics["replay_checked"] = len(candidate_plans)
    diagnostics["replay_journeys_unique"] = len(replay_cache)
    diagnostics["replay_rejected"] = sum(rejected.values())
    for reason, n in rejected.most_common(3):
        diagnostics[f"replay_reason: {reason}"] = n
    diagnostics["search"] = "+".join(search_parts) or "fare_classes_only"
    diagnostics["elapsed_ms"] = round((time.perf_counter() - t_start) * 1000.0, 1)
    limits.append("Cheapest compares the plans found plus bus/tram-only, Zone-1-avoiding, TfL-only and "
                  "priced-network journeys for each traveller. Only decision-grade prices decide; an estimate or a "
                  "missing price is never treated as known.")
    gap_all = proof_gap(max(deadlines.values()))
    if gap_all:
        limits.append(f"Exactness claims are withheld: {gap_all}.")
    coverage: dict[str, object] = {
        "search": diagnostics["search"],
        "complete": False,
        "limits": limits,
        "category_notes": CATEGORY_NOTES,
        "proof_eligible": gap_all is None,
        "exact_claims": _exact_claims(graph, split_tree_ok, diagnostics, gap_all, horizon_padding_sec),
    }
    common = dict(baselines=baselines, fallback_separate=baselines, search_diagnostics=diagnostics,
                  coverage=coverage)

    # Stage 5: outcome
    budget.stage("ranking")
    if not valid and companion_constraints:
        viable = {t: _viable_positions(index, r, bounds[t]) for t, r in req_by_id.items()}
        proofs = [proof for c in companion_constraints if (proof := _conflict_proof(index, req_by_id, viable, c))]
        gap = proof_gap(max(deadlines.values()))
        if proofs and gap:
            return _result("no_plan_found", graph, conflicts=(
                f"No plan meeting the companion requirements was found, and none appears possible, but this is not "
                f"proven: {gap}. Separate journeys are shown only as a proposal to relax the requirements.",),
                **common)
        if proofs:
            msgs = tuple(f"{proof} Separate journeys are shown only as a proposal to relax this requirement."
                         for proof in proofs)
            return _result("constraint_conflict_proven", graph, conflicts=msgs, **common)
        return _result("no_plan_found", graph, conflicts=(
            "No plan in the searched candidates meets the companion requirements. The search does not cover "
            "every combination, so a feasible plan may exist. Separate journeys are shown only as a proposal "
            "to relax the requirements.",), **common)

    frontier = filter_pareto_plans(valid, poll=lambda: budget.tick(16))
    diagnostics["pareto_input"] = len(valid)
    diagnostics["pareto_output"] = len(frontier)
    # Final gate, separate from candidate replay: nothing reaches a category, an alternative or an
    # explanation without a complete, independently re-derived comparison (review F7).
    budget.stage("final_gate")
    price = (lambda j, r: _priced(graph, j, r).fare)  # noqa: E731
    gated: list[CollectivePlan] = []
    final_rejected: Counter[str] = Counter()
    for p in frontier:
        budget.tick(4)
        problems = finalise_plan(graph, req_by_id, p, companion_constraints, deadlines, evidence, price,
                                 index.default_same_stop_transfer_sec, cache=replay_cache)
        if problems:
            final_rejected[problems[0].split(": ", 1)[-1][:80]] += 1
        else:
            gated.append(p)
    diagnostics["final_gate_rejected"] = sum(final_rejected.values())
    for reason, n in final_rejected.most_common(2):
        diagnostics[f"final_gate_reason: {reason}"] = n
    frontier = gated
    budget.stage("ranking")
    if trace is not None:
        trace["valid"] = list(valid)
        trace["frontier"] = list(frontier)
    worst = pessimistic_fares(frontier)  # one imputation for ranking, the fallback and explanations
    by_category, ranked_shared = categorise_collective_plans(frontier, require_useful=not companion_constraints,
                                                             pessimistic_fare=worst)
    if trace is not None:
        trace["displayed"] = dict(by_category)
    if not by_category and companion_constraints:
        return _result("no_plan_found", graph, conflicts=("No acceptable plan was found among the searched "
                                                          "candidates.",),
                       frontier=tuple(frontier), **common)
    not_worth_it = (
        not companion_constraints and bool(by_category) and balanced_score(by_category["Balanced"], worst) <= 0
    )
    if not by_category or not_worth_it:
        if not_worth_it:
            diagnostics["best_balanced_score"] = round(balanced_score(by_category["Balanced"], worst), 1)
        return _result("no_worthwhile_shared_route", graph, alternatives=ranked_shared if not_worth_it else (),
                       frontier=tuple(frontier), conflicts=((
                           "Every shared option found costs more than it gives under the provisional Balanced "
                           "rule; fastest separate journeys returned (shared options listed as alternatives). "
                           "The search is not exhaustive over fares, so a worthwhile option may exist."
                       ) if not_worth_it else (
                           "No shared riding of at least 5 continuous minutes was found among the searched plans "
                           "within the detour allowances; fastest separate journeys returned. "
                           + ("The split-tree search maximises time together exactly for one-origin groups, but "
                              "continuity and the no-doubling-back rule are not search objectives."
                              if split_tree_ok else "The searched candidates are bounded, so such riding may exist.")
                       ),), **common)
    return _result("ok", graph, recommended_by_category=by_category, alternatives=ranked_shared,
                   frontier=tuple(frontier), **common)
