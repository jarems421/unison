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


def _actions(plan: CollectivePlan, who: str) -> list[dict]:
    """The person's dated actions, with companions named only on shared vehicles."""
    j = plan.journeys[who]
    events = [e for e in plan.events if who in e.staying_aboard or who in e.joining_or_alighting]
    out: list[dict] = []
    steps = j.steps
    for i, s in enumerate(steps):
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        if isinstance(s, RideLeg):
            ev_join = [e for e in events if e.kind == "join" and e.physical_run_id == s.trip_id
                       and e.stop_id == s.from_stop_id and e.time_sec == s.departure_sec]
            if s.in_seat_from_previous:
                out.append({"action": "stay_seated", "vehicle": s.trip_id, "line": s.line_name,
                            "at": s.from_stop_id, "time": _clock(s.departure_sec)})
            elif j.started_aboard and not out:
                out.append({"action": "already_aboard", "vehicle": s.trip_id, "line": s.line_name})
            else:
                act = {"action": "board", "vehicle": s.trip_id, "line": s.line_name, "mode": s.mode,
                       "at": s.from_stop_id, "time": _clock(s.departure_sec)}
                for e in ev_join:
                    if who in e.joining_or_alighting:
                        act["joining"] = sorted(e.staying_aboard)
                    else:
                        act["others_board_here"] = sorted(e.joining_or_alighting)
                out.append(act)
            for e in events:
                if e.kind == "join" and e.physical_run_id == s.trip_id and who in e.staying_aboard and \
                        s.departure_sec < e.time_sec < s.arrival_sec:
                    out.append({"action": "companions_join", "who": sorted(e.joining_or_alighting), "at": e.stop_id,
                                "time": _clock(e.time_sec)})
                if e.kind in ("split", "divide", "handover") and e.physical_run_id == s.trip_id and \
                        s.departure_sec < e.time_sec < s.arrival_sec and who in e.staying_aboard:
                    out.append({"action": "stay_aboard", "at": e.stop_id, "time": _clock(e.time_sec),
                                "leaving": sorted(e.joining_or_alighting)})
            through = isinstance(nxt, RideLeg) and nxt.in_seat_from_previous
            if not through:
                leaving_with = sorted({u for e in events if e.kind in ("split", "handover") and e.stop_id == s.to_stop_id
                                       and e.time_sec == s.arrival_sec and who in e.joining_or_alighting
                                       for u in e.joining_or_alighting} - {who})
                staying = sorted({u for e in events if e.kind == "split" and e.stop_id == s.to_stop_id
                                  and e.time_sec == s.arrival_sec and who in e.joining_or_alighting
                                  for u in e.staying_aboard})
                act = {"action": "get_off", "vehicle": s.trip_id, "at": s.to_stop_id, "time": _clock(s.arrival_sec)}
                if leaving_with:
                    act["with"] = leaving_with
                if staying:
                    act["staying_aboard"] = staying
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
                out.append({"action": "change" if s.kind == "transfer" else "walk", "from": s.from_stop_id,
                            "to": s.to_stop_id, "walk_sec": s.walk_seconds, "minimum_sec": s.min_required_seconds,
                            "evidence": s.certainty})
    out.append({"action": "arrive", "time": _clock(j.arrival_sec)})
    return out


def _requirements(constraints: tuple[CompanionConstraint, ...], who: str) -> list[dict]:
    return [{"with": sorted(set(c.traveller_ids) - {who}), "mode": c.mode, "measure": c.measure,
             "min_shared_sec": c.min_shared_sec, "recipient": c.escorted_traveller_id}
            for c in constraints if who in c.traveller_ids]


def traveller_view(result: CollectiveResult, who: str, category: str = "Balanced",
                   constraints: tuple[CompanionConstraint, ...] = ()) -> dict:
    plan = result.recommended_by_category.get(category)
    fallback = result.fallback_separate.get(who)
    view: dict = {"schema": SCHEMA, "traveller": who, "status": result.status, "category": category if plan else None,
                  "graph_version": result.graph_version, "service_date": result.service_date,
                  "coverage_limits": list(result.coverage.get("limits", [])),
                  "requirements": _requirements(constraints, who),
                  "changes_need_approval_from": sorted({u for c in constraints if who in c.traveller_ids
                                                        for u in c.traveller_ids})}
    if plan is not None and who in plan.journeys:
        j, comp = plan.journeys[who], plan.comparison.get(who)
        view["plan"] = {
            "leave_by": _clock(j.leave_origin_sec), "arrive": _clock(j.arrival_sec),
            "extra_minutes": round(comp.extra_time_sec / 60, 1) if comp else None,
            "actions": _actions(plan, who), "price": _price(j, comp),
            "companions": list(comp.companions) if comp else [],
            "shared_minutes": round(comp.shared_moving_sec / 60, 1) if comp else None,
            "changes": [{"spare_sec": c[0], "at": c[1], "evidence": c[2]} for c in (comp.connections if comp else ())],
            "fragile_changes": [{"spare_sec": c[0], "at": c[1], "evidence": c[2]}
                                for c in (comp.fragile_connections if comp else ())],
        }
    if fallback is not None:
        alone = CollectivePlan({who: fallback}, {who: fallback}, (), ())
        view["separate_journey"] = {"label": "travel separately (not the group plan)",
                                    "actions": _actions(alone, who), "arrive": _clock(fallback.arrival_sec)}
    if result.status != "ok":
        view["message"] = list(result.conflicts)
    return view


def organiser_view(result: CollectiveResult, constraints: tuple[CompanionConstraint, ...] = ()) -> dict:
    cats = {}
    for cat, p in result.recommended_by_category.items():
        cats[cat] = {"explanation": p.explanation, "accompanied_minutes": round(p.accompanied_person_moving_sec / 60, 1),
                     "travellers": {t: {"actions": _actions(p, t), "price": _price(j, p.comparison.get(t)),
                                        "extra_minutes": round(p.delay_vs_earliest_sec(t) / 60, 1)}
                                    for t, j in sorted(p.journeys.items())}}
    return {"schema": SCHEMA, "status": result.status, "graph_version": result.graph_version,
            "categories": cats, "alternatives": len(result.alternatives), "conflicts": list(result.conflicts),
            "coverage": {k: v for k, v in result.coverage.items() if k not in ("category_notes",)},
            "requirements": [{"travellers": list(c.traveller_ids), "mode": c.mode, "min_shared_sec": c.min_shared_sec,
                              "recipient": c.escorted_traveller_id} for c in constraints],
            "fallback": fallback_view(result)}


def fallback_view(result: CollectiveResult) -> dict:
    return {"label": "separate journeys (not a group plan)",
            "travellers": {t: {"arrive": _clock(j.arrival_sec),
                               "actions": _actions(CollectivePlan({t: j}, {t: j}, (), ()), t)}
                           for t, j in sorted(result.fallback_separate.items())}}
