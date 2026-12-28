"""Changing an agreed group journey (Engineering 4.5, P7; NAV-09, NAV-10).

An active plan is immutable and versioned: the plan, the requests and requirements it answered and
the timetable snapshot it was made on. A change starts from what happened (`StateDelta`: someone is
late, aboard a different vehicle, has left the group, joined it or changed destination) and ends
as a `Proposal`: the new plan, who it affects and why (a different connection, cost, company or
arrival) and whose approval it needs. Applying a proposal needs every affected person's approval
of that exact proposal (its content id), the same plan version and the same timetable generation;
a decline, a missing approval, an approval of another proposal or a stale version leaves the active
plan exactly as it was. Nothing changes an active journey without consent, and a missing response is
never consent.

Who is affected (Engineering 4.6, review C3): anyone whose dated actions from now on change, not only
their own vehicles; anyone whose dated shared movements with each named companion change (a set of
names missed an earlier split); and anyone named in a different join, split or handover. The trial
service keeps active-plan changes switched off (`unison.service`); this module is the reference for
when they are enabled.

Recomputation is joint and complete (the reference): partial reuse of earlier search evidence is a
later optimisation that must be shown to give the same answers first (plan P8). A person whose
position is uncertain is asked to confirm it; the proposal waits rather than guess (NAV-08).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import hashlib

from unison.models import (
    AccessStop,
    CollectivePlan,
    CollectiveResult,
    CompanionConstraint,
    IndividualJourney,
    OnboardState,
    RideLeg,
    TransferLeg,
    TravellerRequest,
    decision_fare,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


@dataclass(frozen=True)
class ActivePlan:
    version: int
    snapshot_version: str
    requests: tuple[TravellerRequest, ...]
    constraints: tuple[CompanionConstraint, ...]
    plan: CollectivePlan


@dataclass(frozen=True)
class StateDelta:
    at_sec: int  # when the change is reported: the new request moment
    positions: dict[str, OnboardState | AccessStop] = field(default_factory=dict)  # where someone now is
    withdrawn: tuple[str, ...] = ()
    added: tuple[TravellerRequest, ...] = ()
    destinations: dict[str, tuple[AccessStop, ...]] = field(default_factory=dict)
    uncertain: tuple[str, ...] = ()  # people whose position is not known reliably


@dataclass(frozen=True)
class Proposal:
    base_version: int
    snapshot_version: str
    status: str  # proposed | needs_confirmation | no_change | unavailable
    plan: CollectivePlan | None
    result: CollectiveResult | None
    affected: dict[str, tuple[str, ...]]  # person -> what changes for them
    pending: frozenset[str]  # whose approval is needed
    requests: tuple[TravellerRequest, ...] = ()
    constraints: tuple[CompanionConstraint, ...] = ()
    message: str = ""
    proposal_id: str = ""  # content id: an approval names it (review C3)
    generation: str = ""  # the timetable generation the proposal was computed on
    fallback: dict = field(default_factory=dict)  # each person's separate journey: manual recovery


def position_at(j: IndividualJourney, t: int) -> OnboardState | AccessStop | None:
    """Where the plan puts a traveller at clock `t`: aboard (named by the next call), at the last
    stop reached, or None before they set off (their origin stands) and once they have arrived."""
    rides = [s for s in j.steps if isinstance(s, RideLeg)]
    if t >= j.arrival_sec or not rides or t < rides[0].departure_sec:
        return None
    stop = None
    for s in j.steps:
        if isinstance(s, RideLeg):
            if s.departure_sec <= t < s.arrival_sec:
                return OnboardState(s.trip_id, next(a.to_seq for a in s.atoms if a.arrival_sec > t))
            if t >= s.arrival_sec:
                stop = s.to_stop_id
        elif isinstance(s, TransferLeg) and s.kind in ("transfer", "walk", "escort") and t >= s.end_sec:
            stop = s.to_stop_id
    return AccessStop(stop) if stop else None


def _requests_now(active: ActivePlan, delta: StateDelta) -> tuple[list[TravellerRequest], list[str]]:
    out, done = [], []
    for r in active.requests:
        t = r.traveller_id
        if t in delta.withdrawn:
            continue
        where = delta.positions.get(t) or position_at(active.plan.journeys[t], delta.at_sec)
        dest = delta.destinations.get(t, r.destinations)
        if where is None and delta.at_sec >= active.plan.journeys[t].arrival_sec and t not in delta.positions:
            done.append(t)  # already arrived: not part of what is replanned
            continue
        if isinstance(where, OnboardState):
            out.append(replace(r, origins=(), onboard=where, ready_time_sec=delta.at_sec, destinations=dest))
        elif isinstance(where, AccessStop):
            out.append(replace(r, origins=(where,), onboard=None, ready_time_sec=delta.at_sec, destinations=dest))
        else:  # not yet left: same origins, ready no earlier than now
            out.append(replace(r, ready_time_sec=max(r.ready_time_sec, delta.at_sec), destinations=dest))
    out.extend(delta.added)
    return out, done


def _future(j: IndividualJourney, t: int) -> tuple:
    """Every dated action from `t` on: rides with their calls and clocks, and every walk, change and
    duty on foot with its places and clocks (review C3: rides alone missed changed walks)."""
    out = []
    for s in j.steps:
        if isinstance(s, RideLeg) and s.arrival_sec > t:
            out.append(("ride", s.trip_id, s.from_seq, s.to_seq, s.departure_sec, s.arrival_sec, s.in_seat_from_previous))
        elif isinstance(s, TransferLeg) and s.end_sec > t:
            out.append((s.kind, s.from_stop_id, s.to_stop_id, s.start_sec, s.end_sec))
    return tuple(out)


def _company(plan: CollectivePlan, who: str, t: int) -> dict[str, frozenset]:
    """For each companion, the dated movements both ride from `t` on. A set of names misses an
    earlier split (review C3: A still rode with B, but ten minutes less)."""
    mine = {(a.trip_id, a.from_seq): a.departure_sec for a in plan.journeys[who].ride_atoms if a.arrival_sec > t}
    out = {}
    for u, j in plan.journeys.items():
        if u != who:
            both = frozenset((k, mine[k]) for k in {(a.trip_id, a.from_seq) for a in j.ride_atoms} if k in mine)
            if both:
                out[u] = both
    return out


def _coordination(plan: CollectivePlan, who: str, t: int) -> frozenset:
    """The joins, splits and handovers naming this person from `t` on, with stop, clock, vehicle and roles."""
    return frozenset((e.kind, e.stop_id, e.time_sec, e.physical_run_id, tuple(sorted(e.staying_aboard)),
                      tuple(sorted(e.joining_or_alighting)))
                     for e in plan.events if e.time_sec >= t and (who in e.staying_aboard or who in e.joining_or_alighting))


def _proposal_id(base_version: int, snapshot: str, plan: CollectivePlan, requests: tuple,
                 constraints: tuple = ()) -> str:
    """The content an approval names. The requirements are part of it: the same journeys with a dropped
    requirement are a different proposal (Engineering 4.6 review, S8)."""
    h = hashlib.sha256(repr((base_version, snapshot, sorted((t, _future(j, -1)) for t, j in plan.journeys.items()),
                             sorted(r.traveller_id for r in requests), sorted(map(repr, constraints)))).encode())
    return h.hexdigest()[:16]


def propose_change(index: CompiledTimetableIndex, active: ActivePlan, delta: StateDelta,
                   snapshot_version: str | None = None, **planner_kw) -> Proposal:
    """A proposal answering `delta`, never applied here (see `apply_proposal`)."""
    if snapshot_version is not None and snapshot_version != active.snapshot_version:
        return Proposal(active.version, active.snapshot_version, "unavailable", None, None, {}, frozenset(),
                        message="The timetable has changed since this plan was made; plan again from scratch.")
    if delta.uncertain:
        return Proposal(active.version, active.snapshot_version, "needs_confirmation", None, None,
                        {t: ("position unknown",) for t in delta.uncertain}, frozenset(delta.uncertain),
                        message="Confirm where " + ", ".join(delta.uncertain) + " is before anything changes.")
    requests, arrived = _requests_now(active, delta)
    ids = {r.traveller_id for r in requests}
    constraints = tuple(c for c in active.constraints if set(c.traveller_ids) <= ids)
    dropped = [c for c in active.constraints if not set(c.traveller_ids) <= ids]
    res = plan_collective_journey(index, tuple(requests), constraints, **planner_kw)
    new = res.recommended_by_category.get("Balanced")
    if res.status not in ("ok", "no_worthwhile_shared_route") or (new is None and not res.fallback_separate):
        return Proposal(active.version, active.snapshot_version, "unavailable", None, res, {}, frozenset(),
                        tuple(requests), constraints,
                        message=f"No new plan: {res.status}. The current plan stays as it is; travel on as planned "
                                "or plan again manually.")
    if new is None:  # separate journeys are what is left: a proposal to travel separately
        new = CollectivePlan(journeys=dict(res.fallback_separate), baselines=dict(res.baselines),
                             shared_intervals=(), events=(), source="separate")
    old = active.plan
    affected: dict[str, tuple[str, ...]] = {}
    at = delta.at_sec
    for t in sorted(set(old.journeys) | set(new.journeys)):
        if t in arrived:
            continue
        why = []
        if t not in new.journeys:
            why.append("left the group")
        elif t not in old.journeys:
            why.append("joins the group")
        else:
            a, b = old.journeys[t], new.journeys[t]
            if _future(a, at) != _future(b, at):
                why.append("different connection")
            if a.arrival_sec != b.arrival_sec:
                why.append(f"arrives {b.arrival_sec - a.arrival_sec:+d} s")
            if decision_fare(a.fare) != decision_fare(b.fare):
                why.append("different fare")
            was, now = _company(old, t, at), _company(new, t, at)
            changed = sorted(u for u in set(was) | set(now) if was.get(u) != now.get(u))
            if changed:
                why.append("different company with " + ", ".join(changed))
            if _coordination(old, t, at) != _coordination(new, t, at):
                why.append("different meeting or parting")
        if why:
            affected[t] = tuple(why)
    for c in dropped:
        for t in c.traveller_ids:
            if t in ids:
                affected[t] = affected.get(t, ()) + (f"companion requirement with {', '.join(c.traveller_ids)} "
                                                     "no longer applies",)
    if not affected:
        return Proposal(active.version, active.snapshot_version, "no_change", None, res, {}, frozenset(),
                        tuple(requests), constraints, message="Nothing needs to change.")
    pending = frozenset(t for t in affected if t in ids)
    pid = _proposal_id(active.version, active.snapshot_version, new, tuple(requests), constraints)
    return Proposal(active.version, active.snapshot_version, "proposed", new, res, affected, pending,
                    tuple(requests), constraints,
                    message="Proposed change for " + ", ".join(sorted(affected)) + "; each needs to accept.",
                    proposal_id=pid, generation=index.graph.graph_version, fallback=dict(res.fallback_separate))


def apply_proposal(active: ActivePlan, proposal: Proposal, approvals: dict[str, str | bool],
                   generation: str | None = None) -> tuple[ActivePlan, str]:
    """The active plan after the decision: changed only when the proposal was made from this very
    version and timetable generation and everyone it affects accepted this exact proposal (the value
    is the proposal id they saw; False declines). Otherwise the same plan and the reason; each person
    keeps their separate journey (`proposal.fallback`) for manual recovery."""
    if proposal.status != "proposed" or proposal.plan is None:
        return active, "nothing to apply"
    if proposal.base_version != active.version or proposal.snapshot_version != active.snapshot_version:
        return active, "stale: the plan changed after this proposal was made"
    if generation is not None and generation != proposal.generation:
        return active, "stale: the timetable changed after this proposal was made"
    declined = sorted(t for t in proposal.pending if approvals.get(t) is False)
    if declined:
        return active, "declined by " + ", ".join(declined)
    waiting = sorted(t for t in proposal.pending if approvals.get(t) != proposal.proposal_id)
    if waiting:
        return active, "awaiting " + ", ".join(waiting)
    return ActivePlan(active.version + 1, active.snapshot_version, proposal.requests, proposal.constraints,
                      proposal.plan), "applied"
