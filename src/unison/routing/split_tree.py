"""Exact split-tree solver for groups leaving one origin together (`1 -> k`).

Shape searched (and nothing else): the whole group rides together on identical dated
trips from the common origin, then partitions into blocks at some point; every block of
two or more repeats the process from that point, and every singleton finishes on its own
earliest-arrival suffix. Joint walks between vehicles are allowed; a joint path may not
revisit a station group. Re-joining after a split, different origins and staggered
readiness are outside this shape and handled by the menu solver in `collective.py`.

Objective space: one earliest-possible arrival per traveller (each within their own
detour deadline) and the accompanied passenger-seconds of moving time (a passenger
counted once per second they ride with at least one companion). The solver returns
every outcome that is Pareto-optimal over those quantities, so for this shape it is
exact: no plan with this shape is better for one traveller without being worse for
another or carrying less shared riding.

Why it is exact. A joint label at a stop is dominated only by one that is ready no
later, has at least as much shared time and a subset of visited station groups (boardings
only break exact ties), so every continuation of the dominated label is available to the
dominating one with outcomes at least as good. Visited groups matter only where a
continuation could still reach them, so each label keeps its visited set restricted to the
groups reachable from its state (`_Future`, Engineering 4): two labels whose histories
differ only in stations they can never return to are compared directly. Once a traveller travels alone their
best outcome is the exact earliest arrival from the split state, read from their
backward profile (`exact.ArrivalProfile`). Labels are discarded early only when some
member can no longer meet their deadline from that state, which is a valid bound
because the profile gives the earliest arrival over every continuation.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from itertools import combinations, product
import time

from unison.models import (
    CollectivePlan,
    IndividualJourney,
    JourneyStep,
    RideLeg,
    TransferLeg,
    TravellerRequest,
)
from unison.recommendations import extract_shared_intervals_and_events
from unison.routing.budget import Budget
from unison.routing.exact import (
    INF,
    Aboard,
    Alighted,
    ReadyAt,
    TravellerBounds,
    _edge_meta,
    compact,
    finalise_journey,
    forward_earliest,
    origin_states,
    traveller_bounds,
)
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.validation import revisits_station


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _StopLabel:
    ready: int
    shared: int
    rides: int
    visited: int  # bitset of station groups (`_Future`), restricted to those still reachable
    bp: tuple  # ("start", ReadyAt) | ("alight", _AboardLabel, pos, w, m, wk) | ("split_alight", pos, w, m, wk)


@dataclass(frozen=True, slots=True)
class _AboardLabel:
    offset: int  # shared seconds minus the trip's cumulative moving seconds at boarding
    rides: int
    visited: int
    board_call: int
    bp: tuple  # ("board", _StopLabel, trip) | ("inseat", _AboardLabel, prev_pos) | ("split_stay",)


# Dominance (both kinds): no later, no less shared and a subset of the visited station groups;
# rides only break an exact tie on time and shared seconds. Rides are not an objective (the
# outcomes are arrivals and shared time), so a label kept only for having fewer rides could
# never produce a frontier outcome; as a full criterion it cost a third of G04's split states
# (Engineering 4). Equal labels dominate each other, so the first one inserted is kept. The
# comparison is inlined: it runs hundreds of millions of times for large groups.


def _insert_stop(bucket: list[_StopLabel], c: _StopLabel) -> bool:
    r, sh, rd, vis = c.ready, c.shared, c.rides, c.visited
    for e in bucket:
        if e.ready <= r and e.shared >= sh and not e.visited & ~vis and (e.ready < r or e.shared > sh or e.rides <= rd):
            return False
    bucket[:] = [e for e in bucket
                 if not (r <= e.ready and sh >= e.shared and not vis & ~e.visited
                         and (r < e.ready or sh > e.shared or rd <= e.rides))]
    bucket.append(c)
    return True


def _insert_aboard(bucket: list[_AboardLabel], c: _AboardLabel) -> bool:
    off, rd, vis = c.offset, c.rides, c.visited
    for e in bucket:
        if e.offset >= off and not e.visited & ~vis and (e.offset > off or e.rides <= rd):
            return False
    bucket[:] = [e for e in bucket if not (off >= e.offset and not vis & ~e.visited and (off > e.offset or rd <= e.rides))]
    bucket.append(c)
    return True


class _Future:
    """Station groups a block's continuations could still check against its visited set.

    A visited group is only ever tested when a continuation rides into it or walks to it
    after alighting, and every continuation of a block (its own joint riding, then any
    sub-block of two or more) uses connections from the union `P` of the pairwise joint
    viable sets. One backward pass over `P` gives, as bitsets:

    - `rc[pos]`: groups tested by riding `pos` and anything after it;
    - `after[pos]`: groups tested after arriving from `pos` (staying aboard, through links,
      or alighting and walking, then boarding later connections);
    - `reach_stop(w, t)`: groups tested by boarding anything at stop `w` from time `t`.

    Each is a superset of what any continuation can test, so restricting a label's visited
    set to its state's future keeps every test's answer, and dominance on the restricted
    sets stays exact (the dominating label is no later, so its future contains the other's).
    """

    def __init__(self, ct, positions: set[int], sbit: list[int], keep: int = 0, full: bool = False) -> None:
        """`keep`: groups every label must remember whatever its future (those a history-specific
        split ban tests, Engineering 4.5). `full`: remember everything (the unprojected control)."""
        self.default = -1 if full else keep
        P = sorted(positions)
        self.rc: dict[int, int] = {}
        self.after: dict[int, int] = {}
        self._nd: dict[int, list[int]] = {}  # stop -> -departure, ascending (latest first)
        self._un: dict[int, list[int]] = {}  # stop -> union of rc over departures so far
        by_trip: dict[int, tuple[list[int], list[int]]] = {}
        for pos in P:
            calls, poss = by_trip.setdefault(ct.trip[pos], ([], []))
            calls.append(ct.call[pos])
            poss.append(pos)
        for calls, poss in by_trip.values():  # by call order within each trip
            order = sorted(range(len(calls)), key=calls.__getitem__)
            calls[:] = [calls[i] for i in order]
            poss[:] = [poss[i] for i in order]
        self._by_trip = by_trip
        rc, after = self.rc, self.after
        dep, arr, frm, to, trip, call, pick, drop = ct.dep, ct.arr, ct.frm, ct.to, ct.trip, ct.call, ct.pick, ct.drop
        out_edges, links = ct.out_edges, ct.links
        for pos in reversed(P):
            ti, ci, v, a = trip[pos], call[pos], to[pos], arr[pos]
            acc = self.next_on_trip(ti, ci + 1)
            for nti, k in links.get((ti, ci + 1), ()):
                acc |= self.next_on_trip(nti, k)
            if drop[pos]:
                for w, m, _ in out_edges[v]:
                    acc |= sbit[w] | self.reach_stop(w, a + m)
            after[pos] = acc
            rc[pos] = acc | sbit[v]
            if pick[pos]:
                u = frm[pos]
                nd = self._nd.setdefault(u, [])
                un = self._un.setdefault(u, [])
                un.append((un[-1] if un else 0) | rc[pos])
                nd.append(-dep[pos])
        if self.default:
            d = self.default
            for table in (rc, after):
                for k in table:
                    table[k] |= d
            for un in self._un.values():
                un[:] = [x | d for x in un]

    def next_on_trip(self, ti: int, c: int) -> int:
        """Groups tested by staying aboard trip `ti` from call `c`: its next connection in `P`."""
        entry = self._by_trip.get(ti)
        if entry is None:
            return self.default
        calls, poss = entry
        i = bisect_left(calls, c)
        return self.rc.get(poss[i], self.default) if i < len(calls) else self.default

    def reach_stop(self, w: int, t: int) -> int:
        nd = self._nd.get(w)
        if not nd:
            return self.default
        n = bisect_right(nd, -t)  # departures at or after t
        return self._un[w][n - 1] if n else self.default

    def check_recurrence(self, ct, sbit: list[int]) -> list[str]:
        """The sufficient condition of research 14 ("Station history and proof obligations"): for
        every transition s -> q, the groups the transition tests plus F(q) lie inside F(s). Returns
        the violations (empty when the masks are sound); used by tests as a debug assertion."""
        bad: list[str] = []
        sub = lambda a, b: a & ~b == 0  # noqa: E731
        for calls, poss in self._by_trip.values():
            for pos in poss:
                ti, ci, v, a = ct.trip[pos], ct.call[pos], ct.to[pos], ct.arr[pos]
                if not sub(self.after[pos] | sbit[v], self.rc[pos]):
                    bad.append(f"rc[{pos}] misses after or the arrival station")
                need = self.next_on_trip(ti, ci + 1)
                for nti, k in ct.links.get((ti, ci + 1), ()):
                    need |= self.next_on_trip(nti, k)
                if ct.drop[pos]:
                    for w, m, _ in ct.out_edges[v]:
                        need |= sbit[w] | self.reach_stop(w, a + m)
                if not sub(need, self.after[pos]):
                    bad.append(f"after[{pos}] misses a continuation")
                if ct.pick[pos] and not sub(self.rc[pos], self.reach_stop(ct.frm[pos], ct.dep[pos])):
                    bad.append(f"reach_stop at the boarding of {pos} misses rc")
        return bad


# ---------------------------------------------------------------------------
# Plan tree for reconstruction
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Leaf:
    member: str
    kind: str  # "origin" | "split"
    split_pos: int = -1  # connection after which the member is on their own


@dataclass(frozen=True)
class _Group:
    members: tuple[str, ...]
    label: _AboardLabel  # joint label aboard the split connection's trip
    split_pos: int
    children: tuple  # tuple[_Leaf | _Group, ...]


@dataclass(frozen=True)
class _Outcome:
    arrivals: tuple[int, ...]  # aligned with the solving group's member order
    shared: int
    node: object


def _pareto(outcomes: list[_Outcome]) -> list[_Outcome]:
    outcomes = sorted(outcomes, key=lambda o: (sum(o.arrivals), -o.shared))
    kept: list[_Outcome] = []
    for o in outcomes:
        if any(
            k.shared >= o.shared and all(x <= y for x, y in zip(k.arrivals, o.arrivals))
            for k in kept
        ):
            continue
        kept.append(o)
    return kept


def _set_partitions(items: tuple[str, ...]):
    """All set partitions of `items` (Bell number many; fine for k <= 5)."""
    if not items:
        yield []
        return
    first, rest = items[0], items[1:]
    for part in _set_partitions(rest):
        yield [(first,)] + part
        for i in range(len(part)):
            yield part[:i] + [(first,) + part[i]] + part[i + 1:]


# ---------------------------------------------------------------------------
# Solver
# ---------------------------------------------------------------------------


@dataclass
class SplitTreeResult:
    status: str
    baselines: dict[str, IndividualJourney]
    plans: list[CollectivePlan]
    diagnostics: dict[str, int | float | str] = field(default_factory=dict)
    consistency_errors: list[str] = field(default_factory=list)


class SplitTreeSolver:
    def __init__(
        self,
        index: CompiledTimetableIndex,
        travellers: tuple[TravellerRequest, ...],
        max_group_size: int = 4,
        precomputed_bounds: dict[str, TravellerBounds] | None = None,
        forbid_backtracking: bool = True,
        project_history: bool = True,
        use_memo: bool = True,
        revisit_exempt: set[str] | None = None,
    ) -> None:
        if not travellers:
            raise ValueError("No travellers")
        first = travellers[0]
        for t in travellers[1:]:
            if t.origins != first.origins or t.ready_time_sec != first.ready_time_sec:
                raise ValueError("Split-tree shape requires a common origin and readiness time")
        if len(travellers) > max_group_size:
            raise ValueError(f"Split-tree search is limited to {max_group_size} travellers")
        self.index = index
        self.ct = compact(index)
        self.travellers = travellers
        self.ids = tuple(t.traveller_id for t in travellers)
        self.ready = first.ready_time_sec
        self.starts = origin_states(first.origins, self.ready)
        self.bounds: dict[str, TravellerBounds] = dict(precomputed_bounds or {})
        self._cum: dict[int, list[int]] = {}
        self._memo: dict[tuple, list[_Outcome]] = {}
        self._alive_thr: dict[tuple[str, ...], dict[int, int]] = {}  # members -> stop -> latest ready time
        self._futures: dict[tuple[str, ...], _Future] = {}
        self._joint: dict[tuple[str, ...], tuple[list[int], list[int]]] = {}  # block -> positions, departures
        self._lb: dict[tuple[str, int], int] = {}
        self._sbit: list[int] | None = None  # stop -> bit of its station group (0: never tested)
        # (traveller, connection) -> station-group bits: leaving the group there sends that traveller,
        # on their earliest onward journey, back through one of those groups, so the split is
        # unusable for a label whose history contains one (-1: for every history). See `solve`.
        self.banned: dict[tuple[str, int], int] = {}
        self._keep = 0  # union of the ban bits: every label remembers these groups
        self.project_history = project_history
        self.use_memo = use_memo
        # Members allowed to double back: those for whom no known earliest journey avoids it
        # (doubling back is then genuinely faster). The planner passes its tie pool's verdict;
        # standalone use falls back to the scan's own earliest journey.
        self.revisit_exempt = revisit_exempt
        self.stats = {"joint_scans": 0, "split_states": 0, "labels": 0}
        self.budget: Budget | None = None  # set by the planner for cooperative cancellation
        self._leaf_pos: dict[str, int] = {}
        self._suffix_cache: dict[tuple, IndividualJourney | None] = {}
        self._failures: dict[tuple[str, int], int] = {}  # leaf failures found while rebuilding
        self._replacements: list[dict[str, IndividualJourney]] = []
        self.forbid_backtracking = forbid_backtracking

    @property
    def banned_splits(self) -> set[tuple[str, int]]:
        return set(self.banned)

    # -- helpers ----------------------------------------------------------

    def _cumulative(self, ti: int) -> list[int]:
        cum = self._cum.get(ti)
        if cum is None:
            ct = self.ct
            cum = [0]
            for pos in ct.trip_conn_pos[ti]:
                cum.append(cum[-1] + max(0, ct.arr[pos] - ct.dep[pos]))
            self._cum[ti] = cum
        return cum

    def _stop_alive(self, members: tuple[str, ...], deadlines: dict[str, int], w: int, t: int) -> bool:
        """Whether a block ready to board at stop `w` from time `t` could still get every member
        home by their deadline (exact profiles). A stop label only leads to boarding there, so a
        label failing this can never contribute an outcome; skipping it leaves the frontier
        unchanged (Engineering 4: G10 spent 299 s on 760 million dominance checks). Each stop's
        latest feasible ready time is computed once per block (`ArrivalProfile.latest_ready`)."""
        thr = self._alive_thr.get(members)
        if thr is None:
            thr = self._alive_thr[members] = {}
        lim = thr.get(w)
        if lim is None:
            lim = thr[w] = min(self.bounds[m].profile.latest_ready(w, deadlines[m]) for m in members)
        return t <= lim

    def _future(self, members: tuple[str, ...]) -> _Future:
        """Future-reach bitsets for a block (built once per block; group bits once per solve)."""
        fut = self._futures.get(members)
        if fut is not None:
            return fut
        ct = self.ct
        if self._sbit is None:
            # Bits for every group any member could visit (boarding, arrival and walk targets of
            # their viable connections, and the origin). Joint continuations test only the
            # groups of pairwise joint connections, so projection keeps exactly those, as before;
            # the wider numbering lets a history-specific split ban (Engineering 4.5) keep the
            # groups a solo leg would revisit without renumbering any label.
            every: set[int] = set().union(*(self.bounds[m].viable for m in self.ids))
            groups: set[int] = {ct.group_of[ct.stop_idx[st.stop_id]] for st in self.starts
                                if st.stop_id in ct.stop_idx}
            for pos in every:
                groups.add(ct.group_of[ct.frm[pos]])
                groups.add(ct.group_of[ct.to[pos]])
                if ct.drop[pos]:
                    groups.update(ct.group_of[w] for w, _, _ in ct.out_edges[ct.to[pos]])
            bit = {g: 1 << i for i, g in enumerate(sorted(groups))}
            self._sbit = [bit.get(g, 0) for g in ct.group_of]
        P: set[int] = set()
        for a, b in combinations(members, 2):
            P |= self.bounds[a].viable & self.bounds[b].viable
        fut = self._futures[members] = _Future(ct, P, self._sbit, keep=self._keep, full=not self.project_history)
        return fut

    def _member_lb(self, m: str, pos: int) -> int:
        """Earliest arrival for `m` from being aboard just after riding connection `pos` (it depends
        on nothing else, so it is cached across every block and sub-solve)."""
        best = self._lb.get((m, pos))
        if best is None:
            prof = self.bounds[m].profile
            best = prof.aboard_after(pos)
            if self.ct.drop[pos]:
                alight = prof.after_alighting(self.ct.to[pos], self.ct.arr[pos])
                if alight < best:
                    best = alight
            self._lb[(m, pos)] = best
        return best

    def _joint_positions(self, members: tuple[str, ...]) -> tuple[list[int], list[int]]:
        """The block's joint viable connections in scan order, with their departures."""
        jp = self._joint.get(members)
        if jp is None:
            pos = sorted(set.intersection(*(self.bounds[m].viable for m in members)))
            jp = self._joint[members] = (pos, [self.ct.dep[p] for p in pos])
        return jp

    # -- core recursion ------------------------------------------------------

    def _solve(self, members: tuple[str, ...], start: tuple, visited: int) -> list[_Outcome]:
        """Pareto outcomes for `members` travelling together from `start`.

        `start` is ("origin",) or ("split", pos) meaning the block is aboard the trip of
        connection `pos` having just arrived at its next call. `visited` is a group bitset.
        """
        fut = self._future(members)
        sbit = self._sbit
        keep = fut.default
        if start[0] == "split":
            visited &= fut.after.get(start[1], keep)  # only what this block could still revisit
        key = (members, start, visited)
        if self.use_memo and key in self._memo:
            return self._memo[key]
        self.stats["joint_scans"] += 1
        ct = self.ct
        deadlines = {m: self.bounds[m].deadline for m in members}
        joint_pos, joint_dep = self._joint_positions(members)

        stop_labels: dict[int, list[_StopLabel]] = {}
        aboard: dict[int, list[_AboardLabel]] = {}
        t_start = self.ready

        if start[0] == "origin":
            for st in self.starts:
                s = ct.stop_idx.get(st.stop_id)
                if s is not None:
                    if self._stop_alive(members, deadlines, s, st.time_sec):
                        _insert_stop(stop_labels.setdefault(s, []),
                                     _StopLabel(st.time_sec, 0, 0, sbit[s] & fut.reach_stop(s, st.time_sec),
                                                ("start", st)))
                    # Admissible access (review R1): a change edge before the first boarding
                    for w, m, wk in ct.out_edges[s]:
                        if w != s and self._stop_alive(members, deadlines, w, st.time_sec + m):
                            _insert_stop(stop_labels.setdefault(w, []),
                                         _StopLabel(st.time_sec + m, 0, 0,
                                                    (sbit[s] | sbit[w]) & fut.reach_stop(w, st.time_sec + m),
                                                    ("start_walk", st, w, m, wk)))
        else:
            pos0 = start[1]
            ti, ci = ct.trip[pos0], ct.call[pos0]
            v, a = ct.to[pos0], ct.arr[pos0]
            t_start = a
            positions = ct.trip_conn_pos[ti]
            if ci + 1 < len(positions):
                cum = self._cumulative(ti)
                _insert_aboard(aboard.setdefault(ti, []),
                               _AboardLabel(-cum[ci + 1], 1, visited & fut.next_on_trip(ti, ci + 1), ci + 1,
                                            ("split_stay", pos0)))
            for nti, k in ct.links.get((ti, ci + 1), ()):
                _insert_aboard(aboard.setdefault(nti, []),
                               _AboardLabel(-self._cumulative(nti)[k], 1, visited & fut.next_on_trip(nti, k), k,
                                            ("split_stay", pos0)))
            if ct.drop[pos0]:
                for w, m_, wk in ct.out_edges[v]:
                    if visited & sbit[w] and ct.group_of[w] != ct.group_of[v]:
                        continue
                    if not self._stop_alive(members, deadlines, w, a + m_):
                        continue
                    _insert_stop(stop_labels.setdefault(w, []),
                                 _StopLabel(a + m_, 0, 1, (visited | sbit[w]) & fut.reach_stop(w, a + m_),
                                            ("split_alight", pos0, w, m_, wk)))

        partitions = [p for p in _set_partitions(members) if len(p) >= 2]
        outcomes: list[_Outcome] = []
        if start[0] == "origin":
            # Subgroups may set off separately from the origin (A,B,C on one train, D alone),
            # each subgroup then solved as a group of its own.
            origin_arr = {m: min(self.bounds[m].profile.from_state(s) for s in self.starts) for m in members}
            for part in partitions:
                options: list[list[_Outcome]] = []
                for block in part:
                    if len(block) == 1:
                        options.append([_Outcome((origin_arr[block[0]],), 0, _Leaf(block[0], "origin"))])
                    else:
                        options.append(self._solve(block, ("origin",), 0))
                if any(not o for o in options):
                    continue
                for combo in product(*options):
                    by: dict[str, int] = {}
                    for block, o in zip(part, combo):
                        by.update(zip(block, o.arrivals))
                    outcomes.append(_Outcome(tuple(by[m] for m in members), sum(o.shared for o in combo),
                                             tuple(o.node for o in combo)))
        dep, arr_, frm, to, trip, call, pick, drop = (
            ct.dep, ct.arr, ct.frm, ct.to, ct.trip, ct.call, ct.pick, ct.drop
        )
        group_of = ct.group_of
        for jx in range(bisect_left(joint_dep, t_start), len(joint_pos)):
            pos = joint_pos[jx]
            if self.budget is not None:
                self.budget.tick(256)
            ti, ci, u, v, d, a = trip[pos], call[pos], frm[pos], to[pos], dep[pos], arr_[pos]
            bucket = aboard.get(ti)
            if pick[pos] and u in stop_labels:
                cum = self._cumulative(ti)
                for L in stop_labels[u]:
                    if L.ready <= d:
                        if bucket is None:
                            bucket = aboard[ti] = []
                        if _insert_aboard(bucket,
                                          _AboardLabel(L.shared - cum[ci], L.rides + 1, L.visited & fut.rc.get(pos, keep),
                                                       ci, ("board", L, ti))):
                            self.stats["labels"] += 1
            if not bucket:
                continue
            cum = self._cumulative(ti)

            gv, gu = ct.group_of[v], ct.group_of[u]
            sv, after_pos = sbit[v], fut.after.get(pos, keep)
            lbs = {m: self._member_lb(m, pos) for m in members}
            if any(lbs[m] > deadlines[m] for m in members):
                aboard[ti] = []
                continue

            survivors: list[_AboardLabel] = []
            leaves = {m: [_Outcome((lbs[m],), 0, _Leaf(m, "split", pos))] for m in members}
            # Walks after alighting here are the same for every label: test each once.
            alight_edges = [(w, m_, wk, sbit[w], fut.reach_stop(w, a + m_), group_of[w] != gv)
                            for w, m_, wk in ct.out_edges[v]
                            if self._stop_alive(members, deadlines, w, a + m_)] if drop[pos] else ()
            # Everyone leaving here arrives at `lbs` whichever label they ride with, so only the
            # first label with the most shared time can give that outcome a frontier place (any
            # other is dominated or an exact repeat the frontier drops). A label whose history
            # bans some member's split here cannot give it, so it is not counted.
            bans = [(m, self.banned[(m, pos)]) for m in members if (m, pos) in self.banned]
            best_solo = max((A.offset for A in bucket if A.board_call <= ci and (not A.visited & sv or gv == gu)
                             and not any(b == -1 or ((A.visited | sv) & after_pos) & b for _, b in bans)),
                            default=None)
            for A in bucket:
                if self.budget is not None:
                    self.budget.tick(1024)
                if A.board_call > ci:
                    survivors.append(A)
                    continue
                if A.visited & sv and gv != gu:
                    continue
                vis2 = (A.visited | sv) & after_pos
                A2 = A if vis2 == A.visited else _AboardLabel(A.offset, A.rides, vis2, A.board_call, A.bp)
                survivors.append(A2)
                shared_now = A2.offset + cum[ci + 1]
                self.stats["split_states"] += 1

                for part in partitions:
                    if len(part) == len(members):
                        if A2.offset != best_solo:
                            continue
                        best_solo = None
                    block_options: list[list[_Outcome]] = []
                    feasible = True
                    for block in part:
                        if len(block) == 1:
                            m = block[0]
                            ban = self.banned.get((m, pos))
                            if ban is not None and (ban == -1 or A2.visited & ban):
                                feasible = False  # this history would double back on m's onward leg
                                break
                            block_options.append(leaves[m])
                        else:
                            sub = self._solve(block, ("split", pos), A2.visited)
                            if not sub:
                                feasible = False
                                break
                            block_options.append(sub)
                    if not feasible:
                        continue
                    for combo in product(*block_options):
                        arrival_by: dict[str, int] = {}
                        shared = shared_now * len(members)
                        for block, o in zip(part, combo):
                            arrival_by.update(zip(block, o.arrivals))
                            shared += o.shared
                        arr_t = tuple(arrival_by[m] for m in members)
                        if all(arr_t[i] <= deadlines[m] for i, m in enumerate(members)):
                            outcomes.append(_Outcome(arr_t, shared,
                                                     _Group(members, A2, pos, tuple(o.node for o in combo))))

                for w, m_, wk, sw, reach, other_group in alight_edges:
                    if A2.visited & sw and other_group:
                        continue
                    _insert_stop(stop_labels.setdefault(w, []),
                                 _StopLabel(a + m_, shared_now, A2.rides, (A2.visited | sw) & reach,
                                            ("alight", A2, pos, w, m_, wk)))
                for nti, k in ct.links.get((ti, ci + 1), ()):
                    _insert_aboard(aboard.setdefault(nti, []),
                                   _AboardLabel(shared_now - self._cumulative(nti)[k], A2.rides,
                                                A2.visited & fut.next_on_trip(nti, k), k, ("inseat", A2, pos)))
            aboard[ti] = survivors

        result = _pareto(outcomes)
        if self.use_memo:
            self._memo[key] = result
        return result

    # -- reconstruction ---------------------------------------------------------

    def _prefix_steps(self, label: _AboardLabel, split_pos: int) -> list[JourneyStep]:
        """Joint steps from the block's start up to arriving after `split_pos`."""
        ct, graph = self.ct, self.index.graph
        steps: list[JourneyStep] = []
        A, end_pos = label, split_pos
        while True:
            tr = graph.trips[ct.trip_ids[ct.trip[end_pos]]]
            alight_call = ct.call[end_pos] + 1
            kind = A.bp[0]
            steps.insert(0, build_ride_leg(graph, tr, A.board_call, alight_call, kind == "inseat"))
            if kind == "inseat":
                _, A, end_pos = A.bp
                continue
            if kind == "split_stay":
                return steps
            L: _StopLabel = A.bp[1]
            while True:
                if L.bp[0] in ("start", "start_walk"):
                    st: ReadyAt = L.bp[1]
                    if L.bp[0] == "start_walk":
                        _, _, w, m_, wk = L.bp
                        steps.insert(0, TransferLeg("transfer", st.stop_id, ct.stop_ids[w], st.time_sec,
                                                    st.time_sec + m_, wk,
                                                    *_edge_meta(self.index, st.stop_id, ct.stop_ids[w])))
                    if st.walk_sec > 0:
                        steps.insert(0, TransferLeg("access", "ORIGIN", st.stop_id,
                                                    st.time_sec - st.walk_sec, st.time_sec,
                                                    st.walk_sec, st.walk_sec))
                    return steps
                if L.bp[0] == "split_alight":
                    _, p0, w, m_, wk = L.bp
                    v_id = ct.stop_ids[ct.to[p0]]
                    steps.insert(0, TransferLeg("transfer", v_id, ct.stop_ids[w], ct.arr[p0],
                                                ct.arr[p0] + m_, wk,
                                                *_edge_meta(self.index, v_id, ct.stop_ids[w])))
                    return steps
                _, A_prev, p_prev, w, m_, wk = L.bp
                v_id = ct.stop_ids[ct.to[p_prev]]
                steps.insert(0, TransferLeg("transfer", v_id, ct.stop_ids[w], ct.arr[p_prev],
                                            ct.arr[p_prev] + m_, wk,
                                            *_edge_meta(self.index, v_id, ct.stop_ids[w])))
                A, end_pos = A_prev, p_prev
                break

    def _leaf_suffix(self, member: str, kind: str, split_pos: int) -> IndividualJourney | None:
        key = (member, kind, split_pos)
        if key not in self._suffix_cache:
            self._suffix_cache[key] = self._compute_leaf_suffix(member, kind, split_pos)
        return self._suffix_cache[key]

    def _compute_leaf_suffix(self, member: str, kind: str, split_pos: int) -> IndividualJourney | None:
        ct = self.ct
        req = next(t for t in self.travellers if t.traveller_id == member)
        dest = {d.stop_id: d.walk_seconds for d in req.destinations}
        if kind == "origin":
            starts: list = list(self.starts)
            t0 = self.ready
        else:
            starts = self._split_starts(split_pos)
            t0 = ct.arr[split_pos]
        res = forward_earliest(self.index, member, starts, dest, t0, ready_time_sec=self.ready,
                               positions=self.bounds[member].viable_sorted)
        return res.journey

    def _journeys_from_node(self, node, prefix: list[JourneyStep], out: dict[str, list[JourneyStep]],
                            leaf_ends: dict[str, int]) -> None:
        if isinstance(node, tuple):
            for child in node:
                self._journeys_from_node(child, prefix, out, leaf_ends)
            return
        if isinstance(node, _Leaf):
            m = node.member
            suffix = self._leaf_suffix(m, node.kind, node.split_pos)
            if (suffix is not None and node.kind == "split" and self.forbid_backtracking
                    and m not in self._base_revisits and self._doubles_back(prefix + list(suffix.steps), m)):
                # The earliest onward leg returns through a station this member already passed on
                # this plan's prefix. Another leg arriving as early may not (review F10): use it.
                # Otherwise the split is unusable for histories like this one only; a legal but
                # later onward leg is kept as a separate candidate.
                alt = self._history_suffix(m, node.split_pos, prefix)
                if alt is not None and alt.arrival_sec == suffix.arrival_sec:
                    suffix = alt
                else:
                    key = (m, node.split_pos)
                    bits = self._ban_bits(node.split_pos, suffix)
                    self._failures[key] = -1 if bits == -1 or self._failures.get(key) == -1 else (
                        self._failures.get(key, 0) | bits)
                    if alt is not None:
                        self._leaf_alt[m] = prefix + list(alt.steps), alt.arrival_sec
            out[m] = prefix + (list(suffix.steps) if suffix else [])
            leaf_ends[m] = suffix.arrival_sec if suffix else INF
            self._leaf_pos[m] = node.split_pos if node.kind == "split" else -1
            return
        steps = prefix + self._prefix_steps(node.label, node.split_pos)
        for child in node.children:
            self._journeys_from_node(child, steps, out, leaf_ends)

    def _rebuild(self, o: _Outcome) -> tuple[dict[str, IndividualJourney], dict[str, int], dict[str, int]]:
        steps_by: dict[str, list[JourneyStep]] = {}
        ends: dict[str, int] = {}
        self._leaf_pos = {}
        self._leaf_alt = {}
        self._journeys_from_node(o.node, [], steps_by, ends)
        build = lambda m, steps, end: finalise_journey(  # noqa: E731
            m, self.ready, end, tuple(merge_same_trip_legs(steps, self.index.graph)))
        journeys = {m: build(m, steps_by[m], ends.get(m, INF)) for m in self.ids}
        if self._leaf_alt:
            self._replacements.append({m: (build(m, *self._leaf_alt[m]) if m in self._leaf_alt else j)
                                       for m, j in journeys.items()})
        return journeys, ends, dict(self._leaf_pos)

    def _doubles_back(self, steps: list[JourneyStep], m: str) -> bool:
        return revisits_station(self.index.graph, IndividualJourney(m, self.ready, self.ready, 0, tuple(steps)))

    def _step_groups(self, steps) -> list[int]:
        ct, g = self.ct, self.index.graph
        out: list[int] = []
        for s in steps:
            if isinstance(s, RideLeg):
                for a in s.atoms:
                    out += [ct.group_of[ct.stop_idx[a.from_stop_id]], ct.group_of[ct.stop_idx[a.to_stop_id]]]
            elif isinstance(s, TransferLeg) and s.to_stop_id in ct.stop_idx:
                out.append(ct.group_of[ct.stop_idx[s.to_stop_id]])
        return out

    def _history_suffix(self, m: str, split_pos: int, prefix: list[JourneyStep]) -> IndividualJourney | None:
        """Earliest onward leg from the split state that boards, rides through and arrives only at
        station groups this member's prefix has not visited (apart from the split station)."""
        ct = self.ct
        here = ct.group_of[ct.to[split_pos]]
        forbidden = set(self._step_groups(prefix)) - {here}
        if not forbidden:
            return None
        key = (m, split_pos, frozenset(forbidden))
        if key not in self._suffix_cache:
            grp, frm, to = ct.group_of, ct.frm, ct.to

            class Allowed:
                def __getitem__(self, pos: int) -> int:
                    return 0 if grp[frm[pos]] in forbidden or grp[to[pos]] in forbidden else 1

            req = next(t for t in self.travellers if t.traveller_id == m)
            dest = {d.stop_id: d.walk_seconds for d in req.destinations}
            res = forward_earliest(self.index, m, self._split_starts(split_pos), dest, ct.arr[split_pos],
                                   ready_time_sec=self.ready, mask=Allowed(),  # type: ignore[arg-type]
                                   positions=self.bounds[m].viable_sorted)
            j = res.journey
            if j is not None and (j.arrival_sec > self.bounds[m].deadline or self._doubles_back(prefix + list(j.steps), m)):
                j = None
            self._suffix_cache[key] = j
        return self._suffix_cache[key]

    def _ban_bits(self, split_pos: int, suffix: IndividualJourney) -> int:
        """Station-group bits a history must avoid for `suffix` not to double back (-1: it doubles
        back on its own, so every history is affected)."""
        if revisits_station(self.index.graph, suffix):
            return -1
        here = self.ct.group_of[self.ct.to[split_pos]]
        bits = 0
        bit_of = {self.ct.group_of[s]: b for s, b in enumerate(self._sbit or ()) if b}
        for g in set(self._step_groups(suffix.steps)) - {here}:
            if g not in bit_of:
                return -1  # a station no label can record: be conservative for every history
            bits |= bit_of[g]
        return bits

    def _split_starts(self, split_pos: int) -> list:
        ct = self.ct
        ti, ci = ct.trip[split_pos], ct.call[split_pos]
        starts: list = []
        if ci + 1 < len(ct.trip_conn_pos[ti]):
            starts.append(Aboard(ct.trip_ids[ti], ci + 1))
        starts.extend(Aboard(ct.trip_ids[n], k) for n, k in ct.links.get((ti, ci + 1), ()))
        if ct.drop[split_pos]:
            starts.append(Alighted(ct.stop_ids[ct.to[split_pos]], ct.arr[split_pos]))
        return starts

    # -- public -------------------------------------------------------------------

    def solve(self, max_plans: int | None = None) -> SplitTreeResult:
        t0 = time.perf_counter()
        baselines: dict[str, IndividualJourney] = {}
        for req in self.travellers:
            dest = {d.stop_id: d.walk_seconds for d in req.destinations}
            b = self.bounds.get(req.traveller_id) or traveller_bounds(
                self.index, req.traveller_id, self.starts, dest, self.ready, req.max_detour_sec)
            if b.baseline is None:
                return SplitTreeResult("unreachable_traveller", {}, [],
                                       {"unreachable": req.traveller_id})
            self.bounds[req.traveller_id] = b
            baselines[req.traveller_id] = b.baseline
        t_bounds = time.perf_counter()

        # The joint part of a plan never revisits a station, but a traveller's solo suffix
        # (an exact earliest arrival from the split point) can double back, e.g. riding past
        # London Bridge with a companion and returning to it. Filtering such plans afterwards
        # is not enough, because the honest alternative (leaving at London Bridge) may already
        # have been dominated and pruned. Reconstruction first looks for an onward leg arriving
        # as early that avoids this plan's own stations. Failing that, the split is banned for
        # histories containing the stations that leg would revisit, and only those (Engineering
        # 4.5, review F10: one prefix through Y must not remove another through Z). Labels keep
        # those stations in their visited sets from then on, so the ban can be tested exactly.
        graph = self.index.graph
        base_revisits = (set(self.revisit_exempt) if self.revisit_exempt is not None
                         else {m for m, j in baselines.items() if revisits_station(graph, j)})
        self._base_revisits = base_revisits
        iterations = 0
        while True:
            iterations += 1
            self._failures, self._replacements = {}, []
            outcomes = self._solve(self.ids, ("origin",), 0)
            rebuilt = [(o, *self._rebuild(o)) for o in outcomes]
            new_bans = {}
            for k, bits in self._failures.items():
                old = self.banned.get(k)
                merged = -1 if bits == -1 or old == -1 else (old or 0) | bits
                if merged != old:
                    new_bans[k] = merged
            if not self.forbid_backtracking or not new_bans or iterations >= 6:
                break
            self.banned.update(new_bans)
            self._keep = 0
            for b in self.banned.values():
                if b != -1:
                    self._keep |= b
            self._futures = {}  # masks now keep the banned groups
            # Banning only removes candidates, so a memoised frontier stays valid unless one
            # of its own outcomes uses a banned split somewhere in its plan tree.
            self._memo = {
                k: v for k, v in self._memo.items() if not any(_uses_split(o.node, set(new_bans)) for o in v)
            }
        t_search = time.perf_counter()

        plans: list[CollectivePlan] = []
        errors: list[str] = []
        seen: set[tuple] = set()
        if max_plans is not None and len(rebuilt) > max_plans:
            # Interleave orderings so truncation never drops all low-delay or all high-share plans
            orders = [
                sorted(rebuilt, key=lambda r: (sum(r[0].arrivals), -r[0].shared)),
                sorted(rebuilt, key=lambda r: (-r[0].shared, sum(r[0].arrivals))),
                sorted(rebuilt, key=lambda r: (max(r[0].arrivals), -r[0].shared)),
            ]
            picked: list = []
            for rank in range(len(rebuilt)):
                for order in orders:
                    if order[rank] not in picked:
                        picked.append(order[rank])
                if len(picked) >= max_plans:
                    break
            rebuilt = picked[:max_plans]
        candidates = [(o, journeys, ends) for o, journeys, ends, _ in rebuilt]
        candidates += [(None, js, {m: j.arrival_sec for m, j in js.items()}) for js in self._replacements]
        for o, journeys, ends in candidates:
            if o is not None:
                wrong = [f"{m}: profile arrival {o.arrivals[i]} != reconstructed {ends.get(m)}"
                         for i, m in enumerate(self.ids) if ends.get(m) != o.arrivals[i]]
                if wrong:
                    errors.extend(wrong)
                    continue  # never publish a plan the search and its reconstruction disagree on
            if self.forbid_backtracking and any(
                m not in base_revisits and revisits_station(graph, j) for m, j in journeys.items()
            ):
                continue  # only possible if the iteration cap was hit; never report it
            sig = tuple(
                tuple((s.trip_id, s.from_seq, s.to_seq) for s in journeys[m].steps if isinstance(s, RideLeg))
                for m in self.ids
            )
            if sig in seen:
                continue
            seen.add(sig)
            intervals, events = extract_shared_intervals_and_events(graph, journeys)
            plans.append(CollectivePlan(journeys=journeys, baselines=baselines,
                                        shared_intervals=intervals, events=events,
                                        source="split_tree"))
        diagnostics: dict[str, int | float | str] = {
            "search_mode": "exact_split_tree",
            "pareto_outcomes": len(outcomes),
            "backtrack_iterations": iterations,
            "banned_splits": len(self.banned),
            "banned_splits_every_history": sum(b == -1 for b in self.banned.values()),
            "replacement_plans": len(self._replacements),
            "bounds_ms": round((t_bounds - t0) * 1000, 1),
            "search_ms": round((t_search - t_bounds) * 1000, 1),
            **{f"viable_{m}": len(self.bounds[m].viable) for m in self.ids},
            **self.stats,
        }
        return SplitTreeResult("ok", baselines, plans, diagnostics, errors)


def _uses_split(node, splits: set[tuple[str, int]]) -> bool:
    if isinstance(node, tuple):
        return any(_uses_split(n, splits) for n in node)
    if isinstance(node, _Leaf):
        return (node.member, node.split_pos) in splits
    return any(_uses_split(n, splits) for n in node.children)


def merge_same_trip_legs(steps: list[JourneyStep], graph=None) -> list[JourneyStep]:
    """Join consecutive legs on the same dated trip (a split where this traveller stays seated).

    With `graph`, a leg that directly follows another trip through a published stay-aboard
    link (continuation, division or join) is marked as stay-seated, since prefix and suffix
    legs are built separately at a split.
    """
    out: list[JourneyStep] = []
    for s in steps:
        prev = out[-1] if out else None
        if (
            graph is not None
            and isinstance(s, RideLeg)
            and isinstance(prev, RideLeg)
            and prev.trip_id != s.trip_id
            and not s.in_seat_from_previous
            and any(l.to_trip_id == s.trip_id and l.to_seq == s.from_seq
                    for l in graph.in_seat_links.get((prev.trip_id, prev.to_seq), ()))
        ):
            s = replace(s, in_seat_from_previous=True)
        if (
            isinstance(s, RideLeg)
            and isinstance(prev, RideLeg)
            and prev.trip_id == s.trip_id
            and prev.to_seq == s.from_seq
        ):
            out[-1] = RideLeg(
                trip_id=prev.trip_id,
                physical_run_id=prev.physical_run_id,
                route_id=prev.route_id,
                line_name=prev.line_name,
                mode=prev.mode,
                operator=prev.operator,
                from_stop_id=prev.from_stop_id,
                to_stop_id=s.to_stop_id,
                from_seq=prev.from_seq,
                to_seq=s.to_seq,
                departure_sec=prev.departure_sec,
                arrival_sec=s.arrival_sec,
                atoms=prev.atoms + s.atoms,
                in_seat_from_previous=prev.in_seat_from_previous,
            )
        else:
            out.append(s)
    return out


def solve_split_tree(
    index: CompiledTimetableIndex,
    travellers: tuple[TravellerRequest, ...],
    max_plans: int | None = None,
    forbid_backtracking: bool = True,
) -> SplitTreeResult:
    return SplitTreeSolver(index, travellers, forbid_backtracking=forbid_backtracking).solve(max_plans=max_plans)
