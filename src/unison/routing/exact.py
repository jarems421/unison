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
    out_edges: list[tuple[tuple[int, int, int], ...]]  # per stop: (to, min_sec, walk_sec)
    inseat_next: dict[int, tuple[int, ...]]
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
                out[u].append((v, e.min_seconds, e.walk_seconds))
        while len(out) < len(stop_ids):
            out.append([])

        inseat: dict[int, tuple[int, ...]] = {}
        for (from_tid, _at), to_tids in g.in_seat_next.items():
            if from_tid in trip_idx:
                nxt = tuple(trip_idx[t] for t in to_tids if t in trip_idx)
                if nxt:
                    inseat[trip_idx[from_tid]] = inseat.get(trip_idx[from_tid], ()) + nxt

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
            inseat_next=inseat,
            group_of=group_of,
        )

    def window(self, t_lo: int, t_hi: int) -> range:
        """Forward positions of connections departing in [t_lo, t_hi]."""
        return range(bisect_left(self.dep, t_lo), bisect_right(self.dep, t_hi))

    def is_last_call(self, pos: int) -> bool:
        return self.call[pos] == len(self.trip_conn_pos[self.trip[pos]]) - 1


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


def forward_earliest(
    index: CompiledTimetableIndex,
    traveller_id: str,
    starts: list[ReadyAt] | list[Aboard] | list,
    dest_egress: dict[str, int],
    start_time_sec: int,
    ready_time_sec: int | None = None,
    scan_until_sec: int | None = None,
    reconstruct: bool = True,
) -> ForwardResult:
    """Earliest-arrival Connection Scan from mixed start states.

    `start_time_sec` bounds the scan from below (departures earlier than every start are
    skipped). If `scan_until_sec` is given the scan runs to that time even after the
    destination is reached, so `boarded_call` describes forward reachability up to it.
    """
    ct = compact(index)
    graph = index.graph
    n = len(ct.stop_ids)
    ready = [INF] * n
    # Back-pointers: stop -> ("start", ReadyAt) | ("alight", trip, alight_call, edge_to, edge_min, edge_walk)
    stop_bp: dict[int, tuple] = {}
    boarded_call: dict[int, int] = {}
    # trip -> ("board", from_stop) | ("start", Aboard) | ("inseat", prev_trip)
    trip_bp: dict[int, tuple] = {}
    egress = {ct.stop_idx[s]: w for s, w in dest_egress.items() if s in ct.stop_idx}

    best_arr = INF
    best_end: tuple | None = None

    def relax_dest_from_ready(s: int, t: int, bp: tuple) -> None:
        nonlocal best_arr, best_end
        if s in egress and t + egress[s] < best_arr:
            best_arr = t + egress[s]
            best_end = ("ready", s, bp)

    for st in starts:
        if isinstance(st, ReadyAt):
            s = ct.stop_idx.get(st.stop_id)
            if s is None:
                continue
            if st.time_sec < ready[s]:
                ready[s] = st.time_sec
                stop_bp[s] = ("start", st)
            relax_dest_from_ready(s, st.time_sec, ("start", st))
        elif isinstance(st, Aboard):
            ti = ct.trip_idx.get(st.trip_id)
            if ti is not None and st.call_idx < boarded_call.get(ti, INF):
                boarded_call[ti] = st.call_idx
                trip_bp[ti] = ("start", st)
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
    dep, arr_, frm, to, trip, call, pick, drop = (
        ct.dep, ct.arr, ct.frm, ct.to, ct.trip, ct.call, ct.pick, ct.drop
    )
    out_edges = ct.out_edges
    for pos in range(bisect_left(dep, start_time_sec), len(dep)):
        d = dep[pos]
        if d > upper or (scan_until_sec is None and d >= best_arr):
            break
        ti = trip[pos]
        ci = call[pos]
        on = boarded_call.get(ti, INF) <= ci
        if not on and pick[pos] and ready[frm[pos]] <= d:
            boarded_call[ti] = ci
            trip_bp[ti] = ("board", frm[pos])
            on = True
        if not on:
            continue
        a = arr_[pos]
        v = to[pos]
        if ci == len(ct.trip_conn_pos[ti]) - 1:
            for nti in ct.inseat_next.get(ti, ()):
                if 0 < boarded_call.get(nti, INF):
                    boarded_call[nti] = 0
                    trip_bp[nti] = ("inseat", ti)
        if not drop[pos]:
            continue
        if v in egress and a + egress[v] < best_arr:
            best_arr = a + egress[v]
            best_end = ("alight", ti, ci + 1, v, None)
        for w, m, wk in out_edges[v]:
            if w != v and w in egress and a + wk + egress[w] < best_arr:
                best_arr = a + wk + egress[w]
                best_end = ("alight", ti, ci + 1, v, (w, m, wk))
            t = a + m
            if t < ready[w]:
                ready[w] = t
                stop_bp[w] = ("alight", ti, ci + 1, w, m, wk)

    res = ForwardResult(arrival_sec=best_arr, ready=ready, boarded_call=boarded_call)
    if reconstruct and best_end is not None:
        res.journey = _reconstruct(
            index, ct, traveller_id, best_end, best_arr, stop_bp, trip_bp, boarded_call,
            dest_egress, ready_time_sec if ready_time_sec is not None else start_time_sec,
        )
    return res


def _reconstruct(
    index: CompiledTimetableIndex,
    ct: CompactTimetable,
    traveller_id: str,
    end: tuple,
    arrival: int,
    stop_bp: dict[int, tuple],
    trip_bp: dict[int, tuple],
    boarded_call: dict[int, int],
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

    def ride_chain(ti: int, alight_call: int) -> list[JourneyStep]:
        """Forward-ordered steps ending aboard trip `ti` arriving at call `alight_call`."""
        board_call = boarded_call[ti]
        bp = trip_bp[ti]
        tr = graph.trips[ct.trip_ids[ti]]
        leg = build_ride_leg(graph, tr, board_call, alight_call, bp[0] == "inseat")
        if bp[0] == "inseat":
            prev = bp[1]
            return ride_chain(prev, len(ct.trip_conn_pos[prev])) + [leg]
        if bp[0] == "board":
            return stop_chain(bp[1]) + [leg]
        return [leg]

    def stop_chain(s: int) -> list[JourneyStep]:
        """Forward-ordered steps that make the traveller ready at stop `s`."""
        bp = stop_bp[s]
        if bp[0] == "start":
            st: ReadyAt = bp[1]
            if st.walk_sec > 0:
                return [TransferLeg("access", "ORIGIN", st.stop_id, st.time_sec - st.walk_sec,
                                    st.time_sec, st.walk_sec, st.walk_sec)]
            return []
        if bp[0] == "alighted":
            _, al, w, m, wk = bp
            if ct.stop_ids[w] == al.stop_id:
                return []
            return [TransferLeg("transfer", al.stop_id, ct.stop_ids[w], al.time_sec,
                                al.time_sec + m, wk, m, *_edge_meta(index, al.stop_id, ct.stop_ids[w]))]
        _, ti, alight_call, w, m, wk = bp
        tr = graph.trips[ct.trip_ids[ti]]
        v_id = tr.calls[alight_call].stop_id
        a = tr.calls[alight_call].arrival_sec
        xfer = TransferLeg("transfer", v_id, ct.stop_ids[w], a, a + m, wk, m,
                           *_edge_meta(index, v_id, ct.stop_ids[w]))
        return ride_chain(ti, alight_call) + [xfer]

    if end[0] == "alighted":
        _, al, v, edge = end
        steps = []
        if edge is None:
            tail = egress_leg(v, al.time_sec)
        else:
            w, m, wk = edge
            steps.append(TransferLeg("walk", al.stop_id, ct.stop_ids[w], al.time_sec,
                                     al.time_sec + wk, wk, m, *_edge_meta(index, al.stop_id, ct.stop_ids[w])))
            tail = egress_leg(w, al.time_sec + wk)
        if tail:
            steps.append(tail)
    elif end[0] == "ready":
        s = end[1]
        steps = stop_chain(s)
        tail = egress_leg(s, arrival - dest_egress.get(ct.stop_ids[s], 0))
        if tail:
            steps.append(tail)
    else:
        _, ti, alight_call, v, edge = end
        steps = ride_chain(ti, alight_call)
        tr = graph.trips[ct.trip_ids[ti]]
        a = tr.calls[alight_call].arrival_sec
        if edge is None:
            tail = egress_leg(v, a)
            if tail:
                steps.append(tail)
        else:
            w, m, wk = edge
            steps.append(TransferLeg("walk", ct.stop_ids[v], ct.stop_ids[w], a, a + wk, wk, m,
                                     *_edge_meta(index, ct.stop_ids[v], ct.stop_ids[w])))
            tail = egress_leg(w, a + wk)
            if tail:
                steps.append(tail)

    return finalise_journey(traveller_id, ready_time_sec, arrival, tuple(steps))


def _edge_meta(index: CompiledTimetableIndex, u: str, v: str) -> tuple[str, str]:
    for e in index.outgoing_transfers_with_self(u):
        if e.to_stop_id == v:
            return e.provenance, e.certainty
    return "street_walk_estimate", "uncertain"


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
            needed = sum(s.min_required_seconds for s in pre if isinstance(s, TransferLeg))
            leave = max(ready_time_sec, ride.departure_sec - needed)  # type: ignore[union-attr]
            shift = leave - ready_time_sec
            if shift > 0 and pre and pre[0].from_stop_id == "ORIGIN":
                t = leave
                shifted: list[JourneyStep] = []
                for s in pre:
                    shifted.append(TransferLeg(s.kind, s.from_stop_id, s.to_stop_id, t,
                                               t + s.min_required_seconds, s.walk_seconds,
                                               s.min_required_seconds, s.provenance, s.certainty))
                    t += s.min_required_seconds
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
        """Still seated after riding connection `pos` (continue on the trip or in-seat successor)."""
        ct = self.ct
        ti = ct.trip[pos]
        nxt_call = ct.call[pos] + 1
        positions = ct.trip_conn_pos[ti]
        if nxt_call < len(positions):
            return self.aboard(positions[nxt_call])
        best = INF
        for nti in ct.inseat_next.get(ti, ()):
            if len(ct.trip_conn_pos[nti]):
                best = min(best, self.aboard(ct.trip_conn_pos[nti][0]))
        return best

    def from_state(self, st: ReadyAt | Aboard | Alighted) -> int:
        if isinstance(st, ReadyAt):
            s = self.ct.stop_idx.get(st.stop_id)
            return INF if s is None else self.at_stop(s, st.time_sec)
        if isinstance(st, Alighted):
            s = self.ct.stop_idx.get(st.stop_id)
            return INF if s is None else self.after_alighting(s, st.time_sec)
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


def traveller_bounds(
    index: CompiledTimetableIndex,
    traveller_id: str,
    starts: list,
    dest_egress: dict[str, int],
    ready_sec: int,
    max_detour_sec: int,
    horizon_sec: int = 3 * 3600,
) -> TravellerBounds:
    """Earliest arrival, detour deadline, exact profile and viable connection set."""
    ct = compact(index)
    fwd = forward_earliest(index, traveller_id, starts, dest_egress, ready_sec,
                           ready_time_sec=ready_sec, scan_until_sec=None, reconstruct=True)
    if fwd.arrival_sec >= INF or fwd.arrival_sec > ready_sec + horizon_sec:
        empty = ArrivalProfile(ct=ct, egress={}, deadline=ready_sec, t_lo=ready_sec,
                               negdeps=[[] for _ in ct.stop_ids], arrs=[[] for _ in ct.stop_ids])
        return TravellerBounds(traveller_id, INF, INF, empty, set(), None)
    deadline = fwd.arrival_sec + max_detour_sec
    reach = forward_earliest(index, traveller_id, starts, dest_egress, ready_sec,
                             scan_until_sec=deadline, reconstruct=False)
    prof = build_arrival_profile(index, dest_egress, ready_sec, deadline)
    viable: set[int] = set()
    for pos, t in prof.aboard_arr.items():
        if t <= deadline and reach.boarded_call.get(ct.trip[pos], INF) <= ct.call[pos]:
            viable.add(pos)
    return TravellerBounds(traveller_id, fwd.arrival_sec, deadline, prof, viable, fwd.journey)
