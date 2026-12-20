"""Exact single-criterion connection scans over a compact integer view of the timetable.

These are the reference building blocks the collective solvers are checked against:

* `forward_earliest`  - earliest-arrival Connection Scan (Dibbelt et al., 2018) from any
  set of start states (ready at stops, or already aboard a dated trip), with journey
  reconstruction. Used for individual baselines and for post-split suffixes.
* `ArrivalProfile`    - backward profile scan giving, for one traveller, the exact earliest
  arrival at their destination set from *every* state: ready at a stop at time t, just
  alighted at a stop at time t, or seated aboard trip T departing call i.
* `viable_connections` - connections a traveller can both reach and still finish from
  before a deadline. Any journey meeting the deadline uses only viable connections, so
  restricting a search to them loses nothing.

Transfer semantics everywhere: alighting at `v` at time `a` and taking transfer edge
`v -> w` with minimum `m` makes the traveller ready to board at `w` from `a + m`;
reaching a destination stop over an edge costs its `walk_seconds` (no boarding slack).
Staying seated across a GTFS `transfer_type=4` continuation is not a transfer.
"""

from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field

from unison.models import (
    AccessStop,
    IndividualJourney,
    JourneyStep,
    RideLeg,
    TransferLeg,
)
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg

INF = 10**9


@dataclass
class CompactTimetable:
    """Integer arrays mirroring `CompiledTimetableIndex.connections_fwd` order."""

    stop_ids: list[str]
    stop_idx: dict[str, int]
    trip_ids: list[str]
    trip_idx: dict[str, int]
    dep: array
    arr: array
    frm: array
    to: array
    trip: array
    call: array
    pick: bytearray
    drop: bytearray
    trip_conn_pos: list[array]  # per trip: fwd position of each connection, in call order
    out_edges: list[tuple[tuple[int, int, int], ...]]  # per stop: (to, board_after_sec, walk_sec)
    # (trip, arrival call index) -> stay-aboard successors as (trip, departure call index)
    links: dict[tuple[int, int], tuple[tuple[int, int], ...]]
    group_of: list[int]  # per stop: station-group id (hub, else parent, else itself)

    @classmethod
    def from_index(cls, index: CompiledTimetableIndex) -> CompactTimetable:
        g = index.graph
        stop_ids = sorted(g.stops)
        stop_idx = {s: i for i, s in enumerate(stop_ids)}

        def sidx(s: str) -> int:
            if s not in stop_idx:
                stop_idx[s] = len(stop_ids)
                stop_ids.append(s)
            return stop_idx[s]

        conns = index.connections_fwd
        trip_ids = sorted(g.trips)
        trip_idx = {t: i for i, t in enumerate(trip_ids)}
        dep, arr_, frm, to, trip, call = (array("q") for _ in range(6))
        pick, drop = bytearray(), bytearray()
        per_trip: list[list[int]] = [[] for _ in trip_ids]
        for pos, c in enumerate(conns):
            dep.append(c.departure_sec)
            arr_.append(c.arrival_sec)
            frm.append(sidx(c.from_stop_id))
            to.append(sidx(c.to_stop_id))
            ti = trip_idx[c.trip_id]
            trip.append(ti)
            call.append(c.call_idx)
            pick.append(1 if c.pickup_allowed else 0)
            drop.append(1 if c.dropoff_allowed else 0)
            per_trip[ti].append(pos)
        trip_conn_pos = []
        for ti, positions in enumerate(per_trip):
            positions.sort(key=lambda p: call[p])
            trip_conn_pos.append(array("q", positions))

        out: list[list[tuple[int, int, int]]] = [[] for _ in stop_ids]
        for s in list(stop_ids):
            for e in index.outgoing_transfers_with_self(s):
                u = sidx(e.from_stop_id)
                v = sidx(e.to_stop_id)
                while len(out) < len(stop_ids):
                    out.append([])
                out[u].append((v, e.board_after_sec, e.walk_seconds))
        while len(out) < len(stop_ids):
            out.append([])

        links: dict[tuple[int, int], tuple[tuple[int, int], ...]] = {}
        # Only links the index validated (same station, onward departure no earlier than arrival)
        for (from_tid, from_seq), group in index.valid_links.items():
            a_idx = next(i for i, c in enumerate(g.trips[from_tid].calls) if c.seq == from_seq)
            for link in group:
                b_idx = next(i for i, c in enumerate(g.trips[link.to_trip_id].calls) if c.seq == link.to_seq)
                key = (trip_idx[from_tid], a_idx)
                links[key] = links.get(key, ()) + ((trip_idx[link.to_trip_id], b_idx),)

        group_key: dict[str, int] = {}
        group_of = []
        for s in stop_ids:
            key = g.hub_or_parent(s)
            group_of.append(group_key.setdefault(key, len(group_key)))

        return cls(
            stop_ids=stop_ids,
            stop_idx=stop_idx,
            trip_ids=trip_ids,
            trip_idx=trip_idx,
            dep=dep,
            arr=arr_,
            frm=frm,
            to=to,
            trip=trip,
            call=call,
            pick=pick,
            drop=drop,
            trip_conn_pos=trip_conn_pos,
            out_edges=[tuple(x) for x in out],
            links=links,
            group_of=group_of,
        )

    _masks: dict[str, bytearray] = field(default_factory=dict)

    def window(self, t_lo: int, t_hi: int) -> range:
        """Forward positions of connections departing in [t_lo, t_hi]."""
        return range(bisect_left(self.dep, t_lo), bisect_right(self.dep, t_hi))

    def is_last_call(self, pos: int) -> bool:
        return self.call[pos] == len(self.trip_conn_pos[self.trip[pos]]) - 1


# London fare structure gives three cheap families worth searching explicitly: buses and
# trams (flat fare, Hopper), rail that avoids Zone 1, and TfL-only rail (no National Rail
# mixed fare). Each is searched exactly within its restricted network; together they are a
# coverage aid for Cheapest, not a proof that no cheaper journey exists.
FARE_CLASSES = ("bus_tram_only", "avoid_zone_1", "tfl_only")
# The network whose journeys can be priced from verified tables: buses and trams (Hopper), and TfL
# rail between stops that both have fare zones (a zone is never guessed). Used for the priced
# run-anchored family that keeps Cheapest reachable (Engineering 4.5, P5).
PRICED_FAMILY = "priced_network"


def fare_class_mask(index: CompiledTimetableIndex, name: str) -> bytearray:
    ct = compact(index)
    if name in ct._masks:
        return ct._masks[name]
    g = index.graph
    zone1 = {sid for sid, st in g.stops.items() if st.fare_zones and min(st.fare_zones) == 1 and len(st.fare_zones) == 1}
    if name == "priced_network":
        from unison.fares import _stop_zones  # noqa: PLC0415  (the fare engine's own zone lookup)

        zoned = {sid for sid in ct.stop_ids if _stop_zones(g, sid)}
    modes = [g.trips[t].mode for t in ct.trip_ids]
    mask = bytearray(len(ct.dep))
    for pos in range(len(ct.dep)):
        mode = modes[ct.trip[pos]]
        if name == "bus_tram_only":
            ok = mode in ("bus", "tram")
        elif name == "avoid_zone_1":
            ok = mode in ("bus", "tram") or (
                ct.stop_ids[ct.frm[pos]] not in zone1 and ct.stop_ids[ct.to[pos]] not in zone1
            )
        elif name == "tfl_only":
            ok = mode != "national-rail"
        elif name == "priced_network":
            ok = mode in ("bus", "tram") or (mode != "national-rail" and ct.stop_ids[ct.frm[pos]] in zoned
                                             and ct.stop_ids[ct.to[pos]] in zoned)
        else:
            raise ValueError(name)
        mask[pos] = 1 if ok else 0
    ct._masks[name] = mask
    return mask


def compact(index: CompiledTimetableIndex) -> CompactTimetable:
    """Memoised compact view (built once per index)."""
    ct = getattr(index, "_compact", None)
    if ct is None:
        ct = CompactTimetable.from_index(index)
        index._compact = ct  # type: ignore[attr-defined]
    return ct


# ---------------------------------------------------------------------------
# Start states
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReadyAt:
    """Ready to board at `stop_id` from `time_sec`, having walked `walk_sec` to get there."""

    stop_id: str
    time_sec: int
    walk_sec: int = 0
    note: str = ""


@dataclass(frozen=True)
class Alighted:
    """Just stepped off a vehicle at `stop_id` at `time_sec` (transfers not yet taken)."""

    stop_id: str
    time_sec: int


@dataclass(frozen=True)
class Riding:
    """Already aboard `trip_id`, between calls, next stopping at call index `next_call_idx`.

    The traveller has paid and boarded earlier; they can alight at the next call (if set-down
    is allowed), stay aboard, or stay seated onto a linked trip. They cannot board anything
    else before reaching that call.
    """

    trip_id: str
    next_call_idx: int


@dataclass(frozen=True)
class Aboard:
    """Seated on `trip_id`, about to ride the connection departing call index `call_idx`."""

    trip_id: str
    call_idx: int


def origin_states(origins: tuple[AccessStop, ...], ready_sec: int) -> list[ReadyAt]:
    return [ReadyAt(a.stop_id, ready_sec + a.walk_seconds, a.walk_seconds, "access") for a in origins]


# ---------------------------------------------------------------------------
# Forward earliest arrival with reconstruction
# ---------------------------------------------------------------------------


@dataclass
class ForwardResult:
    arrival_sec: int
    ready: list[int]
    boarded_call: dict[int, int]  # trip -> earliest call index the traveller can be aboard at
    journey: IndividualJourney | None = None
    stop_bp: dict[int, tuple] = field(default_factory=dict)
    trip_bp: dict[int, tuple] = field(default_factory=dict)


def forward_earliest(
    index: CompiledTimetableIndex,
    traveller_id: str,
    starts: list[ReadyAt] | list[Aboard] | list,
    dest_egress: dict[str, int],
    start_time_sec: int,
    ready_time_sec: int | None = None,
    scan_until_sec: int | None = None,
    reconstruct: bool = True,
    mask: bytearray | None = None,
    cutoff_sec: int | None = None,
    positions: list[int] | None = None,
    scan_past_arrival_sec: int | None = None,
    budget=None,
) -> ForwardResult:
    """Earliest-arrival Connection Scan from mixed start states.

    `start_time_sec` bounds the scan from below (departures earlier than every start are
    skipped). If `scan_until_sec` is given the scan runs to that time even after the
    destination is reached, so `boarded_call` describes forward reachability up to it.
    `scan_past_arrival_sec` instead runs on until that long after the earliest arrival (capped
    by `scan_until_sec`): one scan gives the journey and reachability up to the deadline.

    `positions` (sorted) restricts the scan to those connections. Passing a traveller's viable
    connections (`TravellerBounds.viable_sorted`) is exact for any journey that must arrive by
    their deadline: every connection on such a journey is viable, and so is every connection
    that could tie with one (Engineering 4; tested against the full scan).
    """
    ct = compact(index)
    graph = index.graph
    n = len(ct.stop_ids)
    ready = [INF] * n
    # Back-pointers: stop -> ("start", ReadyAt) | ("alight", trip, alight_call, edge_to, edge_min, edge_walk)
    stop_bp: dict[int, tuple] = {}
    boarded_call: dict[int, int] = {}
    # trip -> ("board", from_stop) | ("start", state) | ("inseat", prev_trip, prev_call, prev_boarding)
    # Back-pointers that leave a trip capture its boarding (call, trip_bp) at that moment, so a
    # later re-boarding of the same trip (possible under a fare-class mask) cannot rewrite how an
    # earlier ride on it was reached.
    trip_bp: dict[int, tuple] = {}
    egress = {ct.stop_idx[s]: w for s, w in dest_egress.items() if s in ct.stop_idx}

    best_arr = INF
    best_end: tuple | None = None

    def relax_dest_from_ready(s: int, t: int, bp: tuple) -> None:
        nonlocal best_arr, best_end
        if s in egress and t + egress[s] < best_arr:
            best_arr = t + egress[s]
            best_end = ("ready", s, bp)

    def arrive_on_trip(ti: int, call_idx: int, a: int, v: int, can_alight: bool) -> None:
        """Aboard trip ti arriving at call_idx (stop v) at time a."""
        nonlocal best_arr, best_end
        boarding = (boarded_call[ti], trip_bp[ti])
        for nti, k in ct.links.get((ti, call_idx), ()):
            if k < boarded_call.get(nti, INF):
                boarded_call[nti] = k
                trip_bp[nti] = ("inseat", ti, call_idx, boarding)
        if not can_alight:
            return
        if v in egress and a + egress[v] < best_arr:
            best_arr = a + egress[v]
            best_end = ("alight", ti, call_idx, v, None, boarding)
        for w, m, wk in ct.out_edges[v]:
            if w != v and w in egress and a + wk + egress[w] < best_arr:
                best_arr = a + wk + egress[w]
                best_end = ("alight", ti, call_idx, v, (w, m, wk), boarding)
            if a + m < ready[w]:
                ready[w] = a + m
                stop_bp[w] = ("alight", ti, call_idx, w, m, wk, boarding)

    for st in starts:
        if isinstance(st, ReadyAt):
            s = ct.stop_idx.get(st.stop_id)
            if s is None:
                continue
            if st.time_sec < ready[s]:
                ready[s] = st.time_sec
                stop_bp[s] = ("start", st)
            relax_dest_from_ready(s, st.time_sec, ("start", st))
            # Admissible access (Engineering 4, review R1): from a start stop the traveller may
            # take any change edge before the first boarding, as after alighting. Search,
            # profiles, the oracle and the split tree all share this contract.
            for w, m, wk in ct.out_edges[s]:
                if w == s:
                    continue
                if w in egress and st.time_sec + wk + egress[w] < best_arr:
                    best_arr = st.time_sec + wk + egress[w]
                    best_end = ("start_walk_end", st, w, wk)
                if st.time_sec + m < ready[w]:
                    ready[w] = st.time_sec + m
                    stop_bp[w] = ("start_walk", st, w, m, wk)
        elif isinstance(st, Aboard):
            ti = ct.trip_idx.get(st.trip_id)
            if ti is not None and st.call_idx < boarded_call.get(ti, INF):
                boarded_call[ti] = st.call_idx
                trip_bp[ti] = ("start", st)
        elif isinstance(st, Riding):
            ti = ct.trip_idx.get(st.trip_id)
            if ti is None or not 0 < st.next_call_idx < len(ct.trip_conn_pos[ti]) + 1:
                continue
            boarded_call[ti] = min(boarded_call.get(ti, INF), st.next_call_idx - 1)
            trip_bp[ti] = ("start", st)
            pos = ct.trip_conn_pos[ti][st.next_call_idx - 1]
            arrive_on_trip(ti, st.next_call_idx, ct.arr[pos], ct.to[pos], bool(ct.drop[pos]))
        elif isinstance(st, Alighted):
            v = ct.stop_idx.get(st.stop_id)
            if v is None:
                continue
            a = st.time_sec
            if v in egress and a + egress[v] < best_arr:
                best_arr = a + egress[v]
                best_end = ("alighted", st, v, None)
            for w, m, wk in ct.out_edges[v]:
                if w != v and w in egress and a + wk + egress[w] < best_arr:
                    best_arr = a + wk + egress[w]
                    best_end = ("alighted", st, v, (w, m, wk))
                if a + m < ready[w]:
                    ready[w] = a + m
                    stop_bp[w] = ("alighted", st, w, m, wk)

    upper = scan_until_sec if scan_until_sec is not None else INF
    if cutoff_sec is not None:
        upper = min(upper, cutoff_sec)  # nothing departing after the cutoff can help
    dep, arr_, frm, to, trip, call, pick, drop = (
        ct.dep, ct.arr, ct.frm, ct.to, ct.trip, ct.call, ct.pick, ct.drop
    )
    if positions is None:
        scan = range(bisect_left(dep, start_time_sec), len(dep))
    else:
        scan = positions[bisect_left(positions, start_time_sec, key=dep.__getitem__):]
    past = scan_past_arrival_sec
    for pos in scan:
        if budget is not None:
            budget.tick(8192)
        d = dep[pos]
        if d > upper:
            break
        if past is not None:
            if d > best_arr + past:
                break
        elif scan_until_sec is None and d >= best_arr:
            break
        if mask is not None and not mask[pos]:
            # An excluded movement cannot be ridden through: anyone aboard this trip before it
            # loses the trip (they may board again after it from a stop they reach legally).
            if boarded_call.get(trip[pos], INF) <= call[pos]:
                del boarded_call[trip[pos]]
                del trip_bp[trip[pos]]
            continue
        ti = trip[pos]
        ci = call[pos]
        on = boarded_call.get(ti, INF) <= ci
        if not on and pick[pos] and ready[frm[pos]] <= d:
            boarded_call[ti] = ci
            trip_bp[ti] = ("board", frm[pos])
            on = True
        if not on:
            continue
        arrive_on_trip(ti, ci + 1, arr_[pos], to[pos], bool(drop[pos]))

    res = ForwardResult(arrival_sec=best_arr, ready=ready, boarded_call=boarded_call, stop_bp=stop_bp, trip_bp=trip_bp)
    if reconstruct and best_end is not None:
        res.journey = _reconstruct(
            index, ct, traveller_id, best_end, best_arr, stop_bp,
            dest_egress, ready_time_sec if ready_time_sec is not None else start_time_sec,
        )
    return res


def _chain_builders(index: CompiledTimetableIndex, ct: CompactTimetable, stop_bp: dict[int, tuple]):
    """Closures rebuilding forward-ordered steps from a forward scan's back-pointers:
    `ride_chain(trip, alight_call, boarding)`, `stop_chain(stop)` and `access_legs(start)`."""
    graph = index.graph

    def access_legs(st: ReadyAt) -> list[JourneyStep]:
        if st.walk_sec > 0:
            return [TransferLeg("access", "ORIGIN", st.stop_id, st.time_sec - st.walk_sec,
                                st.time_sec, st.walk_sec, st.walk_sec)]
        return []

    def ride_chain(ti: int, alight_call: int, boarding: tuple) -> list[JourneyStep]:
        """Forward-ordered steps ending aboard trip `ti` arriving at call `alight_call`, reached
        by `boarding` = (board call, trip back-pointer) as captured when the ride ended."""
        board_call, bp = boarding
        tr = graph.trips[ct.trip_ids[ti]]
        leg = build_ride_leg(graph, tr, board_call, alight_call, bp[0] == "inseat")
        if bp[0] == "inseat":
            _, prev, prev_call, prev_boarding = bp
            return ride_chain(prev, prev_call, prev_boarding) + [leg]
        if bp[0] == "board":
            return stop_chain(bp[1]) + [leg]
        return [leg]

    def stop_chain(s: int) -> list[JourneyStep]:
        """Forward-ordered steps that make the traveller ready at stop `s`."""
        bp = stop_bp[s]
        if bp[0] == "start":
            return access_legs(bp[1])
        if bp[0] == "start_walk":
            _, st, w, m, wk = bp
            return access_legs(st) + [TransferLeg("transfer", st.stop_id, ct.stop_ids[w], st.time_sec,
                                                  st.time_sec + m, wk,
                                                  *_edge_meta(index, st.stop_id, ct.stop_ids[w]))]
        if bp[0] == "alighted":
            # Always an explicit change, even at the same stop: the minimum still applies and
            # an independent replay must see the traveller leave one vehicle before the next.
            _, al, w, m, wk = bp
            return [TransferLeg("transfer", al.stop_id, ct.stop_ids[w], al.time_sec,
                                al.time_sec + m, wk, *_edge_meta(index, al.stop_id, ct.stop_ids[w]))]
        _, ti, alight_call, w, m, wk, boarding = bp
        tr = graph.trips[ct.trip_ids[ti]]
        v_id = tr.calls[alight_call].stop_id
        a = tr.calls[alight_call].arrival_sec
        xfer = TransferLeg("transfer", v_id, ct.stop_ids[w], a, a + m, wk,
                           *_edge_meta(index, v_id, ct.stop_ids[w]))
        return ride_chain(ti, alight_call, boarding) + [xfer]

    return ride_chain, stop_chain, access_legs


def _reconstruct(
    index: CompiledTimetableIndex,
    ct: CompactTimetable,
    traveller_id: str,
    end: tuple,
    arrival: int,
    stop_bp: dict[int, tuple],
    dest_egress: dict[str, int],
    ready_time_sec: int,
) -> IndividualJourney:
    graph = index.graph
    steps: list[JourneyStep] = []

    def egress_leg(stop: int, t: int) -> TransferLeg | None:
        w = dest_egress.get(ct.stop_ids[stop], 0)
        if w <= 0:
            return None
        return TransferLeg("egress", ct.stop_ids[stop], "DESTINATION", t, t + w, w, w)

    ride_chain, stop_chain, access_legs = _chain_builders(index, ct, stop_bp)

    if end[0] == "alighted":
        _, al, v, edge = end
        steps = []
        if edge is None:
            tail = egress_leg(v, al.time_sec)
        else:
            w, m, wk = edge
            steps.append(TransferLeg("walk", al.stop_id, ct.stop_ids[w], al.time_sec,
                                     al.time_sec + wk, wk, *_edge_meta(index, al.stop_id, ct.stop_ids[w])))
            tail = egress_leg(w, al.time_sec + wk)
        if tail:
            steps.append(tail)
    elif end[0] == "start_walk_end":
        _, st, w, wk = end
        steps = access_legs(st) + [TransferLeg("walk", st.stop_id, ct.stop_ids[w], st.time_sec,
                                               st.time_sec + wk, wk,
                                               *_edge_meta(index, st.stop_id, ct.stop_ids[w]))]
        tail = egress_leg(w, st.time_sec + wk)
        if tail:
            steps.append(tail)
    elif end[0] == "ready":
        s = end[1]
        steps = stop_chain(s)
        tail = egress_leg(s, arrival - dest_egress.get(ct.stop_ids[s], 0))
        if tail:
            steps.append(tail)
    else:
        _, ti, alight_call, v, edge, boarding = end
        steps = ride_chain(ti, alight_call, boarding)
        tr = graph.trips[ct.trip_ids[ti]]
        a = tr.calls[alight_call].arrival_sec
        if edge is None:
            tail = egress_leg(v, a)
            if tail:
                steps.append(tail)
        else:
            w, m, wk = edge
            steps.append(TransferLeg("walk", ct.stop_ids[v], ct.stop_ids[w], a, a + wk, wk,
                                     *_edge_meta(index, ct.stop_ids[v], ct.stop_ids[w])))
            tail = egress_leg(w, a + wk)
            if tail:
                steps.append(tail)

    return finalise_journey(traveller_id, ready_time_sec, arrival, tuple(steps))


def _edge_meta(index: CompiledTimetableIndex, u: str, v: str) -> tuple[int, str, str, int | None]:
    """(minimum, provenance, certainty, typical-walker time) of the graph's u -> v change, as a leg
    must claim them."""
    for e in index.outgoing_transfers_with_self(u):
        if e.to_stop_id == v:
            return e.min_seconds, e.provenance, e.certainty, e.typical_seconds
    return 0, "street_walk_estimate", "uncertain", None


def finalise_journey(
    traveller_id: str, ready_time_sec: int, arrival_sec: int, steps: tuple[JourneyStep, ...]
) -> IndividualJourney:
    """Shift pre-boarding walks to just before the first departure (leave as late as possible)."""
    from unison.models import RideLeg

    first_ride = next((i for i, s in enumerate(steps) if isinstance(s, RideLeg)), None)
    leave = ready_time_sec
    if first_ride is not None:
        pre = steps[:first_ride]
        if not pre or all(isinstance(s, TransferLeg) for s in pre):
            ride = steps[first_ride]
            needed = sum(s.end_sec - s.start_sec for s in pre if isinstance(s, TransferLeg))
            leave = max(ready_time_sec, ride.departure_sec - needed)  # type: ignore[union-attr]
            shift = leave - ready_time_sec
            if shift > 0 and pre and pre[0].from_stop_id == "ORIGIN":
                t = leave
                shifted: list[JourneyStep] = []
                for s in pre:
                    span = s.end_sec - s.start_sec
                    shifted.append(TransferLeg(s.kind, s.from_stop_id, s.to_stop_id, t, t + span, s.walk_seconds,
                                               s.min_required_seconds, s.provenance, s.certainty))
                    t += span
                steps = tuple(shifted) + steps[first_ride:]
            elif pre and pre[0].from_stop_id != "ORIGIN":
                leave = ready_time_sec
    return IndividualJourney(
        traveller_id=traveller_id,
        ready_time_sec=ready_time_sec,
        leave_origin_sec=leave,
        arrival_sec=arrival_sec,
        steps=steps,
    )


# ---------------------------------------------------------------------------
# Backward profile
# ---------------------------------------------------------------------------


@dataclass
class ArrivalProfile:
    """Exact earliest destination arrival from any state, valid for arrivals <= `deadline`."""

    ct: CompactTimetable
    egress: dict[int, int]
    deadline: int
    t_lo: int
    aboard_arr: dict[int, int] = field(default_factory=dict)  # fwd position -> arrival
    negdeps: list[list[int]] = field(default_factory=list)
    arrs: list[list[int]] = field(default_factory=list)

    def at_stop(self, s: int, t: int) -> int:
        """Ready to board at stop `s` from time `t` (destination stop counts directly)."""
        best = t + self.egress[s] if s in self.egress else INF
        nd = self.negdeps[s]
        if nd:
            k = bisect_right(nd, -t)
            if k and self.arrs[s][k - 1] < best:
                best = self.arrs[s][k - 1]
        return best

    def latest_departure(self, s: int, limit: int) -> int:
        """Latest departure boarded at stop `s` that still arrives by `limit` (-INF if none)."""
        arrs = self.arrs[s]
        if not arrs or arrs[-1] > limit:
            return -INF
        lo, hi = 0, len(arrs) - 1  # arrivals fall with the index: find the first within the limit
        while lo < hi:
            mid = (lo + hi) // 2
            if arrs[mid] <= limit:
                hi = mid
            else:
                lo = mid + 1
        return -self.negdeps[s][lo]

    def latest_ready(self, s: int, limit: int) -> int:
        """Latest time `t` with `at_stop(s, t) <= limit` (-INF if none). `at_stop` is
        non-decreasing in `t`, so `at_stop(s, t) <= limit` exactly when `t <= latest_ready(s, limit)`."""
        walk = limit - self.egress[s] if s in self.egress else -INF
        return max(walk, self.latest_departure(s, limit))

    def after_alighting(self, v: int, a: int) -> int:
        best = a + self.egress[v] if v in self.egress else INF
        egress = self.egress
        for w, m, wk in self.ct.out_edges[v]:
            if w != v and w in egress and a + wk + egress[w] < best:
                best = a + wk + egress[w]
            nd = self.negdeps[w]
            if nd:
                k = bisect_right(nd, -(a + m))
                if k and self.arrs[w][k - 1] < best:
                    best = self.arrs[w][k - 1]
        return best

    def aboard(self, pos: int) -> int:
        """Seated on the trip about to ride connection `pos`."""
        return self.aboard_arr.get(pos, INF)

    def aboard_after(self, pos: int) -> int:
        """Still seated after riding connection `pos`: continue on the trip or onto a linked trip."""
        ct = self.ct
        ti = ct.trip[pos]
        nxt_call = ct.call[pos] + 1
        positions = ct.trip_conn_pos[ti]
        best = self.aboard(positions[nxt_call]) if nxt_call < len(positions) else INF
        for nti, k in ct.links.get((ti, nxt_call), ()):
            v = self.aboard(ct.trip_conn_pos[nti][k])
            if v < best:
                best = v
        return best

    def from_state(self, st: ReadyAt | Aboard | Alighted | Riding) -> int:
        if isinstance(st, ReadyAt):
            s = self.ct.stop_idx.get(st.stop_id)
            if s is None:
                return INF
            return min(self.at_stop(s, st.time_sec), self.after_alighting(s, st.time_sec))
        if isinstance(st, Alighted):
            s = self.ct.stop_idx.get(st.stop_id)
            return INF if s is None else self.after_alighting(s, st.time_sec)
        if isinstance(st, Riding):
            ti = self.ct.trip_idx.get(st.trip_id)
            if ti is None or not 0 < st.next_call_idx <= len(self.ct.trip_conn_pos[ti]):
                return INF
            pos = self.ct.trip_conn_pos[ti][st.next_call_idx - 1]
            best = self.aboard_after(pos)
            if self.ct.drop[pos]:
                best = min(best, self.after_alighting(self.ct.to[pos], self.ct.arr[pos]))
            return best
        ti = self.ct.trip_idx.get(st.trip_id)
        if ti is None or st.call_idx >= len(self.ct.trip_conn_pos[ti]):
            return INF
        return self.aboard(self.ct.trip_conn_pos[ti][st.call_idx])


def build_arrival_profile(
    index: CompiledTimetableIndex,
    dest_egress: dict[str, int],
    t_lo: int,
    deadline: int,
    positions: list[int] | None = None,
    budget=None,
) -> ArrivalProfile:
    """Backward profile Connection Scan over connections departing in [t_lo, deadline].

    `positions` optionally restricts the scan (e.g. to a traveller's viable connections);
    results stay exact for every state whose optimal continuation uses only those.
    """
    ct = compact(index)
    n = len(ct.stop_ids)
    egress = {ct.stop_idx[s]: w for s, w in dest_egress.items() if s in ct.stop_idx}
    prof = ArrivalProfile(ct=ct, egress=egress, deadline=deadline, t_lo=t_lo,
                          negdeps=[[] for _ in range(n)], arrs=[[] for _ in range(n)])
    negdeps, arrs, aboard_arr = prof.negdeps, prof.arrs, prof.aboard_arr
    dep, arr_, frm, to, trip, call, pick, drop = (
        ct.dep, ct.arr, ct.frm, ct.to, ct.trip, ct.call, ct.pick, ct.drop
    )
    order = sorted(positions, reverse=True) if positions is not None else reversed(ct.window(t_lo, deadline))
    after_alighting = prof.after_alighting
    aboard_after = prof.aboard_after
    for pos in order:
        if budget is not None:
            budget.tick(8192)
        if arr_[pos] > deadline:
            continue
        tc = aboard_after(pos)
        if drop[pos]:
            ta = after_alighting(to[pos], arr_[pos])
            if ta < tc:
                tc = ta
        if tc > deadline:
            continue
        aboard_arr[pos] = tc
        if pick[pos]:
            u = frm[pos]
            nd = negdeps[u]
            d = dep[pos]
            if not nd or tc < arrs[u][-1]:
                if nd and nd[-1] == -d:
                    arrs[u][-1] = tc
                else:
                    nd.append(-d)
                    arrs[u].append(tc)
    return prof


# ---------------------------------------------------------------------------
# Viability
# ---------------------------------------------------------------------------


@dataclass
class TravellerBounds:
    traveller_id: str
    earliest_arrival: int
    deadline: int
    profile: ArrivalProfile
    viable: set[int]  # fwd positions usable by a journey arriving <= deadline
    baseline: IndividualJourney | None
    reach: ForwardResult | None = None  # forward scan to the deadline, with back-pointers
    viable_sorted: list[int] | None = None  # `viable` in scan order, for restricted scans


def traveller_bounds(
    index: CompiledTimetableIndex,
    traveller_id: str,
    starts: list,
    dest_egress: dict[str, int],
    ready_sec: int,
    max_detour_sec: int,
    horizon_sec: int = 3 * 3600,
    mask: bytearray | None = None,
    deadline_sec: int | None = None,
    positions: list[int] | None = None,
    budget=None,
) -> TravellerBounds:
    """Earliest arrival, detour deadline, exact profile and viable connection set.

    With `mask` (a fare-class network, Engineering 4.5) everything is exact within that network;
    `deadline_sec` then fixes the deadline (normally the person's own, from the full network)
    instead of the network's earliest arrival plus the allowance. `positions` (sorted, already
    inside the mask) restricts every scan: the person's viable connections in that network are
    exact for journeys meeting their own deadline, as in `forward_earliest`."""
    ct = compact(index)
    # One scan: the earliest journey, then on to the deadline for forward reachability (the
    # back-pointers on the journey cannot change after it arrives; Engineering 4).
    until = ready_sec + horizon_sec + max_detour_sec if deadline_sec is None else deadline_sec
    reach = forward_earliest(index, traveller_id, starts, dest_egress, ready_sec, ready_time_sec=ready_sec,
                             scan_until_sec=until, scan_past_arrival_sec=max_detour_sec if deadline_sec is None else None,
                             reconstruct=True, mask=None if positions is not None else mask, positions=positions,
                             budget=budget)
    fwd = reach
    limit = ready_sec + horizon_sec if deadline_sec is None else deadline_sec
    if fwd.arrival_sec >= INF or fwd.arrival_sec > limit:
        empty = ArrivalProfile(ct=ct, egress={}, deadline=ready_sec, t_lo=ready_sec,
                               negdeps=[[] for _ in ct.stop_ids], arrs=[[] for _ in ct.stop_ids])
        return TravellerBounds(traveller_id, INF, INF, empty, set(), None, viable_sorted=[])
    deadline = fwd.arrival_sec + max_detour_sec if deadline_sec is None else deadline_sec
    # The profile is only queried at states this traveller (or a group containing them) can
    # reach, and every such state is forward-reachable, so scanning only connections the
    # traveller can be aboard keeps it exact there (Engineering 4: the full-window profile was
    # the largest per-traveller cost).
    bc, trip_of, call_of = reach.boarded_call, ct.trip, ct.call
    window = ct.window(ready_sec, deadline) if positions is None else positions
    reachable = [pos for pos in window if bc.get(trip_of[pos], INF) <= call_of[pos]
                 and (mask is None or mask[pos])]
    prof = build_arrival_profile(index, dest_egress, ready_sec, deadline, positions=reachable, budget=budget)
    viable: set[int] = set()
    for pos, t in prof.aboard_arr.items():
        if t <= deadline and reach.boarded_call.get(ct.trip[pos], INF) <= ct.call[pos]:
            viable.add(pos)
    return TravellerBounds(traveller_id, fwd.arrival_sec, deadline, prof, viable, fwd.journey, reach,
                           sorted(viable))


def earliest_tie_alternatives(
    index: CompiledTimetableIndex,
    traveller_id: str,
    origins: tuple[AccessStop, ...],
    ready_sec: int,
    bounds: TravellerBounds,
    dest_egress: dict[str, int],
) -> list[IndividualJourney]:
    """Journeys that reach the destination at the earliest arrival but differ in route.

    Besides the earliest-departure path, take the latest departure from each origin stop that
    still makes the earliest arrival (read from the exact profile); such paths usually wait
    at the origin and change less. Used to pick a practical, conservatively priced
    individual comparator instead of an arbitrary (possibly expensive) tie.
    """
    out = [bounds.baseline] if bounds.baseline is not None else []
    ct, prof, target = compact(index), bounds.profile, bounds.earliest_arrival
    for a in origins:
        s = ct.stop_idx.get(a.stop_id)
        if s is None:
            continue
        earliest_ready = ready_sec + a.walk_seconds
        latest = None
        for negd, arr in zip(prof.negdeps[s], prof.arrs[s]):
            d = -negd
            if d >= earliest_ready and arr <= target and (latest is None or d > latest):
                latest = d
        if latest is None or latest == earliest_ready:
            continue
        res = forward_earliest(index, traveller_id, [ReadyAt(a.stop_id, latest, a.walk_seconds, "access")],
                               dest_egress, latest, ready_time_sec=ready_sec, positions=bounds.viable_sorted)
        if res.journey is not None and res.arrival_sec == target:
            out.append(res.journey)
    return out


def later_boarding_ties(
    index: CompiledTimetableIndex,
    traveller_id: str,
    bounds: TravellerBounds,
    journey: IndividualJourney,
    ready_sec: int,
    dest_egress: dict[str, int],
) -> list[IndividualJourney]:
    """Ties that board the journey's last vehicle at a later call of the same trip (and alight
    where it does, so they arrive at the same time), reached by the scan's own earliest way to
    that stop. No new scan: back-pointers only. A different feeder can mean a later start, less
    walking or another companion (Engineering 4.5, P5: G21's C reached bus 161 one stop later
    by bus 244, walking less than by 291)."""
    rides = [s for s in journey.steps if isinstance(s, RideLeg)]
    reach = bounds.reach
    if not rides or reach is None or rides[-1].in_seat_from_previous:
        return []
    last = rides[-1]
    ct = compact(index)
    ti = ct.trip_idx.get(last.trip_id)
    if ti is None:
        return []
    calls = index.graph.trips[last.trip_id].calls
    b = next(i for i, c in enumerate(calls) if c.seq == last.from_seq)
    a = next(i for i, c in enumerate(calls) if c.seq == last.to_seq)
    tail = journey.steps[journey.steps.index(last) + 1:]
    # The earliest way to each later boarding stop without this trip: a scan with the trip masked
    # out (riding it there would be staying aboard). Viable connections suffice, since a tie's
    # every connection is on a journey meeting the deadline.
    trip_of = ct.trip
    no_trip = _Excluding(lambda pos: trip_of[pos] == ti)
    starts = origin_states(journey_origins(index, journey), ready_sec)
    if not starts:
        return []
    other = forward_earliest(index, traveller_id, starts, {}, ready_sec, ready_time_sec=ready_sec,
                             scan_until_sec=calls[a - 1].departure_sec, reconstruct=False, mask=no_trip,  # type: ignore[arg-type]
                             positions=bounds.viable_sorted)
    ride_chain, stop_chain, _ = _chain_builders(index, ct, other.stop_bp)
    out = []
    for k in range(b + 1, a):
        pos = ct.trip_conn_pos[ti][k]
        s = ct.frm[pos]
        if not ct.pick[pos] or other.ready[s] > ct.dep[pos] or s not in other.stop_bp:
            continue
        try:
            prefix = stop_chain(s)
        except (KeyError, RecursionError):
            continue
        if any(isinstance(x, RideLeg) and x.trip_id == last.trip_id for x in prefix):
            continue  # got there on this very trip: staying aboard, not a later boarding
        leg = build_ride_leg(index.graph, index.graph.trips[last.trip_id], k, a)
        out.append(finalise_journey(traveller_id, ready_sec, journey.arrival_sec, tuple(prefix) + (leg,) + tuple(tail)))
    return out


class _Excluding:
    """Scan mask from a predicate: positions for which `drop(pos)` is true are excluded."""

    def __init__(self, drop) -> None:
        self.drop = drop

    def __getitem__(self, pos: int) -> int:
        return 0 if self.drop(pos) else 1


def journey_origins(index: CompiledTimetableIndex, journey: IndividualJourney) -> tuple[AccessStop, ...]:
    """The origin access a journey actually used (its access walk, or the stop it left from)."""
    first = journey.steps[0] if journey.steps else None
    if first is None:
        return ()
    if isinstance(first, TransferLeg) and first.from_stop_id == "ORIGIN":
        return (AccessStop(first.to_stop_id, first.walk_seconds),)
    return (AccessStop(first.from_stop_id, 0),)


def fewest_rides_journey(
    index: CompiledTimetableIndex,
    traveller_id: str,
    starts: list[ReadyAt],
    dest_egress: dict[str, int],
    ready_sec: int,
    target_arrival: int,
    max_rides: int = 6,
    positions: list[int] | None = None,
) -> IndividualJourney | None:
    """A journey reaching the destination by `target_arrival` with the fewest vehicle boardings.

    Round-based connection scan: round r may board only from stops reachable with r-1 rides
    (stay-aboard links do not count as a ride). A direct train that leaves later than a
    faster-starting path with changes, but arrives at the same time, is found here even though
    the arrival profile hides it behind the later path. `positions` as in `forward_earliest`
    (the target is at most the deadline, so viable connections suffice).
    """
    ct = compact(index)
    graph = index.graph
    egress = {ct.stop_idx[s]: w for s, w in dest_egress.items() if s in ct.stop_idx}
    # per round: stop -> (ready time, back-pointer)
    prev: dict[int, tuple[int, tuple]] = {}
    for st in starts:
        s = ct.stop_idx.get(st.stop_id)
        if s is not None and st.time_sec < prev.get(s, (INF,))[0]:
            prev[s] = (st.time_sec, ("start", st))
    for st in starts:  # admissible access walks (see forward_earliest)
        s = ct.stop_idx.get(st.stop_id)
        if s is None:
            continue
        for w, m, wk in ct.out_edges[s]:
            if w != s and st.time_sec + m < prev.get(w, (INF,))[0]:
                prev[w] = (st.time_sec + m, ("start_walk", st, m, wk))
    rounds: list[tuple[dict[int, tuple], dict[int, tuple[int, tuple]]]] = [({}, dict(prev))]
    for st in starts:  # zero rides: a walk along one change edge to a destination
        s = ct.stop_idx.get(st.stop_id)
        if s is None:
            continue
        for w, m, wk in ct.out_edges[s]:
            if w != s and w in egress and st.time_sec + wk + egress[w] <= target_arrival:
                steps: list[JourneyStep] = []
                if st.walk_sec > 0:
                    steps.append(TransferLeg("access", "ORIGIN", st.stop_id, st.time_sec - st.walk_sec,
                                             st.time_sec, st.walk_sec, st.walk_sec))
                steps.append(TransferLeg("walk", st.stop_id, ct.stop_ids[w], st.time_sec, st.time_sec + wk, wk,
                                         *_edge_meta(index, st.stop_id, ct.stop_ids[w])))
                t = st.time_sec + wk
                if egress[w] > 0:
                    steps.append(TransferLeg("egress", ct.stop_ids[w], "DESTINATION", t, t + egress[w],
                                             egress[w], egress[w]))
                return finalise_journey(traveller_id, ready_sec, t + egress[w], tuple(steps))
    lo, hi = bisect_left(ct.dep, ready_sec), bisect_right(ct.dep, target_arrival)
    window = (range(lo, hi) if positions is None else
              positions[bisect_left(positions, ready_sec, key=ct.dep.__getitem__):
                        bisect_right(positions, target_arrival, key=ct.dep.__getitem__)])
    for r in range(1, max_rides + 1):
        boarded: dict[int, tuple] = {}  # trip -> (board call, ("board", stop) | ("inseat", trip, call))
        cur = dict(prev)
        best: tuple | None = None
        for pos in window:
            ti, ci, d = ct.trip[pos], ct.call[pos], ct.dep[pos]
            b = boarded.get(ti)
            if b is None or b[0] > ci:
                f = ct.frm[pos]
                if ct.pick[pos] and prev.get(f, (INF,))[0] <= d:
                    boarded[ti] = (ci, ("board", f))
                    b = boarded[ti]
            if b is None or b[0] > ci:
                continue
            a, v = ct.arr[pos], ct.to[pos]
            for nti, k in ct.links.get((ti, ci + 1), ()):
                if nti not in boarded or boarded[nti][0] > k:
                    boarded[nti] = (k, ("inseat", ti, ci + 1))
            if not ct.drop[pos]:
                continue
            if v in egress and a + egress[v] <= target_arrival and best is None:
                best = (ti, ci + 1, v, None)
            for w, m, wk in ct.out_edges[v]:
                if best is None and w != v and w in egress and a + wk + egress[w] <= target_arrival:
                    best = (ti, ci + 1, v, (w, m, wk))
                if a + m < cur.get(w, (INF,))[0]:
                    cur[w] = (a + m, ("alight", r, ti, ci + 1, m, wk))
        rounds.append((dict(boarded), cur))
        if best is not None:
            return _rebuild_rounds(index, ct, traveller_id, rounds, r, best, dest_egress, ready_sec)
        if cur == prev:
            return None
        prev = cur
    return None


def _rebuild_rounds(index, ct, traveller_id, rounds, r, end, dest_egress, ready_sec) -> IndividualJourney:
    graph = index.graph

    def trip_steps(rr: int, ti: int, alight_call: int) -> list[JourneyStep]:
        board_call, bp = rounds[rr][0][ti]
        leg = build_ride_leg(graph, graph.trips[ct.trip_ids[ti]], board_call, alight_call, bp[0] == "inseat")
        if bp[0] == "inseat":
            return trip_steps(rr, bp[1], bp[2]) + [leg]
        return stop_steps(rr - 1, bp[1]) + [leg]

    def stop_steps(rr: int, s: int) -> list[JourneyStep]:
        _, bp = rounds[rr][1][s]
        if bp[0] in ("start", "start_walk"):
            st = bp[1]
            out: list[JourneyStep] = []
            if st.walk_sec > 0:
                out.append(TransferLeg("access", "ORIGIN", st.stop_id, st.time_sec - st.walk_sec,
                                       st.time_sec, st.walk_sec, st.walk_sec))
            if bp[0] == "start_walk":
                _, _, m, wk = bp
                out.append(TransferLeg("transfer", st.stop_id, ct.stop_ids[s], st.time_sec, st.time_sec + m, wk,
                                       *_edge_meta(index, st.stop_id, ct.stop_ids[s])))
            return out
        _, r_set, ti, alight_call, m, wk = bp
        call = graph.trips[ct.trip_ids[ti]].calls[alight_call]
        return trip_steps(r_set, ti, alight_call) + [
            TransferLeg("transfer", call.stop_id, ct.stop_ids[s], call.arrival_sec, call.arrival_sec + m, wk,
                        *_edge_meta(index, call.stop_id, ct.stop_ids[s]))]

    ti, alight_call, v, edge = end
    steps = trip_steps(r, ti, alight_call)
    a = graph.trips[ct.trip_ids[ti]].calls[alight_call].arrival_sec
    stop, t = v, a
    if edge is not None:
        w, m, wk = edge
        steps.append(TransferLeg("walk", ct.stop_ids[v], ct.stop_ids[w], a, a + wk, wk,
                                 *_edge_meta(index, ct.stop_ids[v], ct.stop_ids[w])))
        stop, t = w, a + wk
    eg = dest_egress.get(ct.stop_ids[stop], 0)
    if eg > 0:
        steps.append(TransferLeg("egress", ct.stop_ids[stop], "DESTINATION", t, t + eg, eg, eg))
    return finalise_journey(traveller_id, ready_sec, t + eg, tuple(steps))


def journeys_via_trip(
    index: CompiledTimetableIndex,
    traveller_id: str,
    bounds: "TravellerBounds",
    reach: ForwardResult,
    trip_id: str,
    dest_egress: dict[str, int],
    ready_sec: int,
    siblings: dict | None = None,
    admissible=None,
    origins: tuple[AccessStop, ...] = (),
) -> list[IndividualJourney]:
    """Exact journeys riding `trip_id`, boarding at the earliest call the traveller can be aboard
    (forward scan), alighting at (a) the call giving the earliest destination arrival (ties: the
    latest such call) and (b) the latest call that still meets the deadline (longest possible
    shared ride). Prefix from the scan's back-pointers, suffix from a scan starting at the
    alighting point; both are exact earliest paths (Engineering 4: run-anchored menus).

    Engineering 4.5 (review F8): the earliest of the tied exits is offered too, and with
    `admissible` (a journey -> bool test of the prohibitions that apply to this person whatever
    the others do, such as doubling back) an exit whose journey fails it is replaced by the next
    tied exit, or for the longest ride the next earlier exit, that passes. At Canada Water in G21
    the latest tied exit rode on to Bermondsey and back; the tied exit before it did not.

    With `origins`, each exit is also offered boarding at the latest call before it that the
    traveller can walk to from an origin in time (access, then at most one change edge): joining
    the shared vehicle further along, leaving later and changing less (GRP-07; G19's B walked to
    the next Central line station instead of riding another train to an earlier one).

    The scan returns one earliest suffix, possibly with a tight first change when a later
    boarding arrives just as early. So each alighting point also gets the suffix whose first
    change leaves the most spare time at the same arrival (the latest such boarding, from the
    profile, then an exact scan aboard it), letting robust ranking choose (review A). With
    `siblings` given, that roomier journey is stored there under its base journey's `ride_key`
    instead of being returned, so a caller can cap its menus on base journeys alone."""
    ct = compact(index)
    ti = ct.trip_idx.get(trip_id)
    if ti is None or ti not in reach.boarded_call or ti not in reach.trip_bp:
        return []
    i0 = reach.boarded_call[ti]
    positions = ct.trip_conn_pos[ti]
    exits: list[tuple[int, int]] = []  # (arrival, exit call) for every exit meeting the deadline
    for j in range(i0 + 1, len(positions) + 1):
        pos = positions[j - 1]
        if not ct.drop[pos]:
            continue
        arrival = bounds.profile.after_alighting(ct.to[pos], ct.arr[pos])
        if arrival <= bounds.deadline:
            exits.append((arrival, j))
    if not exits:
        return []
    best_arr = min(a for a, _ in exits)
    tied = [j for a, j in exits if a == best_arr]  # in call order
    ride_chain, _, _ = _chain_builders(index, ct, reach.stop_bp)
    built: dict[int, IndividualJourney | None] = {}

    def journey_at(j: int) -> IndividualJourney | None:
        if j not in built:
            prefix = ride_chain(ti, j, (i0, reach.trip_bp[ti]))
            pos = positions[j - 1]
            stop_id, arr = ct.stop_ids[ct.to[pos]], ct.arr[pos]
            suffix = forward_earliest(index, traveller_id, [Alighted(stop_id, arr)], dest_egress, arr,
                                      ready_time_sec=ready_sec, positions=bounds.viable_sorted)
            if suffix.journey is None or suffix.arrival_sec > bounds.deadline:
                built[j] = None
            else:
                base = finalise_journey(traveller_id, ready_sec, suffix.arrival_sec,
                                        tuple(prefix) + tuple(suffix.journey.steps))
                built[j] = base
                robust = _roomiest_first_change(index, ct, traveller_id, bounds, ct.to[pos], arr, suffix,
                                                dest_egress, ready_sec)
                if robust is not None:
                    roomy = finalise_journey(traveller_id, ready_sec, suffix.arrival_sec, tuple(prefix) + robust)
                    sib[j] = roomy
        return built[j]

    sib: dict[int, IndividualJourney] = {}
    chosen: list[int] = []
    calls = index.graph.trips[trip_id].calls

    def walk_in(k: int) -> list | None:
        """Legs from an origin to the stop of call k in time to board there, or None."""
        stop, dep = calls[k].stop_id, calls[k].departure_sec
        best = None
        for o in origins:
            t0 = ready_sec + o.walk_seconds
            if o.stop_id == stop and t0 <= dep:
                legs = [TransferLeg("access", "ORIGIN", stop, ready_sec, t0, o.walk_seconds, o.walk_seconds)]                     if o.walk_seconds else []
                cand = (len(legs), legs)
            else:
                cand = None
                for e in index.outgoing_transfers_with_self(o.stop_id):
                    if e.to_stop_id == stop and e.to_stop_id != o.stop_id and t0 + e.board_after_sec <= dep:
                        legs = ([TransferLeg("access", "ORIGIN", o.stop_id, ready_sec, t0, o.walk_seconds,
                                             o.walk_seconds)] if o.walk_seconds else [])
                        legs.append(TransferLeg("transfer", o.stop_id, stop, t0, t0 + e.board_after_sec, e.walk_seconds,
                                                *_edge_meta(index, o.stop_id, stop)))
                        cand = (len(legs), legs)
                        break
            if cand is not None and (best is None or cand[0] < best[0]):
                best = cand
        return None if best is None else best[1]

    def first_good(candidates) -> None:
        for j in candidates:
            jj = journey_at(j)
            if jj is not None and (admissible is None or admissible(jj)):
                chosen.append(j)
                return

    first_good(reversed(tied))  # the latest tied exit an admissible journey takes
    first_good(tied)  # the earliest tied exit
    first_good([j for _, j in reversed(exits)])  # the longest admissible ride
    if admissible is None:  # Engineering 4 behaviour plus the earliest tied exit
        chosen = [tied[-1], tied[0], exits[-1][1]]
    out = []
    for j in sorted(set(chosen)):
        base = journey_at(j)
        if base is None:
            continue
        out.append(base)
        if j in sib:
            if siblings is None:
                out.append(sib[j])
            else:
                siblings[ride_key(base)] = sib[j]
        if origins:
            k = next((k for k in range(j - 1, i0 - 1, -1) if ct.pick[positions[k]] and walk_in(k) is not None), None)
            if k is not None and k != i0:
                rest = list(base.steps)
                first_t = next(x for x, st in enumerate(rest) if isinstance(st, RideLeg) and st.trip_id == trip_id)
                end = next(i for i, c in enumerate(calls) if c.seq == rest[first_t].to_seq)
                ride = build_ride_leg(index.graph, index.graph.trips[trip_id], k, end)
                direct = finalise_journey(traveller_id, ready_sec, base.arrival_sec,
                                          tuple(walk_in(k) or ()) + (ride,) + tuple(rest[first_t + 1:]))
                if admissible is None or admissible(direct):
                    out.append(direct)
    return out


def journeys_via_trips(
    index: CompiledTimetableIndex,
    traveller_id: str,
    bounds: "TravellerBounds",
    first: IndividualJourney,
    first_trip: str,
    then_trips: list[str],
    dest_egress: dict[str, int],
    ready_sec: int,
    admissible=None,
) -> list[IndividualJourney]:
    """Chains of two shared runs (Engineering 4.5, P5 paired anchors). `first` boards `first_trip`;
    one scan from being aboard it there, over the traveller's viable connections, finds the best
    place to leave it for each of `then_trips` and the earliest way on to them, and each second run
    is ridden to its run-anchored exits as in `journeys_via_trip`. The earliest prefix to a second
    run usually avoids the first (G19: Central 167 then District 918 was never offered)."""
    k = next((i for i, s in enumerate(first.steps) if isinstance(s, RideLeg) and s.trip_id == first_trip), None)
    if k is None or bounds.reach is None:
        return []
    leg = first.steps[k]
    calls = index.graph.trips[first_trip].calls
    board = next(i for i, c in enumerate(calls) if c.seq == leg.from_seq)
    before = tuple(first.steps[:k])
    scan = forward_earliest(index, traveller_id, [Aboard(first_trip, board)], dest_egress, leg.departure_sec,
                            ready_time_sec=ready_sec, scan_until_sec=bounds.deadline, positions=bounds.viable_sorted)
    out: list[IndividualJourney] = []
    for trip_id in then_trips:
        if trip_id == first_trip:
            continue
        for j in journeys_via_trip(index, traveller_id, bounds, scan, trip_id, dest_egress, ready_sec):
            if not any(isinstance(s, RideLeg) and s.trip_id == first_trip for s in j.steps):
                continue  # reached the second run some other way: not a chain
            chained = finalise_journey(traveller_id, ready_sec, j.arrival_sec, before + tuple(j.steps))
            if chained.arrival_sec <= bounds.deadline and (admissible is None or admissible(chained)):
                out.append(chained)
    return out


def ride_key(j: IndividualJourney) -> tuple:
    """A journey's rides (trip and calls) and arrival: what menus deduplicate on."""
    return (tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)), j.arrival_sec)


def _roomiest_first_change(index, ct, traveller_id, bounds, v, a, suffix, dest_egress, ready_sec):
    """Steps after alighting at stop `v` at `a` that arrive as early as `suffix` but board the
    latest departure that still does so, if that leaves more spare time at the first change
    than `suffix` does (None otherwise)."""
    steps = suffix.journey.steps
    if len(steps) < 2 or not isinstance(steps[0], TransferLeg) or not isinstance(steps[1], RideLeg):
        return None
    target = suffix.arrival_sec
    spare0 = steps[1].departure_sec - steps[0].end_sec
    best = None
    for w, m, wk in ct.out_edges[v]:
        d = bounds.profile.latest_departure(w, target)
        if d - (a + m) > (best[0] if best else spare0):
            best = (d - (a + m), w, m, wk, d)
    if best is None:
        return None
    _, w, m, wk, d = best
    viable, dep, frm, pick = bounds.viable_sorted, ct.dep, ct.frm, ct.pick
    lo = bisect_left(viable, d, key=dep.__getitem__)
    hi = bisect_right(viable, d, key=dep.__getitem__)
    board = next((q for q in viable[lo:hi] if frm[q] == w and pick[q] and bounds.profile.aboard(q) <= target), None)
    if board is None:
        return None
    rest = forward_earliest(index, traveller_id, [Aboard(ct.trip_ids[ct.trip[board]], ct.call[board])], dest_egress,
                            d, ready_time_sec=ready_sec, positions=viable)
    if rest.journey is None or rest.arrival_sec != target:
        return None
    v_id, w_id = ct.stop_ids[v], ct.stop_ids[w]
    change = TransferLeg("transfer", v_id, w_id, a, a + m, wk, *_edge_meta(index, v_id, w_id))
    return (change, *rest.journey.steps)
