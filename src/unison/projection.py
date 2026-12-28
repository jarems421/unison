"""What a consumer application receives (Engineering 4.5, P10): plain, JSON-serialisable views.

Three views of one `CollectiveResult`:

* `organiser_view`: the planning person's view in guest planning (UX-02): every category and
  traveller as entered, coverage and limits, and the separate fallback.
* `traveller_view`: one person's own instructions, in order: where to be and by when, which
  vehicle to board, who is already aboard or joins, where to stay seated and where to get off, with
  whom, every change with its spare time and the evidence for it, delivery walks, the arrival, the
  price status (a missing price stays missing) and their separate fallback journey. Companions
  appear only where the person meets them on a shared vehicle (a public stop and clock); another
  person's origin, access walk and destination never appear.
* `fallback_view`: separate journeys only, labelled as not a group plan.

Views are built from the plan's replay-checked journeys, events and comparisons (the final gate
has passed every plan a result returns), so the prose fields are renderings of checked facts.
"""

from __future__ import annotations

from unison.models import (
    CollectivePlan,
    CollectiveResult,
    CompanionConstraint,
    IndividualJourney,
    RideLeg,
    TransferLeg,
    decision_fare,
    format_clock_hhmm,
)

SCHEMA = "unison-result/1"


def _clock(t: int | None) -> str | None:
    return None if t is None else format_clock_hhmm(t)


def _price(j: IndividualJourney, comparison) -> dict:
    fare = j.fare
    known = decision_fare(fare)
    out = {"pence": known, "shown_pence": fare.amount_pence if fare else None,
           "status": "decision-grade" if known is not None else ("estimate" if fare and fare.amount_pence is not None
                                                                 else "unknown"),
           "basis": fare.tariff_basis if fare else "not priced", "notes": list(fare.notes) if fare else []}
    if comparison is not None:
        out["saving_pence"] = comparison.saving_pence
        if comparison.saving_pence is None:
            out["saving_withheld_because"] = (
                "a tied separate journey has no decision-grade price" if comparison.baseline_ties_unpriced
                else "a price on either side is not decision-grade")
    return out


JOINING = ("join", "couple")
LEAVING = ("split", "divide", "handover")


def _rendered_actions(plan: CollectivePlan, who: str) -> tuple[list[dict], list]:
    """The person's dated actions and any coordination event about them that no action shows.

    Events are matched to the person's rides by vehicle, stop and clock, at a ride's first and last
    call as well as between them (review C4: a stay-aboard boundary lost both the split and the
    join). Companions are named only on shared vehicles."""
    j = plan.journeys[who]
    events = [e for e in plan.events if who in e.staying_aboard or who in e.joining_or_alighting]
    shown: set[int] = set()
    out: list[dict] = []
    steps = j.steps

    def at(s: RideLeg, kinds: tuple, stop: str, clock: int) -> list[tuple[int, object]]:
        return [(k, e) for k, e in enumerate(events) if k not in shown and e.kind in kinds
                and e.physical_run_id == s.trip_id and e.stop_id == stop and e.time_sec == clock]

    for i, s in enumerate(steps):
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        if isinstance(s, RideLeg):
            starts = at(s, JOINING, s.from_stop_id, s.departure_sec)
            if s.in_seat_from_previous or (j.started_aboard and not out):
                act = ({"action": "stay_seated", "vehicle": s.trip_id, "line": s.line_name, "at": s.from_stop_id,
                        "time": _clock(s.departure_sec)} if s.in_seat_from_previous else
                       {"action": "already_aboard", "vehicle": s.trip_id, "line": s.line_name})
                joined = sorted({u for _, e in starts if who in e.staying_aboard for u in e.joining_or_alighting})
                if joined:
                    act["companions_join_here"] = joined
            else:
                act = {"action": "board", "vehicle": s.trip_id, "line": s.line_name, "mode": s.mode,
                       "at": s.from_stop_id, "time": _clock(s.departure_sec)}
                aboard = sorted({u for _, e in starts if who in e.joining_or_alighting for u in e.staying_aboard})
                also = sorted({u for _, e in starts for u in e.joining_or_alighting} - {who})
                if aboard:
                    act["joining"] = aboard
                if also:
                    act["boarding_with"] = also
            shown.update(k for k, _ in starts)
            out.append(act)
            # between the first and last call: companions joining or leaving while this person stays
            for k, e in enumerate(events):
                if k in shown or e.physical_run_id != s.trip_id or not s.departure_sec <= e.time_sec <= s.arrival_sec:
                    continue
                boundary = (e.stop_id, e.time_sec) in ((s.from_stop_id, s.departure_sec), (s.to_stop_id, s.arrival_sec))
                if boundary or who not in e.staying_aboard:
                    continue
                if e.kind in JOINING:
                    out.append({"action": "companions_join", "who": sorted(e.joining_or_alighting), "at": e.stop_id,
                                "time": _clock(e.time_sec)})
                else:
                    out.append({"action": "stay_aboard", "at": e.stop_id, "time": _clock(e.time_sec),
                                "leaving": sorted(e.joining_or_alighting)})
                shown.add(k)
            ends = at(s, LEAVING, s.to_stop_id, s.arrival_sec)
            through = isinstance(nxt, RideLeg) and nxt.in_seat_from_previous
            if through:
                leaving = sorted({u for _, e in ends if who in e.staying_aboard for u in e.joining_or_alighting})
                if leaving:
                    out.append({"action": "stay_aboard", "at": s.to_stop_id, "time": _clock(s.arrival_sec),
                                "leaving": leaving})
                shown.update(k for k, e in ends if who in e.staying_aboard)
            else:
                mine = [(k, e) for k, e in ends if who in e.joining_or_alighting]
                act = {"action": "get_off", "vehicle": s.trip_id, "at": s.to_stop_id, "time": _clock(s.arrival_sec)}
                leaving_with = sorted({u for _, e in mine for u in e.joining_or_alighting} - {who})
                staying = sorted({u for _, e in mine if e.kind == "split" for u in e.staying_aboard})
                if leaving_with:
                    act["with"] = leaving_with
                if staying:
                    act["staying_aboard"] = staying
                shown.update(k for k, _ in mine)
                out.append(act)
        elif isinstance(s, TransferLeg):
            if s.kind == "access":
                out.append({"action": "walk_to_stop", "to": s.to_stop_id, "leave_by": _clock(s.start_sec),
                            "walk_sec": s.walk_seconds})
            elif s.kind == "escort":
                out.append({"action": "accompany_to_door_and_return", "from": s.from_stop_id,
                            "back_by": _clock(s.end_sec), "walk_sec": s.walk_seconds})
            elif s.kind == "egress":
                out.append({"action": "walk_to_destination", "from": s.from_stop_id, "walk_sec": s.walk_seconds})
            else:
                # minimum_sec: what the plan allows (for slower walkers under the trial policy);
                # typical_sec: the time for a typical walker (Engineering 4.6, interchange reliability)
                out.append({"action": "change" if s.kind == "transfer" else "walk", "from": s.from_stop_id,
                            "to": s.to_stop_id, "walk_sec": s.walk_seconds, "minimum_sec": s.min_required_seconds,
                            "typical_sec": s.typical_seconds if s.typical_seconds is not None else s.min_required_seconds,
                            "evidence": s.certainty, "provenance": s.provenance})
    out.append({"action": "arrive", "time": _clock(j.arrival_sec)})
    return out, [e for k, e in enumerate(events) if k not in shown]


def _rides(plan: CollectivePlan, who: str) -> list[dict]:
    """Each vehicle this person rides, with the company they have on it, for drawing a journey.

    `with` lists runs of consecutive movements with the same companions aboard (movement identity is
    `(trip_id, from_seq)`, as in SHARING_DEFINITION); movements ridden alone are left out. The moving
    time in these runs is the plan's `shared_minutes` (tests/test_rides_view.py)."""
    aboard: dict[tuple[str, int], set[str]] = {}
    for t, j in plan.journeys.items():
        for a in j.ride_atoms:
            aboard.setdefault((a.trip_id, a.from_seq), set()).add(t)
    counted = {(a.trip_id, a.from_seq): a for a in plan.journeys[who].ride_atoms}  # clipped to the request
    out = []
    for s in plan.journeys[who].steps:
        if not isinstance(s, RideLeg):
            continue
        company: list[dict] = []
        for a in s.atoms:
            now = counted.get((a.trip_id, a.from_seq))
            others = sorted(aboard.get((a.trip_id, a.from_seq), set()) - {who}) if now else []
            if not others:
                continue
            if company and company[-1]["who"] == others and company[-1]["to_seq"] == a.from_seq:
                company[-1]["to_seq"] = a.to_seq
                company[-1]["moving_sec"] += now.duration_sec
            else:
                company.append({"who": others, "from_seq": a.from_seq, "to_seq": a.to_seq,
                                "moving_sec": now.duration_sec})
        out.append({"vehicle": s.trip_id, "line": s.line_name, "mode": s.mode, "from": s.from_stop_id,
                    "to": s.to_stop_id, "from_seq": s.from_seq, "to_seq": s.to_seq, "depart_sec": s.departure_sec,
                    "arrive_sec": s.arrival_sec, "stay_seated": s.in_seat_from_previous, "with": company})
    return out


def _person_plan(plan: CollectivePlan, who: str, actions: list[dict]) -> dict:
    """One person's part of a plan, the same in their own view and the organiser's."""
    j, comp = plan.journeys[who], plan.comparison.get(who)
    return {
        "leave_by": _clock(j.leave_origin_sec), "arrive": _clock(j.arrival_sec),
        "leave_by_sec": j.leave_origin_sec, "arrive_sec": j.arrival_sec,
        "extra_minutes": round(comp.extra_time_sec / 60, 1) if comp else None,
        "actions": actions, "rides": _rides(plan, who), "price": _price(j, comp),
        "companions": list(comp.companions) if comp else [],
        "shared_minutes": round(comp.shared_moving_sec / 60, 1) if comp else None,
        "changes": [{"spare_sec": c[0], "at": c[1], "evidence": c[2]} for c in (comp.connections if comp else ())],
        "fragile_changes": [{"spare_sec": c[0], "at": c[1], "evidence": c[2]}
                            for c in (comp.fragile_connections if comp else ())],
    }


def _actions(plan: CollectivePlan, who: str) -> list[dict]:
    return _rendered_actions(plan, who)[0]


def unrendered_events(plan: CollectivePlan) -> dict[str, list]:
    """For each person, the coordination events about them that their actions do not show. A view
    with any is suppressed (review C4): an instruction that cannot be shown is not offered."""
    out = {}
    for t in plan.journeys:
        missing = _rendered_actions(plan, t)[1]
        if missing:
            out[t] = missing
    return out


def _requirements(constraints: tuple[CompanionConstraint, ...], who: str | None = None) -> list[dict]:
    return [{"travellers": sorted(c.traveller_ids), "with": sorted(set(c.traveller_ids) - {who}) if who else None,
             "mode": c.mode, "measure": c.measure, "min_shared_sec": c.min_shared_sec,
             "recipient": c.escorted_traveller_id, "extra_allowance_sec": c.extra_allowance_sec}
            for c in constraints if who is None or who in c.traveller_ids]


def _search(result: CollectiveResult) -> dict:
    """What was searched and what the result may be taken to prove."""
    cov = result.coverage
    return {"search": cov.get("search"), "complete": bool(cov.get("complete")),
            "proof_eligible": bool(cov.get("proof_eligible")), "limits": list(cov.get("limits", []))}


# What each status means for a consumer (review C4: distinct responses, nothing inferred).
STATUS_MEANING = {
    "ok": "plans found; see the search scope for how complete the search was",
    "no_worthwhile_shared_route": "sharing was found but none is worth it under the stated policy; separate journeys",
    "constraint_conflict_proven": "a companion requirement is impossible on this timetable (proven)",
    "no_plan_found": "no plan meeting the requirements was found; one may exist (not proven)",
    "unreachable_traveller": "someone cannot reach their destination within the horizon",
    "unsupported_request": "the request cannot be planned as stated; nothing was searched",
    "search_error": "an internal result failed independent checking; nothing is offered",
    "search_incomplete": "the search stopped before finishing; nothing is claimed",
}


def _separate(result: CollectiveResult, who: str, j: IndividualJourney) -> dict:
    binding = [c for c in result.constraints if who in c.traveller_ids]
    alone = CollectivePlan({who: j}, {who: j}, (), ())
    view = {"actions": _actions(alone, who), "arrive": _clock(j.arrival_sec), "rides": _rides(alone, who),
            "leave_by": _clock(j.leave_origin_sec), "leave_by_sec": j.leave_origin_sec, "arrive_sec": j.arrival_sec,
            "price": _price(j, None)}
    if binding:
        # Never an itinerary to follow under a requirement: only a proposal the group must agree to.
        view.update({"label": "travel separately: only if everyone named agrees to drop the requirement",
                     "activatable": False,
                     "requires_agreement_from": sorted({u for c in binding for u in c.traveller_ids})})
    else:
        view.update({"label": "travel separately (not the group plan)", "activatable": True})
    return view


def traveller_view(result: CollectiveResult, who: str, category: str = "Balanced") -> dict:
    """One person's view, bound to the request the result answers (requirements come from it)."""
    plan = result.recommended_by_category.get(category)
    fallback = result.fallback_separate.get(who)
    view: dict = {"schema": SCHEMA, "traveller": who, "status": result.status,
                  "status_meaning": STATUS_MEANING.get(result.status, ""), "category": None,
                  "graph_version": result.graph_version, "service_date": result.service_date,
                  "search": _search(result), "coverage_limits": list(result.coverage.get("limits", [])),
                  "requirements": _requirements(result.constraints, who),
                  "changes_need_approval_from": sorted({u for c in result.constraints if who in c.traveller_ids
                                                        for u in c.traveller_ids})}
    if result.status == "ok" and plan is None:
        view["category_unavailable"] = (f"no {category} plan was found for this group; "
                                        f"available: {sorted(result.recommended_by_category)}")
    if plan is not None and who in plan.journeys:
        actions, missing = _rendered_actions(plan, who)
        if missing:
            view["plan_unavailable"] = "this plan has a coordination instruction this view cannot show"
        else:
            view["category"] = category
            view["category_note"] = result.coverage.get("category_notes", {}).get(category)
            view["plan"] = _person_plan(plan, who, actions)
    if fallback is not None:
        view["separate_journey"] = _separate(result, who, fallback)
    if result.status != "ok":
        view["message"] = list(result.conflicts)
    return view


def organiser_view(result: CollectiveResult) -> dict:
    """The organiser's view (guest planning), bound to the request the result answers."""
    cats = {}
    for cat, p in result.recommended_by_category.items():
        if unrendered_events(p):
            cats[cat] = {"plan_unavailable": "this plan has a coordination instruction the views cannot show"}
            continue
        cats[cat] = {"explanation": p.explanation, "note": result.coverage.get("category_notes", {}).get(cat),
                     "accompanied_minutes": round(p.accompanied_person_moving_sec / 60, 1),
                     "travellers": {t: {**_person_plan(p, t, _actions(p, t)),
                                        "extra_minutes": round(p.delay_vs_earliest_sec(t) / 60, 1)}
                                    for t in sorted(p.journeys)}}
    return {"schema": SCHEMA, "status": result.status, "status_meaning": STATUS_MEANING.get(result.status, ""),
            "graph_version": result.graph_version, "service_date": result.service_date,
            "categories": cats, "alternatives": len(result.alternatives), "conflicts": list(result.conflicts),
            "search": _search(result), "requirements": _requirements(result.constraints),
            "fallback": fallback_view(result)}


def fallback_view(result: CollectiveResult) -> dict:
    bound = bool(result.constraints)
    return {"label": ("separate journeys: a proposal to drop the requirements, not a plan to follow" if bound
                      else "separate journeys (not a group plan)"),
            "activatable": not bound,
            "travellers": {t: _separate(result, t, j) for t, j in sorted(result.fallback_separate.items())}}
