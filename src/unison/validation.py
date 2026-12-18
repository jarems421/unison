"""Independent replay of journeys and plans, from the request to the destination.

The replay never trusts a journey's own bookkeeping. It walks the steps with an explicit
state (at the origin, ready at a stop, or aboard a trip at a call) and re-reads from the
timetable graph every call, time, pick-up/set-down right, stay-seated link, transfer edge
and its minimum, walking time, origin access and destination egress. A journey is valid
only if the replayed arrival equals the claimed one exactly. Failures carry a reason and
the trace up to the failing step, so a defect can be reproduced in a tiny test.

This catches the stitching failures seen in Phase 0 (disconnected rides, instant changes,
phantom through-running, double fares) and anything a solver reconstructs incorrectly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from unison.models import (
    CollectivePlan,
    CompanionConstraint,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TransferEdge,
    TransferLeg,
    TravellerRequest,
)

DEFAULT_SAME_STOP_SEC = 60  # matches CompiledTimetableIndex.default_same_stop_transfer_sec


@dataclass
class ReplayResult:
    traveller_id: str
    ok: bool = True
    arrival_sec: int | None = None
    reasons: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    transfers_by_certainty: dict[str, int] = field(default_factory=dict)
    # Smallest spare time before a departure after a change: (seconds, stop, certainty)
    tightest_connection: tuple[int, str, str] | None = None
    movements: list[tuple[str, int, int, int]] = field(default_factory=list)  # (trip, from_seq, dep, arr)

    def fail(self, reason: str) -> None:
        self.ok = False
        self.reasons.append(reason)


def _edge(graph: TimetableGraph, u: str, v: str, default_same_stop: int) -> TransferEdge | None:
    for e in graph.transfers_from.get(u, ()):
        if e.to_stop_id == v:
            return e
    if u == v:
        return TransferEdge(u, v, default_same_stop, 0, "same_platform", "estimated")
    return None


def replay_journey(
    graph: TimetableGraph,
    req: TravellerRequest,
    journey: IndividualJourney,
    deadline_sec: int | None = None,
    default_same_stop_sec: int = DEFAULT_SAME_STOP_SEC,
) -> ReplayResult:
    r = ReplayResult(journey.traveller_id)
    if journey.traveller_id != req.traveller_id:
        r.fail("journey belongs to a different traveller")
    if journey.ready_time_sec != req.ready_time_sec:
        r.fail("journey readiness differs from the request")
    origins = {a.stop_id: a.walk_seconds for a in req.origins}
    dests = {a.stop_id: a.walk_seconds for a in req.destinations}

    # state: ("origin", t) | ("stop", stop, ready_t, now) | ("aboard", trip, seq, now) | ("done", t)
    if req.onboard is not None:
        trip = graph.trips.get(req.onboard.trip_id)
        idx = None if trip is None else next(
            (i for i, c in enumerate(trip.calls) if c.seq == req.onboard.next_call_seq), None)
        if trip is None or not idx:
            r.fail("onboard state names an unknown trip or call")
            return r
        state: tuple = ("riding", trip.trip_id, trip.calls[idx - 1].seq, req.ready_time_sec)
    else:
        state = ("origin", req.ready_time_sec)
    if journey.leave_origin_sec < req.ready_time_sec:
        r.fail("leaves before ready")

    steps = journey.steps
    for i, s in enumerate(steps):
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        r.trace.append(f"{state[0]}@{state[-1]} -> {type(s).__name__}:{getattr(s, 'kind', '')}"
                       f"{getattr(s, 'trip_id', '')} {s.from_stop_id}->{s.to_stop_id}")
        if isinstance(s, RideLeg):
            trip = graph.trips.get(s.trip_id)
            if trip is None:
                r.fail(f"step {i}: unknown trip {s.trip_id}")
                return r
            by_seq = {c.seq: (k, c) for k, c in enumerate(trip.calls)}
            if s.from_seq not in by_seq or s.to_seq not in by_seq or s.from_seq >= s.to_seq:
                r.fail(f"step {i}: invalid call range {s.from_seq}->{s.to_seq} on {s.trip_id}")
                return r
            bk, board = by_seq[s.from_seq]
            ak, alight = by_seq[s.to_seq]
            if (board.stop_id, alight.stop_id) != (s.from_stop_id, s.to_stop_id):
                r.fail(f"step {i}: stops differ from the timetable on {s.trip_id}")
            if (board.departure_sec, alight.arrival_sec) != (s.departure_sec, s.arrival_sec):
                r.fail(f"step {i}: times differ from the timetable on {s.trip_id}")
            if state[0] == "riding":
                if s.trip_id != state[1] or s.from_seq != state[2]:
                    r.fail(f"step {i}: first ride is not the vehicle the traveller is aboard")
            elif s.in_seat_from_previous:
                if state[0] != "aboard":
                    r.fail(f"step {i}: stay-seated leg without a preceding ride")
                else:
                    links = graph.in_seat_links.get((state[1], state[2]), ())
                    if not any(l.to_trip_id == s.trip_id and l.to_seq == s.from_seq for l in links):
                        r.fail(f"step {i}: no stay-aboard link {state[1]}@{state[2]} -> {s.trip_id}@{s.from_seq}")
            else:
                if state[0] == "aboard":
                    r.fail(f"step {i}: boards {s.trip_id} without alighting or a change")
                elif state[0] == "origin":
                    if s.from_stop_id not in origins or origins[s.from_stop_id] != 0:
                        r.fail(f"step {i}: first boarding is not at an origin stop")
                    ready = state[1]
                    if board.departure_sec < ready:
                        r.fail(f"step {i}: departs before the traveller is ready")
                elif state[0] == "stop":
                    if state[1] != s.from_stop_id:
                        r.fail(f"step {i}: boards at {s.from_stop_id} but traveller is at {state[1]}")
                    if board.departure_sec < state[2]:
                        r.fail(f"step {i}: departs {board.departure_sec} before ready at {state[2]}")
                    elif state[4] is not None:
                        margin = board.departure_sec - state[2]
                        if r.tightest_connection is None or margin < r.tightest_connection[0]:
                            r.tightest_connection = (margin, s.from_stop_id, state[4])
                else:
                    r.fail(f"step {i}: ride after the journey ended")
                if not board.pickup_allowed:
                    r.fail(f"step {i}: boards {s.trip_id} where pick-up is not allowed")
            for k in range(bk, ak):
                c0, c1 = trip.calls[k], trip.calls[k + 1]
                r.movements.append((trip.trip_id, c0.seq, c0.departure_sec, c1.arrival_sec))
            through = isinstance(nxt, RideLeg) and nxt.in_seat_from_previous
            if not through and not alight.dropoff_allowed:
                r.fail(f"step {i}: alights {s.trip_id} where set-down is not allowed")
            state = ("aboard", trip.trip_id, s.to_seq, alight.arrival_sec)
            continue

        # TransferLeg
        assert isinstance(s, TransferLeg)
        now = state[-1] if state[0] != "stop" else state[3]
        if s.start_sec < now:
            r.fail(f"step {i}: {s.kind} starts before the previous step ends")
        if s.kind == "egress":
            here = state[1] if state[0] in ("stop", "aboard") else None
            if state[0] == "aboard":
                here = s.from_stop_id if _alight_stop(graph, state) == s.from_stop_id else None
            if s.from_stop_id != here:
                r.fail(f"step {i}: egress from {s.from_stop_id} but traveller is elsewhere")
            if s.from_stop_id not in dests:
                r.fail(f"step {i}: {s.from_stop_id} is not an accepted destination stop")
            elif s.end_sec - s.start_sec < dests[s.from_stop_id]:
                r.fail(f"step {i}: egress shorter than the {dests[s.from_stop_id]} s walk")
            state = ("done", s.end_sec)
            continue
        if s.from_stop_id == "ORIGIN":
            if state[0] != "origin":
                r.fail(f"step {i}: origin access after leaving")
            if s.to_stop_id not in origins:
                r.fail(f"step {i}: access to {s.to_stop_id}, which is not an origin stop")
            elif s.walk_seconds != origins[s.to_stop_id] or s.end_sec - s.start_sec < origins[s.to_stop_id]:
                r.fail(f"step {i}: access walk differs from the request")
            state = ("stop", s.to_stop_id, s.end_sec, s.end_sec, None)
            continue
        here = state[1] if state[0] == "stop" else (_alight_stop(graph, state) if state[0] == "aboard" else None)
        if s.from_stop_id != here:
            r.fail(f"step {i}: {s.kind} from {s.from_stop_id} but traveller is at {here}")
        if (s.from_stop_id, s.to_stop_id) in graph.prohibited_transfers:
            r.fail(f"step {i}: change {s.from_stop_id}->{s.to_stop_id} is prohibited")
        e = _edge(graph, s.from_stop_id, s.to_stop_id, default_same_stop_sec)
        if e is None:
            r.fail(f"step {i}: no transfer {s.from_stop_id}->{s.to_stop_id} in the graph")
            return r
        r.transfers_by_certainty[e.certainty] = r.transfers_by_certainty.get(e.certainty, 0) + 1
        need = e.walk_seconds if s.kind == "walk" else e.min_seconds
        if s.end_sec - s.start_sec < need:
            r.fail(f"step {i}: {s.kind} {s.end_sec - s.start_sec}s is below the graph's {need}s")
        if (s.min_required_seconds, s.walk_seconds) != (e.min_seconds, e.walk_seconds):
            r.fail(f"step {i}: leg claims {s.min_required_seconds}/{s.walk_seconds}s, graph has "
                   f"{e.min_seconds}/{e.walk_seconds}s")
        ready = s.start_sec + need
        state = ("stop", s.to_stop_id, ready, s.end_sec, e.certainty)

    # Arrival
    if state[0] == "done":
        arrival = state[1]
    elif state[0] == "aboard":
        stop = _alight_stop(graph, state)
        arrival = state[3] if dests.get(stop) == 0 else None
        if arrival is None:
            r.fail("journey ends aboard away from a zero-walk destination stop")
    elif state[0] == "stop" and dests.get(state[1]) == 0:
        arrival = state[3]
    else:
        r.fail("journey does not reach a destination")
        arrival = None
    r.arrival_sec = arrival
    if arrival is not None and arrival != journey.arrival_sec:
        r.fail(f"replayed arrival {arrival} differs from claimed {journey.arrival_sec}")
    if deadline_sec is not None and arrival is not None and arrival > deadline_sec:
        r.fail(f"arrives {arrival} after the deadline {deadline_sec}")
    return r


def _alight_stop(graph: TimetableGraph, state: tuple) -> str | None:
    trip = graph.trips.get(state[1])
    if trip is None:
        return None
    return next((c.stop_id for c in trip.calls if c.seq == state[2]), None)


@dataclass
class PlanReplay:
    ok: bool
    members: dict[str, ReplayResult]
    reasons: list[str]
    accompanied_sec: int


def replay_plan(
    graph: TimetableGraph,
    requests: dict[str, TravellerRequest],
    plan: CollectivePlan,
    constraints: tuple[CompanionConstraint, ...] = (),
    deadlines: dict[str, int] | None = None,
    default_same_stop_sec: int = DEFAULT_SAME_STOP_SEC,
) -> PlanReplay:
    """Replay every member, recompute shared movement from replayed rides, check locks."""
    reasons: list[str] = []
    members: dict[str, ReplayResult] = {}
    if set(plan.journeys) != set(requests):
        reasons.append("plan members differ from the request")
    for t, j in plan.journeys.items():
        if t not in requests:
            continue
        res = replay_journey(graph, requests[t], j, (deadlines or {}).get(t), default_same_stop_sec)
        members[t] = res
        reasons.extend(f"{t}: {x}" for x in res.reasons)

    riders: dict[tuple[str, int], set[str]] = {}
    duration: dict[tuple[str, int], int] = {}
    for t, res in members.items():
        for trip_id, seq, dep, arr in res.movements:
            riders.setdefault((trip_id, seq), set()).add(t)
            duration[(trip_id, seq)] = max(0, arr - dep)
    accompanied = sum(duration[k] * len(v) for k, v in riders.items() if len(v) >= 2)
    if accompanied != plan.accompanied_person_moving_sec:
        reasons.append(f"claimed {plan.accompanied_person_moving_sec}s accompanied, replay finds {accompanied}s")
    for iv in plan.shared_intervals:
        covered = [k for k, v in riders.items() if k[0] in iv.trip_ids and set(iv.travellers) <= v]
        if sum(duration[k] for k in covered) < iv.moving_seconds:
            reasons.append(f"shared interval on {iv.line_name} is not ridden together by {iv.travellers}")

    for c in constraints:
        members_c = set(c.traveller_ids)
        together = sum(duration[k] for k, v in riders.items() if members_c <= v)
        if together < c.min_shared_sec:
            reasons.append(f"companion requirement {c.traveller_ids} not met ({together}s together)")
        if c.mode == "escort_to_destination" and c.escorted_traveller_id in members:
            last = [m for m in members[c.escorted_traveller_id].movements]
            if not last or not members_c <= riders.get((last[-1][0], last[-1][1]), set()):
                reasons.append(f"escort of {c.escorted_traveller_id} does not ride its final movement together")
    return PlanReplay(not reasons, members, reasons, accompanied)


# --- Compatibility with the Experiment 04 harness --------------------------------------


@dataclass
class AuditReport:
    violations: list[str] = field(default_factory=list)
    transfers_by_certainty: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.violations


def audit_plan(
    graph: TimetableGraph, plan: CollectivePlan, requests: dict[str, TravellerRequest] | None = None
) -> AuditReport:
    """Replay-based audit. Requests are required for a full check; without them the plan
    is replayed against requests reconstructed from its own endpoints (weaker)."""
    reqs = requests or {t: _request_from_journey(t, j) for t, j in plan.journeys.items()}
    rep = replay_plan(graph, reqs, plan)
    report = AuditReport(violations=list(rep.reasons))
    for res in rep.members.values():
        for k, v in res.transfers_by_certainty.items():
            report.transfers_by_certainty[k] = report.transfers_by_certainty.get(k, 0) + v
    return report


def _request_from_journey(t: str, j: IndividualJourney) -> TravellerRequest:
    from unison.models import AccessStop

    first, last = j.steps[0], j.steps[-1]
    origin = AccessStop(first.to_stop_id, first.walk_seconds) if getattr(first, "from_stop_id", "") == "ORIGIN" \
        else AccessStop(first.from_stop_id, 0)
    dest = AccessStop(last.from_stop_id, last.walk_seconds) if getattr(last, "kind", "") == "egress" \
        else AccessStop(last.to_stop_id, 0)
    return TravellerRequest(t, (origin,), (dest,), j.ready_time_sec)


def revisits_station(graph: TimetableGraph, j: IndividualJourney) -> bool:
    """True if the journey passes or stops at the same station twice (doubling back).

    Counts every call the traveller rides through, so riding past London Bridge to
    Bermondsey and coming back to London Bridge is a revisit even without alighting.
    """
    seen: list[str] = []
    for s in j.steps:
        if isinstance(s, RideLeg):
            for a in s.atoms:
                for stop in (a.from_stop_id, a.to_stop_id):
                    g = graph.hub_or_parent(stop)
                    if not seen or seen[-1] != g:
                        seen.append(g)
        elif isinstance(s, TransferLeg) and s.to_stop_id not in ("DESTINATION", "ORIGIN"):
            g = graph.hub_or_parent(s.to_stop_id)
            if not seen or seen[-1] != g:
                seen.append(g)
    return len(seen) != len(set(seen))


# --- Solver comparison on a common projection ------------------------------------------


@dataclass(frozen=True)
class PlanPoint:
    """A plan projected to (each person's arrival, accompanied seconds). Misses measured in this
    projection cannot see differences in cost, partner identity or walking."""

    arrivals: tuple[int, ...]
    accompanied_sec: int

    @staticmethod
    def of(plan: CollectivePlan, order: tuple[str, ...]) -> "PlanPoint":
        return PlanPoint(tuple(plan.journeys[t].arrival_sec for t in order), plan.accompanied_person_moving_sec)

    def weakly_dominated_by(self, other: "PlanPoint") -> bool:
        return other.accompanied_sec >= self.accompanied_sec and all(
            o <= s for o, s in zip(other.arrivals, self.arrivals)
        )


def pareto_points(points: list[PlanPoint]) -> list[PlanPoint]:
    out: list[PlanPoint] = []
    for p in sorted(set(points), key=lambda x: (sum(x.arrivals), -x.accompanied_sec)):
        if not any(p.weakly_dominated_by(q) for q in out):
            out.append(p)
    return out


def lost_alternatives(
    reference: list[CollectivePlan], candidate: list[CollectivePlan], order: tuple[str, ...]
) -> list[dict]:
    """Reference Pareto points that no candidate plan reaches, with the closest candidate."""
    cand_pts = [PlanPoint.of(p, order) for p in candidate]
    misses = []
    for ref in pareto_points([PlanPoint.of(p, order) for p in reference]):
        if any(ref.weakly_dominated_by(c) for c in cand_pts):
            continue
        same_or_better = [c for c in cand_pts if all(a <= b for a, b in zip(c.arrivals, ref.arrivals))]
        enough_shared = [c for c in cand_pts if c.accompanied_sec >= ref.accompanied_sec]
        lateness = min((max(a - b for a, b in zip(c.arrivals, ref.arrivals)) for c in enough_shared), default=None)
        misses.append({
            "arrivals": list(ref.arrivals),
            "accompanied_min": ref.accompanied_sec / 60,
            "candidate_best_shared_min_at_same_or_better_arrivals":
                max((c.accompanied_sec for c in same_or_better), default=0) / 60,
            "candidate_min_extra_lateness_min_at_same_shared": None if lateness is None else lateness / 60,
        })
    return misses
