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

from collections import Counter
from dataclasses import dataclass, field

from unison.models import (
    DECISION_GRADE,
    CollectivePlan,
    CompanionConstraint,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TransferEdge,
    TransferLeg,
    TravellerRequest,
    decision_fare,
)

DEFAULT_SAME_STOP_SEC = 60  # matches CompiledTimetableIndex.default_same_stop_transfer_sec


# A change with less spare time than this, resting on an estimated, assumed or straight-line
# time rather than a published or verified one, is fragile. Provisional. Replay derives the
# warning from its own connection facts, so a plan cannot drop or invent one (review R3).
FRAGILE_MARGIN_SEC = 120
WEAK_CERTAINTY = ("assumed", "estimated", "uncertain")


def fragile_connections(connections) -> tuple[tuple[int, str, str], ...]:
    return tuple(c for c in connections if c[0] < FRAGILE_MARGIN_SEC and c[2] in WEAK_CERTAINTY)


@dataclass
class ReplayResult:
    traveller_id: str
    ok: bool = True
    arrival_sec: int | None = None
    leave_sec: int | None = None
    reasons: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    transfers_by_certainty: dict[str, int] = field(default_factory=dict)
    # Every change followed by a boarding: (spare seconds, boarding stop, certainty of its minimum)
    connections: list[tuple[int, str, str]] = field(default_factory=list)
    # Movements ridden from readiness onwards: (trip, from_seq, departure clipped at ready, arrival)
    movements: list[tuple[str, int, int, int]] = field(default_factory=list)
    # Per movement: how the rider got on ("board", "aboard", "through") and off ("stay", "through",
    # "alight"), re-derived from the steps and the timetable (SHARING_DEFINITION)
    roles: list[tuple[str, str]] = field(default_factory=list)
    # What the traveller physically does, in order: ("alight", trip, seq, time),
    # ("escort", stop, start, end), ("walk", from, to, start, end), ("egress", stop, start, end)
    actions: list[tuple] = field(default_factory=list)
    # Every boarding, re-derived (Engineering 4.5, P7): (step index, kind, trip, seq, stop,
    # departure, ready, walk ends, spare, evidence). kind: "first" (from the origin), "change",
    # "stay" (seated across a link: no margin) or "aboard" (riding at the request: no margin).
    # evidence: the change minimum's certainty, or "own timing" for the first boarding, whose
    # margin depends on when the person actually sets off and is not a timetable fact.
    boardings: list[tuple] = field(default_factory=list)
    final_stop: str | None = None

    @property
    def tightest_connection(self) -> tuple[int, str, str] | None:
        return min(self.connections) if self.connections else None

    def fail(self, reason: str) -> None:
        self.ok = False
        self.reasons.append(reason)


def _edge(graph: TimetableGraph, u: str, v: str, default_same_stop: int) -> TransferEdge | None:
    for e in graph.transfer_options(u, default_same_stop):
        if e.to_stop_id == v:
            return e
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
    if journey.started_aboard != (req.onboard is not None):
        r.fail("journey says the traveller started aboard, the request does not (or the reverse)")
    if journey.ready_time_sec != req.ready_time_sec:
        r.fail("journey readiness differs from the request")
    ready0 = req.ready_time_sec
    origins = {a.stop_id: a.walk_seconds for a in req.origins}
    dests = {a.stop_id: a.walk_seconds for a in req.destinations}

    # state: ("origin", t) | ("stop", stop, ready_to_board, now, certainty) |
    #        ("aboard", trip, seq, now) | ("riding", trip, seq, t) | ("done", t)
    if req.onboard is not None:
        trip = graph.trips.get(req.onboard.trip_id)
        idx = None if trip is None else next(
            (i for i, c in enumerate(trip.calls) if c.seq == req.onboard.next_call_seq), None)
        if trip is None or not idx:
            r.fail("onboard state names an unknown trip or call")
            return r
        state: tuple = ("riding", trip.trip_id, trip.calls[idx - 1].seq, ready0)
        r.leave_sec = ready0
    else:
        state = ("origin", ready0)

    steps = journey.steps
    for i, s in enumerate(steps):
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        r.trace.append(f"{state[0]}@{state[3] if state[0] == 'stop' else state[-1]} -> "
                       f"{type(s).__name__}:{getattr(s, 'kind', '')}{getattr(s, 'trip_id', '')} "
                       f"{s.from_stop_id}->{s.to_stop_id}")
        if r.leave_sec is None:
            r.leave_sec = s.start_sec if isinstance(s, TransferLeg) else s.departure_sec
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
            calls = trip.calls[bk:ak + 1]
            expected_atoms = [(c0.seq, c1.seq, c0.stop_id, c1.stop_id, c0.departure_sec, c1.arrival_sec)
                              for c0, c1 in zip(calls, calls[1:])]
            claimed_atoms = [(a.from_seq, a.to_seq, a.from_stop_id, a.to_stop_id, a.departure_sec, a.arrival_sec)
                             for a in s.atoms]
            if claimed_atoms != expected_atoms or any(a.trip_id != s.trip_id for a in s.atoms):
                r.fail(f"step {i}: movements listed on {s.trip_id} differ from its calls")
            if (s.line_name, s.mode) != (trip.line_name, trip.mode) or any(
                    (a.line_name, a.mode) != (trip.line_name, trip.mode) for a in s.atoms):
                r.fail(f"step {i}: line or mode shown for {s.trip_id} differs from the trip")
            if state[0] == "riding":
                if s.trip_id != state[1] or s.from_seq != state[2]:
                    r.fail(f"step {i}: first ride is not the vehicle the traveller is aboard")
                r.boardings.append((i, "aboard", s.trip_id, s.from_seq, s.from_stop_id, board.departure_sec, None,
                                    None, None, "aboard"))
            elif s.in_seat_from_previous:
                r.boardings.append((i, "stay", s.trip_id, s.from_seq, s.from_stop_id, board.departure_sec, None,
                                    None, None, "in seat"))
                if state[0] != "aboard":
                    r.fail(f"step {i}: stay-seated leg without a preceding ride")
                else:
                    links = graph.in_seat_links.get((state[1], state[2]), ())
                    if not any(l.to_trip_id == s.trip_id and l.to_seq == s.from_seq for l in links):
                        r.fail(f"step {i}: no stay-aboard link {state[1]}@{state[2]} -> {s.trip_id}@{s.from_seq}")
                    else:
                        # A link can only be stayed aboard at one station, onward no earlier than arrival
                        here = _alight_stop(graph, state)
                        if graph.hub_or_parent(here or "") != graph.hub_or_parent(board.stop_id):
                            r.fail(f"step {i}: stay-aboard link joins calls at different stations")
                        elif board.departure_sec < state[3]:
                            r.fail(f"step {i}: stay-aboard link departs before the arrival it continues")
            else:
                if state[0] == "aboard":
                    r.fail(f"step {i}: boards {s.trip_id} without alighting or a change")
                elif state[0] == "origin":
                    if s.from_stop_id not in origins or origins[s.from_stop_id] != 0:
                        r.fail(f"step {i}: first boarding is not at an origin stop")
                    if board.departure_sec < state[1]:
                        r.fail(f"step {i}: departs before the traveller is ready")
                    r.boardings.append((i, "first", s.trip_id, s.from_seq, s.from_stop_id, board.departure_sec,
                                        state[1], state[1], board.departure_sec - state[1], "own timing"))
                elif state[0] == "stop":
                    if state[1] != s.from_stop_id:
                        r.fail(f"step {i}: boards at {s.from_stop_id} but traveller is at {state[1]}")
                    if board.departure_sec < state[2]:
                        r.fail(f"step {i}: departs {board.departure_sec} before ready at {state[2]}")
                    elif state[4] is not None:
                        r.connections.append((board.departure_sec - state[2], s.from_stop_id, state[4]))
                    r.boardings.append((i, "change" if state[4] is not None else "first", s.trip_id, s.from_seq,
                                        s.from_stop_id, board.departure_sec, state[2], state[3],
                                        board.departure_sec - state[2], state[4] or "own timing"))
                else:
                    r.fail(f"step {i}: ride after the journey ended")
                if not board.pickup_allowed:
                    r.fail(f"step {i}: boards {s.trip_id} where pick-up is not allowed")
            through = isinstance(nxt, RideLeg) and nxt.in_seat_from_previous
            first_entry = "aboard" if state[0] == "riding" else ("through" if s.in_seat_from_previous else "board")
            counted = [(c0, c1) for c0, c1 in zip(calls, calls[1:])
                       if c1.arrival_sec > ready0 or c0.departure_sec >= ready0]  # not over before the request
            for k, (c0, c1) in enumerate(counted):
                r.movements.append((trip.trip_id, c0.seq, max(c0.departure_sec, ready0), c1.arrival_sec))
                r.roles.append((first_entry if k == 0 else "aboard",
                                "stay" if k + 1 < len(counted) else ("through" if through else "alight")))
            if not through:
                r.actions.append(("alight", trip.trip_id, s.to_seq, alight.arrival_sec))
            if not through and not alight.dropoff_allowed:
                r.fail(f"step {i}: alights {s.trip_id} where set-down is not allowed")
            state = ("aboard", trip.trip_id, s.to_seq, alight.arrival_sec)
            r.final_stop = s.to_stop_id  # last alighting stop (SHARING_DEFINITION's "finish")
            continue

        # TransferLeg
        assert isinstance(s, TransferLeg)
        prev = steps[i - 1] if i else None
        if (s.kind not in ("egress", "escort") and s.from_stop_id != "ORIGIN" and isinstance(prev, TransferLeg)
                and prev.kind not in ("egress", "escort") and prev.from_stop_id != "ORIGIN"):
            # One change edge between rides (search never emits more). A chain would let a
            # later edge reset readiness and lose an earlier published minimum or a
            # prohibition (Engineering 4, review R2).
            r.fail(f"step {i}: chained changes {prev.from_stop_id}->{prev.to_stop_id}->{s.to_stop_id} "
                   "are not supported")
        now = {"stop": lambda: state[3], "aboard": lambda: state[3]}.get(state[0], lambda: state[-1])()
        if s.start_sec < now:
            r.fail(f"step {i}: {s.kind} starts before the previous step ends")
        if s.from_stop_id == "ORIGIN":
            if state[0] != "origin":
                r.fail(f"step {i}: origin access after leaving")
            if s.to_stop_id not in origins:
                r.fail(f"step {i}: access to {s.to_stop_id}, which is not an origin stop")
            elif s.walk_seconds != origins[s.to_stop_id] or s.end_sec - s.start_sec < origins[s.to_stop_id]:
                r.fail(f"step {i}: access walk differs from the request")
            state = ("stop", s.to_stop_id, s.end_sec, s.end_sec, None)
            continue
        if state[0] == "stop":
            here = state[1]
        elif state[0] == "aboard":
            here = _alight_stop(graph, state)
        elif state[0] == "origin":
            here = s.from_stop_id if origins.get(s.from_stop_id) == 0 else None  # leaving from an origin stop
        else:
            here = None
        if s.from_stop_id != here:
            r.fail(f"step {i}: {s.kind} from {s.from_stop_id} but traveller is at {here}")
        if s.kind == "egress":
            if s.from_stop_id not in dests:
                r.fail(f"step {i}: {s.from_stop_id} is not an accepted destination stop")
            elif s.end_sec - s.start_sec < dests[s.from_stop_id] or s.walk_seconds != dests[s.from_stop_id]:
                r.fail(f"step {i}: egress differs from the {dests[s.from_stop_id]} s walk")
            r.actions.append(("egress", s.from_stop_id, s.start_sec, s.end_sec))
            state = ("done", s.end_sec)
            continue
        if s.kind == "escort":
            # Out of the station to walk someone to their door and back; whether the duration
            # matches that person's walk is a plan-level check (replay_plan). Afterwards the
            # traveller is back at the stop, as at an origin.
            if not isinstance(prev, RideLeg) or s.to_stop_id != s.from_stop_id:
                r.fail(f"step {i}: an escort walk must start where the traveller got off and return there")
            if s.walk_seconds != s.end_sec - s.start_sec or s.walk_seconds < 0:
                r.fail(f"step {i}: escort walk duration is inconsistent")
            r.actions.append(("escort", s.from_stop_id, s.start_sec, s.end_sec))
            state = ("stop", s.to_stop_id, s.end_sec, s.end_sec, None)
            continue
        if (s.from_stop_id, s.to_stop_id) in graph.prohibited_transfers:
            r.fail(f"step {i}: change {s.from_stop_id}->{s.to_stop_id} is prohibited")
        e = _edge(graph, s.from_stop_id, s.to_stop_id, default_same_stop_sec)
        if e is None:
            r.fail(f"step {i}: no transfer {s.from_stop_id}->{s.to_stop_id} in the graph")
            return r
        r.transfers_by_certainty[e.certainty] = r.transfers_by_certainty.get(e.certainty, 0) + 1
        need = e.walk_seconds if s.kind == "walk" else e.board_after_sec
        if s.end_sec - s.start_sec < need:
            r.fail(f"step {i}: {s.kind} {s.end_sec - s.start_sec}s is below the graph's {need}s")
        if (s.min_required_seconds, s.walk_seconds) != (e.min_seconds, e.walk_seconds):
            r.fail(f"step {i}: leg claims {s.min_required_seconds}/{s.walk_seconds}s, graph has "
                   f"{e.min_seconds}/{e.walk_seconds}s")
        if (s.provenance, s.certainty) != (e.provenance, e.certainty):
            r.fail(f"step {i}: leg claims {s.certainty} ({s.provenance}), graph has {e.certainty} ({e.provenance})")
        if s.typical_seconds is not None and s.typical_seconds != e.typical_seconds:
            r.fail(f"step {i}: leg claims a typical {s.typical_seconds}s, graph has {e.typical_seconds}")
        # Ready to board once the edge's rule allows it AND the recorded leg has ended: a
        # traveller still walking cannot board, whatever the minimum says (Engineering 3, Astra).
        state = ("stop", s.to_stop_id, max(s.end_sec, s.start_sec + e.board_after_sec), s.end_sec, e.certainty)
        if s.kind == "walk":
            r.actions.append(("walk", s.from_stop_id, s.to_stop_id, s.start_sec, s.end_sec))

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
    elif state[0] == "origin" and not steps and any(origins.get(d) == 0 and w == 0 for d, w in dests.items()):
        arrival = state[1]  # already at a destination stop
        r.leave_sec = state[1]
    else:
        r.fail("journey does not reach a destination")
        arrival = None
    r.arrival_sec = arrival
    if arrival is not None and arrival != journey.arrival_sec:
        r.fail(f"replayed arrival {arrival} differs from claimed {journey.arrival_sec}")
    if r.leave_sec is None:
        r.leave_sec = ready0
    expected_leave = max(r.leave_sec, ready0)
    if journey.leave_origin_sec != expected_leave:
        r.fail(f"claims to leave at {journey.leave_origin_sec}, first step is at {expected_leave}")
    if deadline_sec is not None and arrival is not None and arrival > deadline_sec:
        r.fail(f"arrives {arrival} after the deadline {deadline_sec}")
    return r


def _alight_stop(graph: TimetableGraph, state: tuple) -> str | None:
    trip = graph.trips.get(state[1])
    if trip is None:
        return None
    return next((c.stop_id for c in trip.calls if c.seq == state[2]), None)


def event_key(kind: str, stop: str, time: int, vehicle: str, staying, moving) -> tuple:
    """The identity of a coordination event: what happens, where, when, on which vehicle and to
    whom (review F2: an event on the wrong vehicle, or reported twice, is a different claim)."""
    return (kind, stop, time, vehicle, frozenset(staying), frozenset(moving))


def derive_sharing(
    graph: TimetableGraph, members: dict[str, ReplayResult]
) -> tuple[set[tuple], Counter]:
    """Shared intervals and events re-derived from replayed movements and roles (timetable calls,
    not the plan's legs), following `recommendations.SHARING_DEFINITION`. Returned as comparable
    keys: intervals (travellers, trip, board stop, alight stop, departure, arrival, moving
    seconds) and a multiset of events (kind, stop, time, vehicle, staying set, joining/alighting
    set): an event reported twice or on the wrong vehicle does not match (review F2)."""
    riders: dict[tuple[str, int], set[str]] = {}
    span: dict[tuple[str, int], tuple[int, int]] = {}
    role: dict[tuple[str, tuple[str, int]], tuple[str, str]] = {}
    order: dict[str, list[tuple[str, int]]] = {}
    for t, res in members.items():
        order[t] = []
        for (trip_id, seq, dep, arr), rl in zip(res.movements, res.roles):
            riders.setdefault((trip_id, seq), set()).add(t)
            span[(trip_id, seq)] = (dep, arr)
            role[(t, (trip_id, seq))] = rl
            order[t].append((trip_id, seq))
    after: dict[tuple[str, tuple[str, int]], tuple[str, int] | None] = {}
    for t, seq in order.items():
        for i, k in enumerate(seq):
            after[(t, k)] = seq[i + 1] if i + 1 < len(seq) else None

    positions: dict[str, dict[int, int]] = {}

    def calls(trip_id: str, seq: int):
        trip = graph.trips[trip_id]
        index_of = positions.get(trip_id)
        if index_of is None:
            index_of = positions[trip_id] = {c.seq: i for i, c in enumerate(trip.calls)}
        k = index_of[seq]
        return trip.calls[k], trip.calls[k + 1]

    intervals: set[tuple] = set()
    events: Counter = Counter()
    trips = sorted({k[0] for k in riders})
    for trip_id in trips:
        keys = sorted(k for k in riders if k[0] == trip_id)
        current: list[tuple[str, int]] = []
        for i, key in enumerate(keys):
            c0, c1 = calls(*key)
            here = riders[key]
            prev = keys[i - 1] if i and calls(*keys[i - 1])[1].seq == c0.seq else None
            if len(here) >= 2 and current and riders[current[-1]] == here and prev == current[-1]:
                current.append(key)
            else:
                if current:
                    intervals.add(_interval_key(graph, current, riders, span, calls))
                current = [key] if len(here) >= 2 else []
            if len(here) < 2:
                continue
            got_on = {t: role[(t, key)][0] for t in here}
            boarders = {t for t in here if got_on[t] == "board"}
            on_trip = {t for t in here if got_on[t] == "aboard"}
            via_link = {t for t in here if got_on[t] == "through"}
            if boarders and (on_trip or via_link):
                events[event_key("join", c0.stop_id, span[key][0], trip_id, on_trip | via_link, boarders)] += 1
            elif not boarders and on_trip and via_link:
                events[event_key("couple", c0.stop_id, span[key][0], trip_id, on_trip, via_link)] += 1
            got_off = {t: role[(t, key)][1] for t in here}
            stay = {t for t in here if got_off[t] == "stay"}
            through = {t for t in here if got_off[t] == "through"}
            leave = here - stay - through
            onward_trips = {after[(t, key)][0] for t in through if after[(t, key)]} | ({trip_id} if stay else set())
            if leave and (stay or through):
                events[event_key("split", c1.stop_id, c1.arrival_sec, trip_id, stay | through, leave)] += 1
            elif not leave and len(onward_trips) > 1:
                events[event_key("divide", c1.stop_id, c1.arrival_sec, trip_id, stay, through)] += 1
            elif not stay and not through:
                onward = {after[(t, key)] for t in here}
                finals = {members[t].final_stop for t in here}
                if not (len(onward) == 1 and (None not in onward or len(finals) == 1)):
                    finishing = {t for t in here if after[(t, key)] is None}
                    kind = "handover" if finishing and finishing != here else "split"
                    events[event_key(kind, c1.stop_id, c1.arrival_sec, trip_id, (), here)] += 1
        if current:
            intervals.add(_interval_key(graph, current, riders, span, calls))
    return intervals, events


def _interval_key(graph, run, riders, span, calls) -> tuple:
    first, last = calls(*run[0])[0], calls(*run[-1])[1]
    moving = sum(span[k][1] - span[k][0] for k in run)
    return (tuple(sorted(riders[run[0]])), run[0][0], first.stop_id, last.stop_id,
            span[run[0]][0], last.arrival_sec, moving)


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
    cache: dict | None = None,
) -> PlanReplay:
    """Replay every member, re-derive shared intervals, events and totals from replayed rides,
    check companion requirements and, if present, the per-person comparison.

    `cache` (one dict per planning call) memoises member replays: a member journey's replay
    depends only on the graph, its request, deadline and default, all fixed within a call, and
    thousands of candidate plans share a few dozen journeys (Engineering 4)."""
    reasons: list[str] = []
    members: dict[str, ReplayResult] = {}
    if set(plan.journeys) != set(requests):
        reasons.append("plan members differ from the request")
    for t, j in plan.journeys.items():
        if t not in requests:
            continue
        deadline = (deadlines or {}).get(t)
        key = (t, id(j), deadline, default_same_stop_sec)
        res = cache.get(key) if cache is not None else None
        if res is None or res[0] is not j:
            res = (j, replay_journey(graph, requests[t], j, deadline, default_same_stop_sec))
            if cache is not None:
                cache[key] = res
        res = res[1]
        members[t] = res
        reasons.extend(f"{t}: {x}" for x in res.reasons)
    if reasons:
        return PlanReplay(False, members, reasons, 0)

    riders: dict[tuple[str, int], set[str]] = {}
    duration: dict[tuple[str, int], int] = {}
    for t, res in members.items():
        for trip_id, seq, dep, arr in res.movements:
            riders.setdefault((trip_id, seq), set()).add(t)
            duration[(trip_id, seq)] = arr - dep
    accompanied = sum(duration[k] * len(v) for k, v in riders.items() if len(v) >= 2)
    if accompanied != plan.accompanied_person_moving_sec:
        reasons.append(f"claimed {plan.accompanied_person_moving_sec}s accompanied, replay finds {accompanied}s")

    intervals, events = derive_sharing(graph, members)
    claimed_iv = {(iv.travellers, iv.physical_run_id, iv.board_stop_id, iv.alight_stop_id,
                   iv.departure_sec, iv.arrival_sec, iv.moving_seconds) for iv in plan.shared_intervals}
    claimed_ev = Counter(event_key(e.kind, e.stop_id, e.time_sec, e.physical_run_id, e.staying_aboard,
                                   e.joining_or_alighting) for e in plan.events)
    for missing in sorted(intervals - claimed_iv, key=str):
        reasons.append(f"shared interval not reported: {missing[0]} on {missing[1]} {missing[2]}->{missing[3]}")
    for extra in sorted(claimed_iv - intervals, key=str):
        reasons.append(f"shared interval not ridden together: {extra[0]} on {extra[1]} {extra[2]}->{extra[3]}")
    for missing in sorted((events - claimed_ev).elements(), key=str):
        reasons.append(f"coordination event not reported: {missing[0]} at {missing[1]} on {missing[3]}")
    for extra in sorted((claimed_ev - events).elements(), key=str):
        reasons.append(f"coordination event did not happen: {extra[0]} at {extra[1]} on {extra[3]}")

    for c in constraints:
        reasons.extend(contract_problems(c, members, riders, duration))

    reasons += check_comparison(plan, requests, members)
    return PlanReplay(not reasons, members, reasons, accompanied)


def contract_problems(c: CompanionConstraint, members: dict[str, ReplayResult],
                      riders: dict[tuple[str, int], set[str]], duration: dict[tuple[str, int], int]) -> list[str]:
    """Whether replayed journeys keep a companion requirement, read from replayed movements and
    actions only (models.CompanionConstraint gives the contract of each mode)."""
    out: list[str] = []
    members_c = set(c.traveller_ids)
    if not members_c <= members.keys():
        return [f"companion requirement {c.traveller_ids} names someone not in the plan"]
    if c.measure == "continuous":
        succ = {t: {m[:2]: n[:2] for m, n, rl in zip(members[t].movements, members[t].movements[1:], members[t].roles)
                    if rl[1] in ("stay", "through")} for t in members_c}
        common = {k for k, v in riders.items() if members_c <= v}
        together = 0
        for head in common:
            if any(all(succ[t].get(p) == head for t in members_c) for p in common):
                continue
            total, cur = 0, head
            while cur in common:
                total += duration[cur]
                nxt = {succ[t].get(cur) for t in members_c}
                if len(nxt) != 1 or None in nxt:
                    break
                cur = nxt.pop()
            together = max(together, total)
    else:
        together = sum(duration[k] for k, v in riders.items() if members_c <= v)
    if together < c.min_shared_sec:
        out.append(f"companion requirement {c.traveller_ids} not met ({together}s {c.measure} together)")
    if c.mode == "shared_segment":
        return out
    r = c.escorted_traveller_id
    last = members[r].movements
    if not last or not members_c <= riders.get(last[-1][:2], set()):
        out.append(f"escort of {r} does not ride their final movement together")
        return out
    if c.mode == "final_ride":
        return out
    r_actions = members[r].actions
    alight = next((k for k in range(len(r_actions) - 1, -1, -1) if r_actions[k][0] == "alight"), None)
    if alight is None:
        return out + [f"{r} never gets off, so there is no handover"]
    handover, r_tail = r_actions[alight], r_actions[alight + 1:]
    r_arrival = members[r].arrival_sec or 0
    for e in c.escorts:
        acts = members[e].actions
        if handover not in acts:
            out.append(f"{e} does not get off with {r} at {handover[1]} call {handover[2]}")
            continue
        k = acts.index(handover)
        reboard = any(m[0] == handover[1] and m[1] >= handover[2] for m in members[e].movements
                      if m[2] >= handover[3])
        if reboard:
            out.append(f"{e} gets back on {handover[1]} after the handover, so stays aboard in effect")
        if c.mode == "station_handoff":
            continue
        if not r_tail or r_arrival == handover[3]:
            continue  # the destination is the stop itself: the handover there is delivery
        tail = acts[k + 1:]
        same_finish = tail == r_tail and members[e].arrival_sec == r_arrival
        walked = bool(tail) and tail[0][0] == "escort" and tail[0][2] == handover[3] and (
            tail[0][3] - tail[0][2] == 2 * (r_arrival - handover[3]))
        if not (same_finish or walked):
            out.append(f"{e} does not accompany {r} from the platform to their destination")
    return out


def check_comparison(plan: CollectivePlan, requests: dict[str, TravellerRequest],
                     members: dict[str, ReplayResult]) -> list[str]:
    """Reasons the per-person comparison does not follow from the replayed members (empty if it
    does). Usable on its own after `replay_plan` has replayed the same journeys."""
    reasons: list[str] = []
    riders: dict[tuple[str, int], set[str]] = {}
    duration: dict[tuple[str, int], int] = {}
    for t, res in members.items():
        for trip_id, seq, dep, arr in res.movements:
            riders.setdefault((trip_id, seq), set()).add(t)
            duration[(trip_id, seq)] = arr - dep
    if plan.comparison and set(plan.comparison) != set(plan.journeys):
        reasons.append("comparison does not cover exactly the plan's members")
    for t, comp in plan.comparison.items():
        res = members.get(t)
        if res is None:
            continue
        j = plan.journeys[t]
        weak = fragile_connections(res.connections)
        tight = min(res.connections) if res.connections else None
        if (comp.fragile, tuple(comp.fragile_connections), comp.tightest_connection) != (bool(weak), weak, tight):
            reasons.append(f"{t}: fragile-change warning does not follow from the replayed changes")
        if (comp.changes, comp.walking_sec, comp.waiting_sec) != (j.vehicle_changes, j.walking_sec,
                                                                  j.waiting_and_dwell_sec):
            reasons.append(f"{t}: changes, walking or waiting shown differ from the journey")
        shared_t = sum(duration[k] for k, v in riders.items() if t in v and len(v) >= 2)
        companions = tuple(sorted({u for k, v in riders.items() if t in v for u in v} - {t}))
        if (comp.arrive_sec, comp.leave_sec, comp.ready_sec, comp.shared_moving_sec, comp.companions) != (
                res.arrival_sec, res.leave_sec, requests[t].ready_time_sec, shared_t, companions):
            reasons.append(f"{t}: comparison does not match the replayed journey")
        if tuple(comp.connections) != tuple(res.connections):
            reasons.append(f"{t}: comparison connections do not match the replayed journey")
        # Derived claims must follow from the plan's own comparator and prices
        base = plan.baselines.get(t)
        fare = plan.journeys[t].fare.amount_pence if plan.journeys[t].fare else None
        base_fare = base.fare.amount_pence if base is not None and base.fare else None
        decide = decision_fare(plan.journeys[t].fare)
        decide_base = decision_fare(base.fare) if base is not None else None
        if base is None or (comp.baseline_arrive_sec, comp.extra_time_sec) != (
                base.arrival_sec, res.arrival_sec - base.arrival_sec):
            reasons.append(f"{t}: comparison extra time does not follow from the comparator")
        if (comp.fare_pence, comp.baseline_fare_pence) != (fare, base_fare) or (
                comp.saving_pence is not None and (comp.baseline_ties_unpriced or decide is None or decide_base is None
                                                   or comp.saving_pence != decide_base - decide)):
            reasons.append(f"{t}: comparison fares or saving do not follow from the plan")
    return reasons


@dataclass(frozen=True)
class ComparatorEvidence:
    """What one person's comparison rests on, fixed before any plan is ranked: their comparator
    journey (the practical, cheapest-known tied earliest journey), the decision-grade fares of every
    tied earliest journey found, how many were unpriced, a cheaper separate journey found and the
    version of the search that produced them. The final gate re-derives every comparison field
    from replay and this evidence; nothing in a plan's own comparison is trusted (review F7)."""

    traveller_id: str
    baseline: IndividualJourney
    tie_fares: tuple[int, ...]
    ties_unpriced: int
    cheaper_solo: tuple[int, int] | None
    version: str


def finalise_plan(
    graph: TimetableGraph,
    requests: dict[str, TravellerRequest],
    plan: CollectivePlan,
    constraints: tuple[CompanionConstraint, ...],
    deadlines: dict[str, int],
    evidence: dict[str, ComparatorEvidence],
    price,
    default_same_stop_sec: int = DEFAULT_SAME_STOP_SEC,
    cache: dict | None = None,
) -> list[str]:
    """The last check before a plan is shown (reasons it fails; empty if it passes).

    Separate from the candidate replay: it needs a complete comparison for every member, the
    comparator evidence the comparison claims to use, an independent repricing of every journey
    (`price(journey, request)`), a replayable separate journey for everyone (the fallback), and an
    exact re-derivation of every comparison field. Movements, sharing, events and companion
    contracts are replayed again from the timetable."""
    rep = replay_plan(graph, requests, plan, constraints, deadlines, default_same_stop_sec, cache=cache)
    reasons = list(rep.reasons)
    if not rep.members:
        return reasons or ["nothing replayed"]
    if set(plan.comparison) != set(plan.journeys):
        reasons.append("a shown plan needs a comparison for every member")
    if set(plan.baselines) != set(plan.journeys):
        reasons.append("the plan's comparators do not cover exactly its members")
    riders: dict[tuple[str, int], set[str]] = {}
    duration: dict[tuple[str, int], int] = {}
    for t, res in rep.members.items():
        for trip_id, seq, dep, arr in res.movements:
            riders.setdefault((trip_id, seq), set()).add(t)
            duration[(trip_id, seq)] = arr - dep
    for t, j in sorted(plan.journeys.items()):
        ev, comp, res = evidence.get(t), plan.comparison.get(t), rep.members.get(t)
        if ev is None or res is None:
            reasons.append(f"{t}: no comparator evidence")
            continue
        if plan.baselines.get(t) != ev.baseline:
            reasons.append(f"{t}: the plan's comparator is not the one the evidence fixed")
        base_rep = replay_journey(graph, requests[t], ev.baseline, None, default_same_stop_sec)
        if not base_rep.ok:
            reasons.append(f"{t}: the separate journey offered as fallback does not replay")
        fresh, fresh_base = price(j, requests[t]), price(ev.baseline, requests[t])
        for label, got, want in (("fare", j.fare, fresh), ("comparator fare", ev.baseline.fare, fresh_base)):
            if got is None or (got.amount_pence, got.confidence, got.tariff_basis) != (
                    want.amount_pence, want.confidence, want.tariff_basis):
                reasons.append(f"{t}: {label} does not match an independent repricing")
        if comp is None:
            continue
        decide = fresh.amount_pence if fresh.confidence in DECISION_GRADE else None
        decide_base = fresh_base.amount_pence if fresh_base.confidence in DECISION_GRADE else None
        shared = sum(duration[k] for k, v in riders.items() if t in v and len(v) >= 2)
        riding = sum(arr - dep for _, _, dep, arr in res.movements)
        expected = {
            "traveller_id": t, "ready_sec": requests[t].ready_time_sec, "leave_sec": res.leave_sec,
            "arrive_sec": res.arrival_sec, "baseline_arrive_sec": base_rep.arrival_sec,
            "extra_time_sec": (res.arrival_sec or 0) - (base_rep.arrival_sec or 0),
            "fare_pence": fresh.amount_pence, "baseline_fare_pence": fresh_base.amount_pence,
            "saving_pence": None if decide is None or decide_base is None or ev.ties_unpriced else decide_base - decide,
            "fare_basis": fresh.tariff_basis, "baseline_tie_fares": tuple(sorted(set(ev.tie_fares))),
            "baseline_ties_unpriced": ev.ties_unpriced, "shared_moving_sec": shared,
            "alone_moving_sec": riding - shared, "cheaper_solo": ev.cheaper_solo,
            "companions": tuple(sorted({u for k, v in riders.items() if t in v for u in v} - {t})),
        }
        wrong = [k for k, v in expected.items() if getattr(comp, k) != v]
        if wrong:
            reasons.append(f"{t}: comparison {', '.join(wrong)} not derivable from replay and evidence")
    return reasons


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
    first = j.steps[0] if j.steps else None
    if isinstance(first, TransferLeg) and first.from_stop_id not in ("ORIGIN", "DESTINATION"):
        seen.append(graph.hub_or_parent(first.from_stop_id))  # the start stop, left by a walk (Engineering 4.5)
    for s in j.steps:
        if isinstance(s, RideLeg):
            for a in s.atoms:
                for stop in (a.from_stop_id, a.to_stop_id):
                    g = graph.hub_or_parent(stop)
                    if not seen or seen[-1] != g:
                        seen.append(g)
        elif isinstance(s, TransferLeg) and s.kind == "escort":
            # An agreed delivery: the journey onwards from the door is a return, judged on its own
            if len(seen) != len(set(seen)):
                return True
            seen = [graph.hub_or_parent(s.to_stop_id)]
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
