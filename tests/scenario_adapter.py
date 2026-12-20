"""Production side of the Engineering 4.5 oracle comparison (P1).

`to_production` reads the same raw scenario as `oracle_events` and builds planner inputs; it
decides nothing the oracle needs. `journey_word` decodes a planner journey into the oracle's
action word, so membership is checked by actions, not by the planner's own bookkeeping.
`compare` runs both and reports, separately: invalid returned plans (physically or contractually),
false proofs and false unreachability, recall of the oracle's nondominated outcomes, and whether
an exact claim holds. `shrink` deletes trips, people, changes, links and locks while a mismatch
persists, to give a minimal reproduction.
"""

from __future__ import annotations

import copy

import oracle_events as oracle
from unison.models import (
    AccessStop, CompanionConstraint, InSeatLink, OnboardState, RideLeg, Stop, StopCall, TimetableGraph,
    TransferEdge, TransferLeg, TravellerRequest, Trip,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex

# Oracle lock kinds and the planner's names for them.
LOCK_MODES = {"shared_segment": "shared_segment", "final_ride": "final_ride", "station_handoff": "station_handoff",
              "delivery": "escort_to_destination"}


def to_production(raw: dict):
    g = TimetableGraph("oracle-fixture", "2026-12-18")
    stops = dict(raw["stops"])
    for calls in raw["trips"].values():
        for c in calls:
            stops.setdefault(c[0], c[0])
    for p in raw["people"]:
        for s in (p.get("origin"), p["dest"]):
            if s is not None:
                stops.setdefault(s, s)
    for s, grp in sorted(stops.items()):
        g.add_stop(Stop(s, s, hub_id=grp, fare_zones=(2,)))
    for t, calls in sorted(raw["trips"].items()):
        g.add_trip(Trip(t, g.service_date, t, t, "underground", "op",
                        tuple(StopCall(i + 1, s, a, d, bool(pk), bool(dr)) for i, (s, a, d, pk, dr) in enumerate(calls))))
    for u, w in raw.get("prohibited", ()):
        g.prohibited_transfers.add((u, w))
    best: dict[tuple[str, str], tuple[int, int]] = {}
    for u, w, m, wk in raw.get("changes", ()):
        if (u, w) not in g.prohibited_transfers:
            best[(u, w)] = max(best.get((u, w), (m, wk)), (m, wk))
    for (u, w), (m, wk) in sorted(best.items()):
        g.add_transfer(TransferEdge(u, w, m, wk, "feed_transfer_rule", "published"))
    for s in stops:  # closed world: a same-stop change exists only where listed
        if (s, s) not in best:
            g.prohibited_transfers.add((s, s))
    for t, a, u, b, kind in raw.get("links", ()):
        g.add_in_seat_link(InSeatLink(t, a, u, b, kind))
    travellers = []
    for p in raw["people"]:
        dest = (AccessStop(p["dest"], p["egress"]),)
        if p.get("onboard"):
            travellers.append(TravellerRequest(p["id"], (), dest, p["ready"], p["slack"],
                                               onboard=OnboardState(p["onboard"][0], p["onboard"][1])))
        else:
            travellers.append(TravellerRequest(p["id"], (AccessStop(p["origin"], p.get("access", 0)),), dest,
                                               p["ready"], p["slack"]))
    constraints = tuple(_constraint(lk) for lk in raw.get("locks", ()))
    return g, tuple(travellers), constraints


def _constraint(lk: dict) -> CompanionConstraint:
    kw = {}
    if lk.get("extra"):
        kw["extra_allowance_sec"] = lk["extra"]
    return CompanionConstraint(tuple(lk["members"]), LOCK_MODES[lk["kind"]], lk.get("recipient"), lk["min_shared"],
                               measure=lk.get("measure", "total"), **kw)


def journey_word(j, req, door: str | None = None) -> tuple:
    """The oracle's action word for a planner journey (call indices are seq - 1). `door`: the
    destination an escort's delivery walk serves (the oracle's deliver action names it)."""
    word: list[tuple] = []
    steps = list(j.steps)
    if req.onboard is not None:
        first = next(s for s in steps if isinstance(s, RideLeg))
        word.append(("onboard", first.trip_id, first.from_seq - 1))
    else:
        origin = req.origins[0].stop_id
        word.append(("start", origin))
    for k, s in enumerate(steps):
        nxt = steps[k + 1] if k + 1 < len(steps) else None
        if isinstance(s, RideLeg):
            if not s.in_seat_from_previous and not (req.onboard is not None and k == _first_ride(steps)):
                word.append(("board", s.trip_id, s.from_seq - 1))
            for a in s.atoms:
                word.append(("ride", a.trip_id, a.from_seq - 1))
            if isinstance(nxt, RideLeg) and nxt.in_seat_from_previous:
                word.append(("link", s.trip_id, s.to_seq - 1, nxt.trip_id, nxt.from_seq - 1))
            else:
                word.append(("alight", s.trip_id, s.to_seq - 1))
        elif isinstance(s, TransferLeg):
            if s.kind == "access":
                continue
            if s.kind == "egress":
                word.append(("egress", s.from_stop_id))
            elif s.kind == "walk":
                word.append(("walk", s.from_stop_id, s.to_stop_id))
            elif s.kind == "escort":
                word.append(("deliver", s.from_stop_id, s.end_sec - s.start_sec, door))
            else:
                word.append(("change", s.from_stop_id, s.to_stop_id))
    if word[-1][0] != "egress":
        last = steps[-1] if steps else None
        if isinstance(last, RideLeg):
            word.append(("egress", last.to_stop_id))
        elif isinstance(last, TransferLeg):
            word.append(("egress", last.to_stop_id))
        else:
            word.append(("egress", req.origins[0].stop_id))
    return tuple(word)


def _first_ride(steps) -> int:
    return next(i for i, s in enumerate(steps) if isinstance(s, RideLeg))


def plan_vector(plan, ids) -> tuple:
    return (*(plan.journeys[t].arrival_sec for t in ids), -plan.accompanied_person_moving_sec)


def compare(raw: dict, history: str = "elementary", product_cap: int = 400_000, **planner_kw) -> dict:
    o = oracle.solve(raw, history=history, product_cap=product_cap)
    g, travellers, cons = to_production(raw)
    reqs = {t.traveller_id: t for t in travellers}
    ids = [p["id"] for p in raw["people"]]
    # The delivery machinery is refused by default in the trial (Engineering 4.6, review C1); the
    # oracle comparison still exercises it, explicitly.
    planner_kw.setdefault("allow_delivery", True)
    dest = {p["id"]: p["dest"] for p in raw["people"]}
    doors = {e: dest[lk["recipient"]] for lk in raw.get("locks", ()) if lk.get("kind") == "delivery"
             for e in lk["members"] if e != lk["recipient"]}
    res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, **planner_kw)
    rep: dict = {"id": raw.get("id"), "status": res.status, "oracle_complete": o.complete, "oracle_reason": o.reason,
                 "oracle_unsupported": o.unsupported, "physical": o.physical, "admissible": len(o.admissible),
                 "front": sorted(o.front), "invalid": [], "inadmissible": [], "false_proof": False,
                 "false_unreachable": False, "missing": [], "found": [], "invalid_links": o.invalid_links,
                 "conflicts": list(res.conflicts), "wrong_instructions": [], "best_continuous": 0,
                 "dismissed_useful": False}
    if o.unsupported:
        unreachable = o.unsupported.endswith("unreachable")
        rep["false_unreachable"] = False
        if unreachable and res.status not in ("unreachable_traveller", "unsupported_request"):
            rep["invalid"].append(f"planner status {res.status} where the oracle finds a traveller unreachable")
        if not unreachable and res.status != "unsupported_request":
            rep["invalid"].append(f"planner status {res.status} for an unrepresentable request ({o.unsupported})")
        return rep
    if res.status == "unreachable_traveller":
        rep["false_unreachable"] = True
    per_person = all(pid in o.paths for pid in ids)
    if not o.complete and not per_person:
        return rep  # aborted enumeration: unscored, never a negative claim
    # With every person's path set complete but the joint product too large, returned plans are
    # still checked (physical, admissible, instructions); recall and proofs are left unscored.
    rep["recall_scored"] = o.complete
    scn = oracle.Scenario(raw)
    by_word = {pid: {x.word: x for x in o.paths[pid]} for pid in ids}
    all_by_word = {pid: {x.word: x for x in o.all_paths[pid]} for pid in ids}
    exempt = {pid for pid in ids if all(oracle.revisits(x.groups) for x in o.all_paths[pid]
                                        if x.arrival == o.earliest[pid])}
    plans = list(res.frontier) + list(res.recommended_by_category.values()) + list(res.alternatives)
    seen = set()
    found = set()
    for p in plans:
        key = tuple(journey_word(p.journeys[t], reqs[t], doors.get(t)) for t in ids)
        if key in seen:
            continue
        seen.add(key)
        combo = []
        for t, w in zip(ids, key):
            x = by_word[t].get(w) or all_by_word[t].get(w)
            if x is None or x.arrival != p.journeys[t].arrival_sec:
                rep["invalid"].append(f"{t}: {w} is not a physical path arriving {p.journeys[t].arrival_sec}")
                break
            if x.arrival > o.deadlines[t]:
                rep["invalid"].append(f"{t}: arrives {x.arrival} after the deadline {o.deadlines[t]}")
                break
            combo.append(x)
        else:
            why = oracle.admissible(scn, tuple(combo), raw.get("locks", ()), history, exempt)
            if why and (cons or why == "history") and res.status == "ok":
                rep["inadmissible"].append(f"{why}: {[c.word for c in combo]}")
            j = scn.joint(tuple(combo))
            if j.vector != plan_vector(p, ids):
                rep["invalid"].append(f"vector {plan_vector(p, ids)} differs from the oracle's {j.vector}")
            rep["wrong_instructions"].extend(check_events(scn, p, dict(zip(ids, key))))
            if not why:
                found.add(j.vector)
                rep["best_continuous"] = max(rep["best_continuous"], max(j.continuous.values(), default=0))
    for t in ids:  # baselines and separate fallbacks are physical paths too
        for j in (res.baselines.get(t), res.fallback_separate.get(t)):
            if j is not None:
                x = all_by_word[t].get(journey_word(j, reqs[t], doors.get(t)))
                if x is None or x.arrival != j.arrival_sec:
                    rep["invalid"].append(f"{t}: separate journey {journey_word(j, reqs[t], doors.get(t))} is not physical")
                elif x.arrival != o.earliest[t]:
                    rep["invalid"].append(f"{t}: separate earliest {x.arrival} but oracle earliest {o.earliest[t]}")
    if res.status == "constraint_conflict_proven" and o.admissible:
        rep["false_proof"] = True
    if not o.complete:
        rep["found"] = sorted(found)
        return rep
    # "no shared riding of at least 5 continuous minutes" must not be said of a returned plan that has it
    if res.status == "no_worthwhile_shared_route" and rep["best_continuous"] >= USEFUL_SEC and any(
            "continuous minutes" in c for c in res.conflicts):
        rep["dismissed_useful"] = True
    rep["found"] = sorted(found)
    rep["missing"] = sorted(v for v in o.front if not any(all(a <= b for a, b in zip(f, v)) for f in found))
    return rep


USEFUL_SEC = 300


def check_events(scn, plan, words: dict) -> list[str]:
    """Every coordination instruction must match each named person's own actions: those told to
    alight alight from that call, those told to stay do not, joiners board there."""
    out = []
    for ev in getattr(plan, "events", ()):
        calls = scn.trips.get(ev.physical_run_id)
        if calls is None:
            out.append(f"{ev.kind} names unknown vehicle {ev.physical_run_id}")
            continue
        if ev.kind in ("join", "couple"):
            idx = [i for i, c in enumerate(calls) if c[0] == ev.stop_id and c[2] == ev.time_sec]
            for t in ev.joining_or_alighting:
                boards = any(("board", ev.physical_run_id, i) in words[t] for i in idx)
                linked = any(a[0] == "link" and a[3] == ev.physical_run_id and a[4] in idx for a in words[t])
                if (ev.kind == "join" and not boards) or (ev.kind == "couple" and not linked):
                    out.append(f"{t} is told to {'board' if ev.kind == 'join' else 'come through onto'} "
                               f"{ev.physical_run_id} at {ev.stop_id} but does not")
            continue
        idx = [i for i, c in enumerate(calls) if c[0] == ev.stop_id and c[1] == ev.time_sec]
        if ev.kind == "divide":
            for t in ev.joining_or_alighting:  # stay seated onto another portion
                if not any(a[0] == "link" and a[1] == ev.physical_run_id and a[2] in idx for a in words[t]):
                    out.append(f"{t} is told to stay seated in the other portion at {ev.stop_id} but does not")
            for t in ev.staying_aboard:
                if any(a[0] in ("alight", "link") and a[1] == ev.physical_run_id and a[2] in idx for a in words[t]):
                    out.append(f"{t} is told to stay on {ev.physical_run_id} at {ev.stop_id} but does not")
            continue
        for t in ev.joining_or_alighting:
            if not any(("alight", ev.physical_run_id, i) in words[t] for i in idx):
                out.append(f"{t} is told to alight from {ev.physical_run_id} at {ev.stop_id} but stays aboard")
        for t in ev.staying_aboard:
            if any(("alight", ev.physical_run_id, i) in words[t] for i in idx):
                out.append(f"{t} is told to stay aboard {ev.physical_run_id} at {ev.stop_id} but alights")
    return out


def shrink(raw: dict, failing, max_rounds: int = 50) -> dict:
    """Greedy deletion of trips, people, changes, links, locks and trailing calls while
    `failing(candidate)` stays true. Returns the smallest scenario found."""
    cur = copy.deepcopy(raw)
    for _ in range(max_rounds):
        changed = False
        for cand in _deletions(cur):
            try:
                if failing(cand):
                    cur, changed = cand, True
                    break
            except Exception:  # noqa: BLE001 - an invalid reduction is simply not taken
                continue
        if not changed:
            return cur
    return cur


def _deletions(raw: dict):
    for t in sorted(raw["trips"]):
        c = copy.deepcopy(raw)
        del c["trips"][t]
        c["links"] = [lk for lk in c.get("links", ()) if t not in (lk[0], lk[2])]
        if not any(p.get("onboard") and p["onboard"][0] == t for p in c["people"]):
            yield c
    if len(raw["people"]) > 2:
        for i, p in enumerate(raw["people"]):
            c = copy.deepcopy(raw)
            del c["people"][i]
            c["locks"] = [lk for lk in c.get("locks", ()) if p["id"] not in lk["members"]]
            yield c
    for key in ("changes", "links", "locks"):
        for i in range(len(raw.get(key, ()))):
            c = copy.deepcopy(raw)
            del c[key][i]
            yield c
    for t, calls in sorted(raw["trips"].items()):
        if len(calls) > 2:
            for cut in (calls[1:], calls[:-1]):
                c = copy.deepcopy(raw)
                c["trips"][t] = cut
                if any(p.get("onboard") and p["onboard"][0] == t for p in c["people"]):
                    continue
                c["links"] = [lk for lk in c.get("links", ()) if t not in (lk[0], lk[2])]
                yield c
