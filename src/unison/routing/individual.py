"""Heuristic multi-label menu search (inherited prototype) plus the compiled connection index.

`find_individual_journeys` keeps several labels per stop (capped, with slack-based
dominance) to build per-traveller candidate menus, including run-anchored queries.
It is NOT exact: Experiment 04 shows it misses non-dominated collective plans that the
exact split-tree solver finds. Exact baselines and bounds live in `routing.exact`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from unison.models import (
    AccessStop,
    InSeatLink,
    IndividualJourney,
    JourneyStep,
    RideAtom,
    RideLeg,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TransferLeg,
    TravellerRequest,
    Trip,
)
from unison.routing.budget import Budget

INF = 10**9


@dataclass(frozen=True)
class IndexedConnection:
    trip_id: str
    physical_run_id: str
    call_idx: int  # index into trip.calls for departure call; arrival is call_idx + 1
    from_stop_id: str
    to_stop_id: str
    departure_sec: int
    arrival_sec: int
    pickup_allowed: bool
    dropoff_allowed: bool
    atom: RideAtom


@dataclass
class CompiledTimetableIndex:
    graph: TimetableGraph
    default_same_stop_transfer_sec: int = 60
    connections_fwd: list[IndexedConnection] = field(default_factory=list)
    connections_bwd: list[IndexedConnection] = field(default_factory=list)
    incoming_transfers: dict[str, list[TransferEdge]] = field(default_factory=dict)
    trips_by_physical_run: dict[str, list[str]] = field(default_factory=dict)
    zone1_stops: set[str] = field(default_factory=set)
    line_direct_hub_pairs: set[tuple[str, str, str]] = field(default_factory=set)
    # Engineering 4.5 (review F1): every scan visits connections in this order, so a connection
    # comes after any it depends on at the same clock. Rows that cannot be applied are counted.
    valid_links: dict[tuple[str, int], tuple[InSeatLink, ...]] = field(default_factory=dict)
    validation_exceptions: dict[str, int] = field(default_factory=dict)
    # Groups of zero-second connections at one clock that depend on each other in a cycle: no
    # single scan order is valid there, so no negative verdict may rest on this index.
    equal_clock_cycles: tuple[str, ...] = ()

    @property
    def proof_eligible(self) -> bool:
        return not self.equal_clock_cycles

    @classmethod
    def build(
        cls,
        graph: TimetableGraph,
        default_same_stop_transfer_sec: int = 60,
    ) -> CompiledTimetableIndex:
        conns: list[IndexedConnection] = []
        by_phys: dict[str, list[str]] = {}
        z1: set[str] = {
            sid for sid, st in graph.stops.items() if 1 in st.fare_zones
        }
        exceptions: dict[str, int] = {}
        excluded: set[str] = set()

        def note(reason: str) -> None:
            exceptions[reason] = exceptions.get(reason, 0) + 1

        for tid, trip in graph.trips.items():
            phys = graph.physical_run_id(tid)
            calls = trip.calls
            # A trip whose clocks run backwards or whose call numbers do not increase cannot be
            # ridden as stated; it is left out and counted, never repaired by guessing.
            if any(c.departure_sec < c.arrival_sec for c in calls) or any(
                    b.arrival_sec < a.departure_sec or b.seq <= a.seq for a, b in zip(calls, calls[1:])):
                note("trip_times_or_sequence_not_monotone")
                excluded.add(tid)
                continue
            by_phys.setdefault(phys, []).append(tid)
            for idx in range(len(calls) - 1):
                c0 = calls[idx]
                c1 = calls[idx + 1]
                atom = RideAtom(
                    service_date=trip.service_date,
                    physical_run_id=phys,
                    trip_id=tid,
                    from_seq=c0.seq,
                    to_seq=c1.seq,
                    from_stop_id=c0.stop_id,
                    to_stop_id=c1.stop_id,
                    departure_sec=c0.departure_sec,
                    arrival_sec=c1.arrival_sec,
                    mode=trip.mode,
                    line_name=trip.line_name,
                )
                conns.append(
                    IndexedConnection(
                        trip_id=tid,
                        physical_run_id=phys,
                        call_idx=idx,
                        from_stop_id=c0.stop_id,
                        to_stop_id=c1.stop_id,
                        departure_sec=c0.departure_sec,
                        arrival_sec=c1.arrival_sec,
                        pickup_allowed=c0.pickup_allowed,
                        dropoff_allowed=c1.dropoff_allowed,
                        atom=atom,
                    )
                )

        links = _valid_links(graph, note, excluded)
        fwd = sorted(conns, key=lambda c: (c.departure_sec, c.arrival_sec, c.trip_id, c.call_idx))
        fwd, cycles = _order_equal_clock_blocks(graph, fwd, default_same_stop_transfer_sec, links)
        bwd = sorted(conns, key=lambda c: (-c.arrival_sec, -c.departure_sec, c.trip_id, -c.call_idx))

        inc: dict[str, list[TransferEdge]] = {}
        for edges in graph.transfers_from.values():
            for e in edges:
                inc.setdefault(e.to_stop_id, []).append(e)

        # Sort each physical run's constituent trips chronologically & index line hub pairs
        for phys, tids in by_phys.items():
            tids.sort(key=lambda t: graph.trips[t].calls[0].departure_sec)

        direct_pairs: set[tuple[str, str, str]] = set()
        seen_patterns: set[tuple[str, tuple[str, ...]]] = set()
        for trip in graph.trips.values():
            pattern = (trip.line_name, tuple(c.stop_id for c in trip.calls))
            if pattern in seen_patterns:
                continue
            seen_patterns.add(pattern)
            hubs = [graph.hub_or_parent(c.stop_id) for c in trip.calls]
            for i_h in range(len(hubs)):
                for j_h in range(i_h + 1, len(hubs)):
                    if hubs[i_h] != hubs[j_h]:
                        direct_pairs.add((trip.line_name, hubs[i_h], hubs[j_h]))

        return cls(
            graph=graph,
            default_same_stop_transfer_sec=default_same_stop_transfer_sec,
            connections_fwd=fwd,
            connections_bwd=bwd,
            incoming_transfers=inc,
            trips_by_physical_run=by_phys,
            zone1_stops=z1,
            line_direct_hub_pairs=direct_pairs,
            valid_links=links,
            validation_exceptions=exceptions,
            equal_clock_cycles=tuple(cycles),
        )

    def prewarm(self) -> "CompiledTimetableIndex":
        """Build every lazily built structure now (compact arrays and fare-class masks), so a
        served index is complete and read-only before the first request; requests then never
        mutate shared state (Engineering 4.5, P8)."""
        from unison.routing.exact import FARE_CLASSES, PRICED_FAMILY, compact, fare_class_mask  # noqa: PLC0415

        compact(self)
        for name in (*FARE_CLASSES, PRICED_FAMILY):
            fare_class_mask(self, name)
        return self

    def outgoing_transfers_with_self(self, stop_id: str) -> list[TransferEdge]:
        return self.graph.transfer_options(stop_id, self.default_same_stop_transfer_sec)

    def incoming_transfers_with_self(self, stop_id: str) -> list[TransferEdge]:
        edges = list(self.incoming_transfers.get(stop_id, ()))
        if not any(e.from_stop_id == stop_id for e in edges):
            edges.append(
                TransferEdge(
                    from_stop_id=stop_id,
                    to_stop_id=stop_id,
                    min_seconds=self.default_same_stop_transfer_sec,
                    walk_seconds=0,
                    provenance="same_platform",
                    certainty="estimated",
                    notes="Default same-stop minimum transfer buffer",
                )
            )
        return edges


def _valid_links(graph: TimetableGraph, note, excluded: set[str]) -> dict[tuple[str, int], tuple[InSeatLink, ...]]:
    """Stay-aboard links that can be ridden as stated: both calls exist, they are at one station
    (same station group) and the onward call departs no earlier than the arrival and has a next
    call to ride to. Anything else is counted by reason and never applied (Engineering 4.5)."""
    out: dict[tuple[str, int], tuple[InSeatLink, ...]] = {}
    for (from_tid, from_seq), group in graph.in_seat_links.items():
        for link in group:
            a = None if from_tid in excluded else graph.trips.get(from_tid)
            b = None if link.to_trip_id in excluded else graph.trips.get(link.to_trip_id)
            if a is None or b is None:
                note("in_seat_link_unknown_trip")
                continue
            ka = next((i for i, c in enumerate(a.calls) if c.seq == from_seq), None)
            kb = next((i for i, c in enumerate(b.calls) if c.seq == link.to_seq), None)
            if ka is None or kb is None or ka == 0 or kb >= len(b.calls) - 1:
                note("in_seat_link_unknown_call")
                continue
            if graph.hub_or_parent(a.calls[ka].stop_id) != graph.hub_or_parent(b.calls[kb].stop_id):
                note("in_seat_link_other_station")
                continue
            if b.calls[kb].departure_sec < a.calls[ka].arrival_sec:
                note("in_seat_link_departs_before_arrival")
                continue
            out[(from_tid, from_seq)] = out.get((from_tid, from_seq), ()) + (link,)
    return out


def _order_equal_clock_blocks(
    graph: TimetableGraph,
    fwd: list[IndexedConnection],
    default_same_stop_sec: int,
    links: dict[tuple[str, int], tuple[InSeatLink, ...]],
) -> tuple[list[IndexedConnection], list[str]]:
    """Order zero-second connections at one clock so that each follows those it depends on.

    A connection scan visits connections once, by departure. When several take no time at the
    same clock, one may depend on another: riding on along the same trip, staying aboard through a
    link, or alighting and changing with no minimum time to board the other. Sorting those ties by
    trip ID lost such journeys (review F1: a false "unreachable" or a false proof, depending on
    names). Here each such block is ordered topologically (ties keep the sorted order, so the
    result is deterministic); reverse scans read the same order backwards, which is the dual order
    they need. A dependency cycle has no valid order: it is reported so that the planner withholds
    every negative verdict rather than trust an incomplete scan. Connections that take time are
    never affected: they already sort after every zero-second one at their clock.
    """
    import heapq  # noqa: PLC0415

    out: list[IndexedConnection] = []
    cycles: list[str] = []
    zero_board: dict[str, list[str]] = {}

    def zero_targets(stop: str) -> list[str]:
        if stop not in zero_board:
            zero_board[stop] = [e.to_stop_id for e in graph.transfer_options(stop, default_same_stop_sec)
                                if e.board_after_sec == 0]
        return zero_board[stop]

    i, n = 0, len(fwd)
    while i < n:
        c = fwd[i]
        j = i + 1
        if c.arrival_sec == c.departure_sec:
            while j < n and fwd[j].departure_sec == c.departure_sec and fwd[j].arrival_sec == c.departure_sec:
                j += 1
        block = fwd[i:j]
        i = j
        if len(block) == 1:
            out.append(block[0])
            continue
        by_start: dict[str, list[int]] = {}
        at: dict[tuple[str, int], int] = {}
        for k, b in enumerate(block):
            by_start.setdefault(b.from_stop_id, []).append(k)
            at[(b.trip_id, b.call_idx)] = k
        succ: list[set[int]] = [set() for _ in block]
        for k, b in enumerate(block):
            nxt = at.get((b.trip_id, b.call_idx + 1))
            if nxt is not None:
                succ[k].add(nxt)
            arr_seq = graph.trips[b.trip_id].calls[b.call_idx + 1].seq
            for link in links.get((b.trip_id, arr_seq), ()):
                to = graph.trips[link.to_trip_id]
                kb = next(x for x, cc in enumerate(to.calls) if cc.seq == link.to_seq)
                if (link.to_trip_id, kb) in at:
                    succ[k].add(at[(link.to_trip_id, kb)])
            if b.dropoff_allowed:
                for w in zero_targets(b.to_stop_id):
                    succ[k].update(x for x in by_start.get(w, ()) if block[x].pickup_allowed and x != k)
        indeg = [0] * len(block)
        for k in range(len(block)):
            for x in succ[k]:
                indeg[x] += 1
        ready = [k for k in range(len(block)) if indeg[k] == 0]
        heapq.heapify(ready)
        order: list[int] = []
        while ready:
            k = heapq.heappop(ready)
            order.append(k)
            for x in succ[k]:
                indeg[x] -= 1
                if indeg[x] == 0:
                    heapq.heappush(ready, x)
        if len(order) < len(block):
            stuck = [k for k in range(len(block)) if k not in set(order)]
            cycles.append(f"{len(stuck)} zero-second connections at {c.departure_sec} s depend on each other in a "
                          f"cycle (trips {', '.join(sorted({block[k].trip_id for k in stuck})[:4])})")
            order += stuck  # no order is valid for them; the planner withholds negative verdicts
        out.extend(block[k] for k in order)
    return out, cycles


def build_ride_leg(
    graph: TimetableGraph,
    trip: Trip,
    start_idx: int,
    end_idx: int,
    in_seat_from_previous: bool = False,
) -> RideLeg:
    phys = graph.physical_run_id(trip.trip_id)
    atoms = []
    for i in range(start_idx, end_idx):
        c0 = trip.calls[i]
        c1 = trip.calls[i + 1]
        atoms.append(
            RideAtom(
                service_date=trip.service_date,
                physical_run_id=phys,
                trip_id=trip.trip_id,
                from_seq=c0.seq,
                to_seq=c1.seq,
                from_stop_id=c0.stop_id,
                to_stop_id=c1.stop_id,
                departure_sec=c0.departure_sec,
                arrival_sec=c1.arrival_sec,
                mode=trip.mode,
                line_name=trip.line_name,
            )
        )
    return RideLeg(
        trip_id=trip.trip_id,
        physical_run_id=phys,
        route_id=trip.route_id,
        line_name=trip.line_name,
        mode=trip.mode,
        operator=trip.operator,
        from_stop_id=trip.calls[start_idx].stop_id,
        to_stop_id=trip.calls[end_idx].stop_id,
        from_seq=trip.calls[start_idx].seq,
        to_seq=trip.calls[end_idx].seq,
        departure_sec=trip.calls[start_idx].departure_sec,
        arrival_sec=trip.calls[end_idx].arrival_sec,
        atoms=tuple(atoms),
        in_seat_from_previous=in_seat_from_previous,
    )


@dataclass(frozen=True)
class _ReadyLabel:
    ready_sec: int
    leave_origin_sec: int
    changes: int
    walk_sec: int
    touched_zone1: bool
    shared_bonus_sec: int
    visited_hubs: frozenset[str]
    steps: tuple[JourneyStep, ...]
    first_run_id: str


@dataclass(frozen=True)
class _AboardLabel:
    board_idx: int
    leave_origin_sec: int
    changes: int
    walk_sec: int
    touched_zone1: bool
    shared_bonus_sec: int
    visited_hubs: frozenset[str]
    prior_steps: tuple[JourneyStep, ...]
    first_run_id: str
    in_seat_from_previous: bool = False


def _label_dominated(
    cand: _ReadyLabel,
    existing: list[_ReadyLabel],
    slack_sec: int,
    preserve_distinct_first_run: bool,
) -> bool:
    for other in existing:
        if preserve_distinct_first_run and other.first_run_id != cand.first_run_id:
            # Still prune if dramatically worse beyond slack across all dimensions
            if (
                other.ready_sec + slack_sec < cand.ready_sec
                and other.changes <= cand.changes
                and (not cand.touched_zone1 or not other.touched_zone1 or other.touched_zone1 == cand.touched_zone1)
                and other.shared_bonus_sec >= cand.shared_bonus_sec
            ):
                if not (other.touched_zone1 and not cand.touched_zone1):
                    return True
            continue

        # Same first_run_id (or run diversity disabled): strict multi-criteria dominance
        zone_ok = (not other.touched_zone1) or cand.touched_zone1
        if (
            other.ready_sec <= cand.ready_sec
            and other.leave_origin_sec >= cand.leave_origin_sec
            and other.changes <= cand.changes
            and other.walk_sec <= cand.walk_sec
            and zone_ok
            and other.shared_bonus_sec >= cand.shared_bonus_sec
        ):
            return True
    return False


def _has_gratuitous_parallel_detour(
    index: CompiledTimetableIndex,
    steps: tuple[JourneyStep, ...],
) -> bool:
    """Detect artificial detours (`OPT-07`) where a traveller leaves hub H1 via an
    extra vehicle leg (e.g. street bus) only to board line L at H2 when line L
    already directly connects H1 -> H2."""
    graph = index.graph
    rides = [s for s in steps if isinstance(s, RideLeg)]
    if len(rides) < 3:
        return False
    for i in range(len(rides) - 2):
        h1 = graph.hub_or_parent(rides[i].to_stop_id)
        for j in range(i + 2, len(rides)):
            later_line = rides[j].line_name
            h2 = graph.hub_or_parent(rides[j].from_stop_id)
            if (later_line, h1, h2) in index.line_direct_hub_pairs:
                return True
    return False


def find_individual_journeys(
    index: CompiledTimetableIndex,
    req: TravellerRequest,
    max_arrival_sec: int,
    max_changes: int = 4,
    slack_sec: int = 300,
    max_labels_per_stop: int = 16,
    shared_atoms_bonus: set[tuple[str, int, int]] | None = None,
    required_physical_run_id: str | None = None,
    allow_hub_revisit: bool = False,
    connections_slice: list[IndexedConnection] | None = None,
    budget: Budget | None = None,
) -> list[IndividualJourney]:
    """Multi-label Connection Scan returning physically valid, non-looping journeys.

    - Preserves tied earliest arrivals across distinct runs (`09-evaluation.md`).
    - Retains Zone-1-avoiding routes (`05-fares.md`).
    - Optionally rewards `shared_atoms_bonus` `(physical_run_id, from_seq, to_seq)`
      and/or enforces boarding `required_physical_run_id` (`06-solvers.md`).
    - Maximises `leave_origin_sec` for identical arrivals so downstream joiners
      do not leave home unnecessarily early (`GRP-07`).
    """
    graph = index.graph
    shared_set = shared_atoms_bonus or set()
    ready_at: dict[str, list[_ReadyLabel]] = {}
    aboard: dict[str, list[_AboardLabel]] = {}

    def push_ready(stop_id: str, lbl: _ReadyLabel) -> None:
        if lbl.ready_sec > max_arrival_sec or lbl.changes > max_changes:
            return
        bucket = ready_at.setdefault(stop_id, [])
        if _label_dominated(lbl, bucket, slack_sec=slack_sec, preserve_distinct_first_run=True):
            return
        bucket.append(lbl)
        if len(bucket) > max_labels_per_stop:
            bucket.sort(
                key=lambda x: (
                    x.ready_sec,
                    -x.shared_bonus_sec,
                    x.touched_zone1,
                    x.changes,
                    -x.leave_origin_sec,
                )
            )
            del bucket[max_labels_per_stop:]

    # Seed origin or onboard state
    if req.onboard is not None:
        ob = req.onboard
        tr = graph.trips.get(ob.trip_id)
        if tr is not None:
            for idx, call in enumerate(tr.calls):
                if call.seq == ob.next_call_seq and idx > 0:
                    prev_call = tr.calls[idx - 1]
                    z1 = prev_call.stop_id in index.zone1_stops
                    phys = graph.physical_run_id(ob.trip_id)
                    aboard[ob.trip_id] = [
                        _AboardLabel(
                            board_idx=idx - 1,
                            leave_origin_sec=req.ready_time_sec,
                            changes=0,
                            walk_sec=0,
                            touched_zone1=z1,
                            shared_bonus_sec=0,
                            visited_hubs=frozenset({graph.hub_or_parent(prev_call.stop_id)}),
                            prior_steps=(),
                            first_run_id=phys,
                        )
                    ]
                    break
    else:
        for acc in req.origins:
            t0 = req.ready_time_sec + acc.walk_seconds
            steps0: tuple[JourneyStep, ...] = (
                (
                    TransferLeg(
                        kind="access",
                        from_stop_id="ORIGIN",
                        to_stop_id=acc.stop_id,
                        start_sec=req.ready_time_sec,
                        end_sec=t0,
                        walk_seconds=acc.walk_seconds,
                        min_required_seconds=acc.walk_seconds,
                        provenance="street_walk_estimate",
                        certainty="estimated",
                    ),
                )
                if acc.walk_seconds > 0
                else ()
            )
            hub0 = graph.hub_or_parent(acc.stop_id)
            push_ready(
                acc.stop_id,
                _ReadyLabel(
                    ready_sec=t0,
                    leave_origin_sec=req.ready_time_sec,
                    changes=0,
                    walk_sec=acc.walk_seconds,
                    touched_zone1=acc.stop_id in index.zone1_stops,
                    shared_bonus_sec=0,
                    visited_hubs=frozenset({hub0}),
                    steps=steps0,
                    first_run_id="",
                ),
            )
            for edge in index.outgoing_transfers_with_self(acc.stop_id):
                if edge.to_stop_id == acc.stop_id:
                    continue
                t_xfer = t0 + edge.board_after_sec
                xfer_step = TransferLeg(
                    kind="access",
                    from_stop_id=acc.stop_id,
                    to_stop_id=edge.to_stop_id,
                    start_sec=t0,
                    end_sec=t_xfer,
                    walk_seconds=edge.walk_seconds,
                    min_required_seconds=edge.min_seconds,
                    provenance=edge.provenance,
                    certainty=edge.certainty,
                )
                push_ready(
                    edge.to_stop_id,
                    _ReadyLabel(
                        ready_sec=t_xfer,
                        leave_origin_sec=req.ready_time_sec,
                        changes=0,
                        walk_sec=acc.walk_seconds + edge.walk_seconds,
                        touched_zone1=(acc.stop_id in index.zone1_stops)
                        or (edge.to_stop_id in index.zone1_stops),
                        shared_bonus_sec=0,
                        visited_hubs=frozenset({hub0, graph.hub_or_parent(edge.to_stop_id)}),
                        steps=steps0 + (xfer_step,),
                        first_run_id="",
                    ),
                )

    dest_egress = {d.stop_id: d.walk_seconds for d in req.destinations}
    completed: list[IndividualJourney] = []
    scan_conns = connections_slice if connections_slice is not None else index.connections_fwd

    for conn in scan_conns:
        if budget is not None:
            budget.tick()
        if conn.departure_sec < req.ready_time_sec and req.onboard is None:
            continue
        if conn.departure_sec > max_arrival_sec:
            break

        tr = graph.trips[conn.trip_id]

        # 1. Board new passengers waiting at conn.from_stop_id
        if conn.pickup_allowed and conn.from_stop_id in ready_at:
            trip_bucket = aboard.setdefault(conn.trip_id, [])
            for rlbl in ready_at[conn.from_stop_id]:
                if rlbl.ready_sec > conn.departure_sec:
                    continue
                has_prior_ride = any(isinstance(s, RideLeg) for s in rlbl.steps)
                new_changes = rlbl.changes + (1 if has_prior_ride else 0)
                if new_changes > max_changes:
                    continue

                # If this is the very first transit boarding from origin, shift leave_origin_sec
                # as late as possible so downstream joiners don't wait idly on the platform!
                leave_sec = rlbl.leave_origin_sec
                adjusted_steps = rlbl.steps
                if not has_prior_ride and req.onboard is None:
                    idle_shift = conn.departure_sec - rlbl.ready_sec
                    if idle_shift > 0:
                        leave_sec = req.ready_time_sec + idle_shift
                        adjusted_steps = tuple(
                            TransferLeg(
                                kind=s.kind,
                                from_stop_id=s.from_stop_id,
                                to_stop_id=s.to_stop_id,
                                start_sec=s.start_sec + idle_shift,
                                end_sec=s.end_sec + idle_shift,
                                walk_seconds=s.walk_seconds,
                                min_required_seconds=s.min_required_seconds,
                                provenance=s.provenance,
                                certainty=s.certainty,
                            )
                            if isinstance(s, TransferLeg)
                            else s
                            for s in rlbl.steps
                        )

                cand_ab = _AboardLabel(
                    board_idx=conn.call_idx,
                    leave_origin_sec=leave_sec,
                    changes=new_changes,
                    walk_sec=rlbl.walk_sec,
                    touched_zone1=rlbl.touched_zone1 or (conn.from_stop_id in index.zone1_stops),
                    shared_bonus_sec=rlbl.shared_bonus_sec,
                    visited_hubs=rlbl.visited_hubs,
                    prior_steps=adjusted_steps,
                    first_run_id=rlbl.first_run_id or conn.physical_run_id,
                )
                # Deduplicate aboard bucket
                if not any(
                    ex.changes <= cand_ab.changes
                    and ex.leave_origin_sec >= cand_ab.leave_origin_sec
                    and ((not ex.touched_zone1) or cand_ab.touched_zone1)
                    and ex.shared_bonus_sec >= cand_ab.shared_bonus_sec
                    and ex.board_idx == cand_ab.board_idx
                    for ex in trip_bucket
                ):
                    trip_bucket.append(cand_ab)
                    if len(trip_bucket) > max_labels_per_stop:
                        trip_bucket.sort(
                            key=lambda x: (-x.shared_bonus_sec, x.changes, x.touched_zone1, -x.leave_origin_sec)
                        )
                        del trip_bucket[max_labels_per_stop:]

        if conn.trip_id not in aboard:
            continue

        # 2. Advance all passengers currently aboard conn.trip_id across this connection
        atom_key = (conn.physical_run_id, conn.atom.from_seq, conn.atom.to_seq)
        atom_bonus = conn.atom.duration_sec if atom_key in shared_set else 0
        to_hub = graph.hub_or_parent(conn.to_stop_id)
        from_hub = graph.hub_or_parent(conn.from_stop_id)
        z1_to = conn.to_stop_id in index.zone1_stops

        surviving_aboard: list[_AboardLabel] = []
        for ab in aboard[conn.trip_id]:
            if ab.board_idx > conn.call_idx:
                surviving_aboard.append(ab)
                continue

            # Anti-loop check: prevent revisiting an already-visited hub from a different hub
            if not allow_hub_revisit and to_hub != from_hub and to_hub in ab.visited_hubs:
                continue

            updated_ab = _AboardLabel(
                board_idx=ab.board_idx,
                leave_origin_sec=ab.leave_origin_sec,
                changes=ab.changes,
                walk_sec=ab.walk_sec,
                touched_zone1=ab.touched_zone1 or z1_to,
                shared_bonus_sec=ab.shared_bonus_sec + atom_bonus,
                visited_hubs=ab.visited_hubs | {to_hub},
                prior_steps=ab.prior_steps,
                first_run_id=ab.first_run_id,
                in_seat_from_previous=ab.in_seat_from_previous,
            )
            surviving_aboard.append(updated_ab)

            # Stay aboard onto a linked trip (`transfer_type = 4`) from this call
            for link in index.valid_links.get((conn.trip_id, tr.calls[conn.call_idx + 1].seq), ()):
                nxt_tid = link.to_trip_id
                nxt_trip = graph.trips.get(nxt_tid)
                if nxt_trip is None:
                    continue
                k = next((i for i, c in enumerate(nxt_trip.calls) if c.seq == link.to_seq), None)
                if k is None:
                    continue
                leg_so_far = build_ride_leg(
                    graph, tr, updated_ab.board_idx, conn.call_idx + 1, updated_ab.in_seat_from_previous
                )
                aboard.setdefault(nxt_tid, []).append(
                    _AboardLabel(
                        board_idx=k,
                        leave_origin_sec=updated_ab.leave_origin_sec,
                        changes=updated_ab.changes,
                        walk_sec=updated_ab.walk_sec,
                        touched_zone1=updated_ab.touched_zone1,
                        shared_bonus_sec=updated_ab.shared_bonus_sec,
                        visited_hubs=updated_ab.visited_hubs,
                        prior_steps=updated_ab.prior_steps + (leg_so_far,),
                        first_run_id=updated_ab.first_run_id,
                        in_seat_from_previous=True,
                    )
                )

            if not conn.dropoff_allowed or conn.arrival_sec > max_arrival_sec:
                continue

            ride_leg = build_ride_leg(
                graph, tr, updated_ab.board_idx, conn.call_idx + 1, updated_ab.in_seat_from_previous
            )
            steps_now = updated_ab.prior_steps + (ride_leg,)

            # Check arrival at destination (direct or via transfer/egress walk)
            if conn.to_stop_id in dest_egress:
                eg_w = dest_egress[conn.to_stop_id]
                fin_arr = conn.arrival_sec + eg_w
                if fin_arr <= max_arrival_sec:
                    fin_steps = (
                        steps_now
                        + (
                            TransferLeg(
                                kind="egress",
                                from_stop_id=conn.to_stop_id,
                                to_stop_id="DESTINATION",
                                start_sec=conn.arrival_sec,
                                end_sec=fin_arr,
                                walk_seconds=eg_w,
                                min_required_seconds=eg_w,
                                provenance="street_walk_estimate",
                                certainty="estimated",
                            ),
                        )
                        if eg_w > 0
                        else steps_now
                    )
                    if required_physical_run_id is None or any(
                        isinstance(s, RideLeg) and s.physical_run_id == required_physical_run_id
                        for s in fin_steps
                    ):
                        completed.append(
                            IndividualJourney(
                                traveller_id=req.traveller_id,
                                ready_time_sec=req.ready_time_sec,
                                leave_origin_sec=updated_ab.leave_origin_sec,
                                arrival_sec=fin_arr,
                                steps=fin_steps,
                            )
                        )

            # Propagate alighting & outgoing transfers
            for edge in index.outgoing_transfers_with_self(conn.to_stop_id):
                dest_hub = graph.hub_or_parent(edge.to_stop_id)
                if not allow_hub_revisit and dest_hub != to_hub and dest_hub in updated_ab.visited_hubs:
                    continue

                # Also check if walking across this transfer edge reaches a destination directly
                if edge.to_stop_id != conn.to_stop_id and edge.to_stop_id in dest_egress:
                    eg_w = dest_egress[edge.to_stop_id]
                    walk_arr = conn.arrival_sec + edge.walk_seconds + eg_w
                    if walk_arr <= max_arrival_sec:
                        walk_leg = TransferLeg(
                            kind="walk",
                            from_stop_id=conn.to_stop_id,
                            to_stop_id=edge.to_stop_id,
                            start_sec=conn.arrival_sec,
                            end_sec=conn.arrival_sec + edge.walk_seconds,
                            walk_seconds=edge.walk_seconds,
                            min_required_seconds=edge.min_seconds,
                            provenance=edge.provenance,
                            certainty=edge.certainty,
                        )
                        fin_steps = steps_now + (walk_leg,)
                        if eg_w > 0:
                            fin_steps = fin_steps + (
                                TransferLeg(
                                    kind="egress",
                                    from_stop_id=edge.to_stop_id,
                                    to_stop_id="DESTINATION",
                                    start_sec=conn.arrival_sec + edge.walk_seconds,
                                    end_sec=walk_arr,
                                    walk_seconds=eg_w,
                                    min_required_seconds=eg_w,
                                    provenance="street_walk_estimate",
                                    certainty="estimated",
                                ),
                            )
                        if required_physical_run_id is None or any(
                            isinstance(s, RideLeg) and s.physical_run_id == required_physical_run_id
                            for s in fin_steps
                        ):
                            completed.append(
                                IndividualJourney(
                                    traveller_id=req.traveller_id,
                                    ready_time_sec=req.ready_time_sec,
                                    leave_origin_sec=updated_ab.leave_origin_sec,
                                    arrival_sec=walk_arr,
                                    steps=fin_steps,
                                )
                            )

                if updated_ab.changes >= max_changes:
                    continue

                ready_t = conn.arrival_sec + edge.board_after_sec
                xfer_step = TransferLeg(
                    kind="transfer",
                    from_stop_id=conn.to_stop_id,
                    to_stop_id=edge.to_stop_id,
                    start_sec=conn.arrival_sec,
                    end_sec=ready_t,
                    walk_seconds=edge.walk_seconds,
                    min_required_seconds=edge.min_seconds,
                    provenance=edge.provenance,
                    certainty=edge.certainty,
                )
                push_ready(
                    edge.to_stop_id,
                    _ReadyLabel(
                        ready_sec=ready_t,
                        leave_origin_sec=updated_ab.leave_origin_sec,
                        changes=updated_ab.changes,
                        walk_sec=updated_ab.walk_sec + edge.walk_seconds,
                        touched_zone1=updated_ab.touched_zone1 or (edge.to_stop_id in index.zone1_stops),
                        shared_bonus_sec=updated_ab.shared_bonus_sec,
                        visited_hubs=updated_ab.visited_hubs | {dest_hub},
                        steps=steps_now + (xfer_step,),
                        first_run_id=updated_ab.first_run_id,
                    ),
                )

        aboard[conn.trip_id] = surviving_aboard

    # Deduplicate completed journeys by exact sequence of dated trip/stop RideLegs + arrival + leave_origin
    dedup: dict[tuple, IndividualJourney] = {}
    for j in completed:
        if not allow_hub_revisit and _has_gratuitous_parallel_detour(index, j.steps):
            continue
        ride_sig = tuple(
            (s.trip_id, s.from_seq, s.to_seq)
            for s in j.steps
            if isinstance(s, RideLeg)
        )
        key = (ride_sig, j.arrival_sec)
        prev = dedup.get(key)
        if prev is None or (j.leave_origin_sec, -j.walking_sec) > (prev.leave_origin_sec, -prev.walking_sec):
            dedup[key] = j

    out = sorted(
        dedup.values(),
        key=lambda j: (
            j.arrival_sec,
            j.vehicle_changes,
            -j.leave_origin_sec,
            j.walking_sec,
            tuple(s.trip_id for s in j.steps if isinstance(s, RideLeg)),
        ),
    )
    return out
