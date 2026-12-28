"""Margins and fixed-plan stress tests (Engineering 4.5, P7; research 14, "Reliability and decision
evidence").

Everything here is derived from replay (`validation.replay_journey`): no margin is trusted from
the plan. For each boarding a person makes there is the dated departure, when they are ready to
board (after the change's effective minimum, or after their own access walk), when their walk ends,
the spare time and what the minimum rests on. A first boarding's margin depends on when the person
actually sets off, so it is reported as "own timing", apart from timetable margins.

`stress` replays a fixed plan with stated seconds added to every change (and, separately, to
every access) and reports, per person, the first boarding that would no longer be made, a
recovery journey from that point (the earliest onward journey, exact on the timetable) with its
delay, and whose company is lost. These are deterministic what-ifs, not probabilities: no
missed-connection rate is claimed without field observations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from unison.models import CollectivePlan, IndividualJourney, RideLeg, TravellerRequest
from unison.routing.exact import INF, ReadyAt, finalise_journey, forward_earliest
from unison.routing.individual import CompiledTimetableIndex
from unison.validation import replay_journey


@dataclass(frozen=True)
class Margin:
    traveller_id: str
    step: int
    kind: str  # first | change | stay | aboard
    trip_id: str
    seq: int
    stop_id: str
    departure_sec: int
    ready_sec: int | None
    walk_ends_sec: int | None
    spare_sec: int | None
    evidence: str  # published | verified | assumed | estimated | uncertain | own timing | in seat | aboard
    joins: tuple[str, ...] = ()  # companions already aboard this departure whom this boarding joins


def margins(index: CompiledTimetableIndex, plan: CollectivePlan,
            requests: dict[str, TravellerRequest]) -> dict[str, list[Margin]]:
    """Every boarding's margin, per person, with the companions it joins. A join is attributed by
    person, step and dated departure (trip and call), never by stop alone, so a repeated stop or
    a second visit to it cannot be confused with the boarding that makes the join."""
    g = index.graph
    out: dict[str, list[Margin]] = {}
    reps = {t: replay_journey(g, requests[t], j, None, index.default_same_stop_transfer_sec)
            for t, j in plan.journeys.items()}
    riders: dict[tuple[str, int], set[str]] = {}
    for t, r in reps.items():
        for trip, seq, _, _ in r.movements:
            riders.setdefault((trip, seq), set()).add(t)
    for t, r in reps.items():
        rows = []
        for step, kind, trip, seq, stop, dep, ready, walk, spare, evidence in r.boardings:
            joined = ()
            if kind in ("first", "change"):
                already = riders.get((trip, seq), set()) - {t}
                prior = {u for u in already if any(m[0] == trip and m[1] < seq for m in reps[u].movements)
                         or (trip, seq) in {(b[2], b[3]) for b in reps[u].boardings if b[1] in ("stay", "aboard")}}
                joined = tuple(sorted(prior))
            rows.append(Margin(t, step, kind, trip, seq, stop, dep, ready, walk, spare, evidence, joined))
        out[t] = rows
    return out


@dataclass
class StressOutcome:
    traveller_id: str
    survives: bool
    failed: Margin | None = None
    recovery: IndividualJourney | None = None
    delay_sec: int | None = None  # recovery arrival minus planned arrival (None: no recovery found)
    lost_company: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)


def stress(index: CompiledTimetableIndex, plan: CollectivePlan, requests: dict[str, TravellerRequest],
           added_sec: int, scope: tuple[str, ...] = ("change",), horizon_sec: int = 7200) -> dict[str, StressOutcome]:
    """Add `added_sec` to every boarding of the kinds in `scope` ("change": the effective minimum
    of each change; "first": the person's access) and report what happens to each person, holding
    everyone else to the plan. A margin equal to the shock survives."""
    m = margins(index, plan, requests)
    g = index.graph
    out: dict[str, StressOutcome] = {}
    movements = {t: {(a.trip_id, a.from_seq) for a in j.ride_atoms} for t, j in plan.journeys.items()}
    for t, j in plan.journeys.items():
        fail = next((x for x in m[t] if x.kind in scope and x.spare_sec is not None and x.spare_sec < added_sec),
                    None)
        if fail is None:
            out[t] = StressOutcome(t, True)
            continue
        req = requests[t]
        dest = {d.stop_id: d.walk_seconds for d in req.destinations}
        late = fail.ready_sec + added_sec
        res = forward_earliest(index, t, [ReadyAt(fail.stop_id, late, 0, "late")], dest, late,
                               ready_time_sec=req.ready_time_sec, scan_until_sec=late + horizon_sec)
        steps_before = j.steps[:fail.step]
        recovery = None
        delay = None
        if res.journey is not None and res.arrival_sec < INF:
            tail = tuple(s for s in res.journey.steps if not (getattr(s, "kind", "") == "access"))
            recovery = finalise_journey(t, req.ready_time_sec, res.arrival_sec, tuple(steps_before) + tail)
            delay = res.arrival_sec - j.arrival_sec
        after = {(a.trip_id, a.from_seq) for s in j.steps[fail.step:] if isinstance(s, RideLeg) for a in s.atoms}
        kept = {(a.trip_id, a.from_seq) for a in recovery.ride_atoms} if recovery is not None else set()
        lost = tuple(sorted(u for u in plan.journeys if u != t and (after & movements[u]) - kept))
        notes = [f"misses {fail.trip_id} at {fail.stop_id} ({fail.spare_sec}s spare, {fail.evidence} time)"]
        if recovery is None:
            notes.append("no onward journey found within the horizon")
        out[t] = StressOutcome(t, False, fail, recovery, delay, lost, notes)
    return out


@dataclass(frozen=True)
class MissConsequence:
    traveller_id: str
    stop_id: str
    departure_sec: int  # the planned departure being missed
    spare_sec: int | None  # spare at this change under the graph's minimum
    evidence: str
    next_arrival_sec: int | None  # earliest arrival if this departure is missed (None: none in the horizon)
    delay_sec: int | None  # next_arrival_sec minus the planned arrival
    lost_company: tuple[str, ...]  # companions on the missed vehicle
    # False when the scan ran past the timetable's window or stopped early: a later service may exist
    # that this snapshot does not hold, so no arrival (or a late one) proves nothing (review S5).
    exact: bool = True


def if_missed(index: CompiledTimetableIndex, plan: CollectivePlan, requests: dict[str, TravellerRequest],
              horizon_sec: int = 7200, max_scans: int = 60,
              out_of_time: Callable[[], bool] = lambda: False) -> dict[str, list[MissConsequence]]:
    """For every change in a plan, what missing that departure would cost, exactly: the earliest
    arrival from the boarding stop once the vehicle has gone (the next service, or another route),
    and whose company is lost (Engineering 4.6). A fact about the timetable, not a probability. At
    most `max_scans` scans, and none once `out_of_time()`; beyond that a change is reported without a
    consequence (None, not exact). Departures after the graph's window are not loaded, so only an
    arrival inside the window, or a scan that ends inside it, is exact."""
    window_end = index.graph.time_window_sec[1] if index.graph.time_window_sec else None
    m = margins(index, plan, requests)
    riders: dict[tuple[str, int], set[str]] = {}
    for t, j in plan.journeys.items():
        for a in j.ride_atoms:
            riders.setdefault((a.trip_id, a.from_seq), set()).add(t)
    out: dict[str, list[MissConsequence]] = {}
    scans = 0
    for t, rows in m.items():
        req, j = requests[t], plan.journeys[t]
        dest = {d.stop_id: d.walk_seconds for d in req.destinations}
        items = []
        for x in rows:
            if x.kind != "change":
                continue
            arrival, exact = None, False
            if scans < max_scans and not out_of_time():
                scans += 1
                ready = x.departure_sec + 1
                res = forward_earliest(index, t, [ReadyAt(x.stop_id, ready, 0, "missed")], dest, ready,
                                       ready_time_sec=req.ready_time_sec, cutoff_sec=ready + horizon_sec,
                                       reconstruct=False)  # a cutoff, so the scan ends at the arrival
                arrival = None if res.arrival_sec >= INF else res.arrival_sec
                exact = window_end is None or (ready + horizon_sec if arrival is None else arrival) <= window_end
            lost = tuple(sorted(riders.get((x.trip_id, x.seq), set()) - {t}))
            items.append(MissConsequence(t, x.stop_id, x.departure_sec, x.spare_sec, x.evidence, arrival,
                                         None if arrival is None else arrival - j.arrival_sec, lost, exact))
        out[t] = items
    return out
