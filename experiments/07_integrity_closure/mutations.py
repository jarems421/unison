"""Experiment 07: mutation check of the integrity rules (Engineering 2.1 onwards).

Each mutation disables one rule in a temporary copy of `src/`, then runs the unit suite
against that copy. A mutation is "killed" when at least one test fails, i.e. the suite would
notice if the rule regressed. Survivors are either untested rules or redundant checks; each
is listed in the README with its explanation.

Usage (repository root):
    python experiments/07_integrity_closure/mutations.py
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

# (id, rule, file under src/unison, original text, mutated text)
MUTATIONS = [
    ("M01", "walk legs keep the edge's boarding minimum", "validation.py",
     "max(s.end_sec, s.start_sec + e.board_after_sec)",
     "max(s.end_sec, s.start_sec + (e.walk_seconds if s.kind == \"walk\" else e.board_after_sec))"),
    ("M02", "unreported shared interval rejected", "validation.py",
     "reasons.append(f\"shared interval not reported:", "str(f\"shared interval not reported:"),
    ("M03", "invented shared interval rejected", "validation.py",
     "reasons.append(f\"shared interval not ridden together:", "str(f\"shared interval not ridden together:"),
    ("M04", "unreported coordination event rejected", "validation.py",
     "reasons.append(f\"coordination event not reported:", "str(f\"coordination event not reported:"),
    ("M05", "invented coordination event rejected", "validation.py",
     "reasons.append(f\"coordination event did not happen:", "str(f\"coordination event did not happen:"),
    ("M06", "claimed origin departure must match the first step", "validation.py",
     "if journey.leave_origin_sec != expected_leave:", "if False:"),
    ("M07", "traveller already at a destination is a valid journey", "validation.py",
     "elif state[0] == \"origin\" and not steps and", "elif False and not steps and"),
    ("M08", "leg certainty and provenance claims match the graph", "validation.py",
     "if (s.provenance, s.certainty) != (e.provenance, e.certainty):", "if False:"),
    ("M09", "listed movements match the trip's calls", "validation.py",
     "if claimed_atoms != expected_atoms or", "if False and claimed_atoms != expected_atoms or"),
    ("M10", "comparison connections match the replay", "validation.py",
     "if tuple(comp.connections) != tuple(res.connections):", "if False:"),
    ("M11", "stated saving follows from the plan's fares", "validation.py",
     "comp.saving_pence is not None and (", "False and ("),
    ("M12", "prohibited change rejected by replay (also enforced by transfer_options)", "validation.py",
     "if (s.from_stop_id, s.to_stop_id) in graph.prohibited_transfers:", "if False:"),
    ("M13", "default same-stop change respects prohibitions", "models.py",
     "if (stop_id, stop_id) not in self.prohibited_transfers and not any(", "if not any("),
    ("M14", "movement history before the request is not counted", "models.py",
     "if a.arrival_sec <= self.ready_time_sec and a.departure_sec < self.ready_time_sec:", "if False:"),
    ("M15", "the movement in progress is clipped at the request time", "models.py",
     "if a.departure_sec < self.ready_time_sec:", "if False:"),
    ("M16", "a masked movement cannot be ridden through", "routing/exact.py",
     "            if boarded_call.get(trip[pos], INF) <= call[pos]:\n                del boarded_call[trip[pos]]\n"
     "                del trip_bp[trip[pos]]\n",
     "            pass\n"),
    ("M17", "a linked-trip row naming two stations is quarantined", "ingestion/gtfs.py",
     "if len(named) > 1:", "if False:"),
    ("M18", "fragility examines every change", "comparison.py",
     "fragile = bool(weak)",
     "fragile = bool(tight is not None and tight[0] < FRAGILE_MARGIN_SEC "
     "and tight[2] in (\"assumed\", \"estimated\", \"uncertain\"))"),
    ("M19", "group-found tied journeys join the comparator pool", "routing/collective.py",
     "tie_pool[t] = _unique(tie_pool[t] + [j for j in found if j.arrival_sec == bounds[t].earliest_arrival])",
     "tie_pool[t] = tie_pool[t]"),
    ("M20", "compressed DP counts sharing inside a locked group", "routing/collective.py",
     "local_inc = sum(dur[k] * n for k, n in local.items() if n >= 2)", "local_inc = 0"),
    ("M21", "menu journeys of onboard travellers are not priced", "routing/collective.py",
     "merged[sig] = _priced(graph, j, req)", "merged[sig] = replace(j, fare=evaluate_journey_fare(graph, j, req))"),
    ("M22", "parting events are reported", "recommendations.py",
     "                elif not stay and not through:", "                elif False:"),
    ("M23", "one pessimistic fare map for ranking and fallback", "recommendations.py",
     "worst_known = pessimistic_fare if pessimistic_fare is not None else pessimistic_fares(list(frontier))",
     "worst_known = pessimistic_fares([p for p in frontier if is_useful_shared_plan(p)])"),
    # Engineering 3
    ("M24", "no boarding before the recorded change leg ends", "validation.py",
     "max(s.end_sec, s.start_sec + e.board_after_sec)", "s.start_sec + e.board_after_sec"),
    ("M25", "a walk longer than its minimum still has to be walked", "models.py",
     "return max(self.min_seconds, self.walk_seconds)", "return self.min_seconds"),
    ("M26", "conflict proofs include the ride in progress", "routing/collective.py",
     "        positions.add(ct.trip_conn_pos[ct.trip_idx[st.trip_id]][st.next_call_idx - 1])\n",
     "        pass\n"),
    ("M27", "insufficient time together is proven by the shared-time bound", "routing/collective.py",
     "    if possible < c.min_shared_sec:", "    if False:"),
    ("M28", "school-term journeys follow the school calendar", "ingestion/txc.py",
     '    so = prof.find("t:ServicedOrganisationDayType", ns)', "    so = None"),
    ("M29", "rail platforms join their station's interchange complex", "ingestion/london.py",
     "        if not st.hub_id and parent is not None and parent.hub_id:", "        if False:"),
    ("M30", "a TfL upper bound never lengthens a Unison default", "ingestion/london.py",
     "                and cur.board_after_sec > bound):", "                ):"),
    # Engineering 4: review prerequisites (R1-R5), ranking order and exact speed-ups
    ("M31", "a start stop may take a change edge before the first boarding (scan)", "routing/exact.py",
     "            for w, m, wk in ct.out_edges[s]:\n                if w == s:\n                    continue\n"
     "                if w in egress and st.time_sec + wk + egress[w] < best_arr:",
     "            for w, m, wk in ():\n                if w == s:\n                    continue\n"
     "                if w in egress and st.time_sec + wk + egress[w] < best_arr:"),
    ("M32", "a start stop may take a change edge before the first boarding (split tree)", "routing/split_tree.py",
     "                    for w, m, wk in ct.out_edges[s]:\n                        if w != s and self._stop_alive(",
     "                    for w, m, wk in ():\n                        if w != s and self._stop_alive("),
    ("M33", "chained changes are rejected by replay", "validation.py",
     "            r.fail(f\"step {i}: chained changes", "            str(f\"step {i}: chained changes"),
    ("M34", "fragile-change warnings are re-derived by replay", "validation.py",
     "        if (comp.fragile, tuple(comp.fragile_connections), comp.tightest_connection) != (bool(weak), weak, tight):",
     "        if False:"),
    ("M35", "a journey with unknown school-calendar applicability is quarantined", "ingestion/txc.py",
     "                    return False\n                known = inside", "                    return True\n                known = inside"),
    ("M36", "a zone refresh that would lose zones is refused", "ingestion/zones.py",
     "    if lost and not force:", "    if False:"),
    ("M37", "reversed planner survey times are not evidence", "ingestion/interchange_survey.py",
     "            if delta.total_seconds() < 0:\n                continue", "            if False:\n                continue"),
    ("M38", "only decision-grade fares decide rankings and savings", "models.py",
     "return fare.amount_pence if fare is not None and fare.confidence in DECISION_GRADE else None",
     "return fare.amount_pence if fare is not None else None"),
    ("M39", "a plan with less spare on weak changes never dominates a sturdier one", "recommendations.py",
     "    for a, b in ((o_acc, c_acc), (o_full, c_full), (o_long, c_long), (o_spare, c_spare)):  # higher is better",
     "    for a, b in ((o_acc, c_acc), (o_full, c_full), (o_long, c_long)):  # higher is better"),
    ("M40", "the frontier is ordered by content, never by the order plans were found", "recommendations.py",
     "    return [plans[i] for i in sorted(seen.values(), key=lambda i: (metrics[i][10], _trip_key(plans[i])))]",
     "    return [plans[i] for i in sorted(seen.values())]"),
    ("M41", "the frontier filter drops plans the newcomer dominates", "recommendations.py",
     "        frontier = [k for k in frontier if not _plan_dominates(m[i], m[k])]", "        frontier = frontier"),
    ("M42", "member profiles cover every reachable connection", "routing/exact.py",
     "if bc.get(trip_of[pos], INF) <= call_of[pos]", "if bc.get(trip_of[pos], INF) < call_of[pos]"),
    ("M43", "a stop's latest ready time is the exact profile threshold", "routing/exact.py",
     "            if arrs[mid] <= limit:", "            if arrs[mid] < limit:"),
    ("M44", "split-tree stop pruning removes only states that cannot meet a deadline", "routing/split_tree.py",
     "        return t <= lim", "        return t + 60 <= lim"),
    ("M45", "the planner budget stops the search", "routing/budget.py",
     "        if self.deadline is not None and now > self.deadline:", "        if False:"),
    ("M46", "deadline-bound scans visit every viable connection", "routing/exact.py",
     "        scan = positions[bisect_left(positions, start_time_sec, key=dep.__getitem__):]",
     "        scan = positions[bisect_left(positions, start_time_sec, key=dep.__getitem__) + 1:]"),
    ("M47", "the bounds scan runs on to the deadline", "routing/exact.py",
     "scan_past_arrival_sec=max_detour_sec if deadline_sec is None else None,",
     "scan_past_arrival_sec=max_detour_sec // 2 if deadline_sec is None else None,"),
    ("M48", "a label's future includes stations it could walk to", "routing/split_tree.py",
     "                    acc |= sbit[w] | self.reach_stop(w, a + m)", "                    acc |= self.reach_stop(w, a + m)"),
    ("M49", "a label's future includes staying aboard", "routing/split_tree.py",
     "            acc = self.next_on_trip(ti, ci + 1)\n", "            acc = 0\n"),
    ("M50", "a label's future includes the station the next ride reaches", "routing/split_tree.py",
     "            rc[pos] = acc | sbit[v]", "            rc[pos] = acc"),    ("M51", "run-anchored menus offer the roomiest first change at the same arrival", "routing/exact.py",
     "                robust = _roomiest_first_change(index, ct, traveller_id, bounds, ct.to[pos], arr, suffix,",
     "                robust = None and _roomiest_first_change(index, ct, traveller_id, bounds, ct.to[pos], arr, suffix,"),
    # Engineering 4.5 P2: safe reachability, onboard states, windows and split history
    ("M52", "zero-second connections at one clock follow those they depend on", "routing/individual.py",
     "        fwd, cycles = _order_equal_clock_blocks(graph, fwd, default_same_stop_transfer_sec, links)",
     "        cycles = []"),
    ("M53", "a zero-time dependency cycle withholds negative verdicts", "routing/individual.py",
     "        return not self.equal_clock_cycles", "        return True"),
    ("M54", "an onboard rider's vehicle must have reached the previous call", "routing/collective.py",
     "            if req.ready_time_sec < prev.arrival_sec:", "            if False:"),
    ("M55", "a request outside the timetable window is refused", "routing/collective.py",
     "        outside = [t.traveller_id for t in travellers if not window[0] <= t.ready_time_sec <= window[1]]",
     "        outside = []"),
    ("M56", "no unqualified negative verdict past the timetable window", "routing/collective.py",
     "        if window is not None and until > window[1]:", "        if False:"),
    ("M57", "a stay-aboard link joins calls at one station", "routing/individual.py",
     "            if graph.hub_or_parent(a.calls[ka].stop_id) != graph.hub_or_parent(b.calls[kb].stop_id):",
     "            if False:"),
    ("M58", "a stay-aboard link never departs before the arrival", "routing/individual.py",
     "            if b.calls[kb].departure_sec < a.calls[ka].arrival_sec:", "            if False:"),
    ("M59", "a split ban applies only to histories that would double back", "routing/split_tree.py",
     "                            if ban is not None and (ban == -1 or A2.visited & ban):",
     "                            if ban is not None:"),
    ("M60", "doubling back is exempt only when every known earliest journey does it", "routing/collective.py",
     "    revisit_exempt = {t for t in req_by_id if all(revisits_station(graph, j) for j in tie_pool[t])}",
     "    revisit_exempt = {t for t in req_by_id if revisits_station(graph, baselines[t])}"),
    ("M61", "a zero-second movement leaving at the ready moment is ridden", "models.py",
     "if a.arrival_sec <= self.ready_time_sec and a.departure_sec < self.ready_time_sec:",
     "if a.arrival_sec <= self.ready_time_sec:"),
    ("M62", "the start stop counts towards doubling back", "validation.py",
     "        seen.append(graph.hub_or_parent(first.from_stop_id))  # the start stop, left by a walk (Engineering 4.5)",
     "        pass"),
    ("M63", "a split-tree plan its reconstruction disagrees with is never published", "routing/split_tree.py",
     "                    continue  # never publish a plan the search and its reconstruction disagree on",
     "                    pass"),
    # Engineering 4.5 P3: companion contracts, actions and events, continuity, final gate
    ("M64", "an unknown companion mode is refused", "routing/collective.py",
     "        if c.mode not in COMPANION_MODES:", "        if False:"),
    ("M65", "a through rider is not told to alight (journey side)", "recommendations.py",
     "            exit_ = \"stay\" if k + 1 < len(atoms) else (\"through\" if through_after else \"alight\")",
     "            exit_ = \"stay\" if k + 1 < len(atoms) else \"alight\""),
    ("M66", "a through rider is not told to alight (replay side)", "validation.py",
     "                                \"stay\" if k + 1 < len(counted) else (\"through\" if through else \"alight\")))",
     "                                \"stay\" if k + 1 < len(counted) else \"alight\"))"),
    ("M67", "events are compared with their vehicle", "validation.py",
     "    return (kind, stop, time, vehicle, frozenset(staying), frozenset(moving))",
     "    return (kind, stop, time, frozenset(staying), frozenset(moving))"),
    ("M68", "replay rejects an event reported twice", "validation.py",
     "    for extra in sorted((claimed_ev - events).elements(), key=str):",
     "    for extra in sorted(set(claimed_ev) - set(events), key=str):"),
    ("M69", "a station handoff needs the escort to get off with the recipient (replay)", "validation.py",
     "        if handover not in acts:", "        if False:"),
    ("M70", "delivery needs the walk to the door or the same finish (replay)", "validation.py",
     "        if not (same_finish or walked):", "        if False:"),
    ("M71", "a handover needs the escort to get off with the recipient (planner)", "routing/collective.py",
     "            return False  # does not get off with the recipient", "            continue"),
    ("M72", "the continuous measure needs one uninterrupted stretch", "validation.py",
     "    if c.measure == \"continuous\":", "    if False:"),
    ("M73", "continuity is measured per pair across joins and links", "models.py",
     "        return max(pair_continuous_sec(self.journeys).values(), default=0)",
     "        return max((iv.moving_seconds for iv in self.shared_intervals), default=0)"),
    ("M74", "the final gate needs a comparison for every member", "validation.py",
     "        reasons.append(\"a shown plan needs a comparison for every member\")", "        pass"),
    ("M75", "the final gate re-derives every comparison field", "validation.py",
     "        wrong = [k for k, v in expected.items() if getattr(comp, k) != v]", "        wrong = []"),
    ("M76", "the final gate reprices every journey independently", "validation.py",
     "                reasons.append(f\"{t}: {label} does not match an independent repricing\")", "                pass"),
    ("M77", "the final gate holds the plan to the fixed comparator evidence", "validation.py",
     "            reasons.append(f\"{t}: the plan's comparator is not the one the evidence fixed\")", "            pass"),
    ("M78", "an escort leaving the station is priced as two journeys", "fares.py",
     "        if isinstance(leg, TransferLeg) and leg.kind == \"escort\":", "        if False:"),
    ("M79", "an onboard journey is marked and checked as starting aboard", "validation.py",
     "    if journey.started_aboard != (req.onboard is not None):", "    if False:"),
    # Engineering 4.5 P4: dominance, fare evidence and identity
    ("M80", "fewer changes is a dominance component", "recommendations.py",
     "    for a, b in ((o_chg, c_chg), (o_frag, c_frag), (int(o_unc), int(c_unc))):",
     "    for a, b in ((o_frag, c_frag), (int(o_unc), int(c_unc))):"),
    ("M81", "a known price is incomparable with an unknown one", "recommendations.py",
     "            return False  # known against unknown: incomparable", "            continue"),
    ("M82", "the DP decides on decision-grade prices only", "routing/collective.py",
     "            fare = sum(decision_fare(j.fare) if decision_fare(j.fare) is not None else worst.get(t, 0)",
     "            fare = sum(j.fare.amount_pence if j.fare and j.fare.amount_pence is not None else worst.get(t, 0)"),
    ("M83", "an unknown price never looks cheaper in the DP", "routing/collective.py",
     "                    worst[t] = max(worst.get(t, 0), f)", "                    worst[t] = 0"),
    ("M84", "comparator ties are distinct by every action", "routing/collective.py",
     "        seen.setdefault(_action_key(j), j)", "        seen.setdefault(_ride_signature(j), j)"),
    ("M85", "plans are merged only when everyone does exactly the same", "routing/collective.py",
     "        key = tuple((t, _action_key(p.journeys[t])) for t in sorted(p.journeys))",
     "        key = tuple((t, _ride_signature(p.journeys[t])) for t in sorted(p.journeys))"),
    ("M86", "a price decides the menu only when decision-grade (filter and order together)", "routing/collective.py",
     "                    [j for j in menu_list if decision_fare(j.fare) is not None],\n"
     "                    key=lambda j: (decision_fare(j.fare), j.arrival_sec, _action_key(j)),",
     "                    [j for j in menu_list if j.fare and j.fare.amount_pence is not None],\n"
     "                    key=lambda j: (j.fare.amount_pence, j.arrival_sec, _action_key(j)),"),
    # Engineering 4.5 P5: admission before slots are spent, exit diversity
    ("M87", "tied exits before the latest are offered when the latest is inadmissible", "routing/exact.py",
     "    tied = [j for a, j in exits if a == best_arr]  # in call order",
     "    tied = [j for a, j in exits if a == best_arr][-1:]  # in call order"),
    ("M88", "a journey that doubles back never takes a menu slot", "routing/collective.py",
     "            admitted = [j for j in merged.values() if tid in revisit_exempt or not revisits_station(graph, j)]",
     "            admitted = list(merged.values())"),
    # Engineering 4.5 P8: deadlines, cancellation, memory
    ("M89", "nothing is published after expiry", "routing/collective.py",
     "        budget.check()  # nothing is published after expiry or cancellation (review F9)",
     "        pass"),
    ("M90", "a stop names the stage that used the time", "routing/budget.py",
     "        # Check first, under the stage that was running: a stop then names the stage that used the",
     "        self.current = name  # relabelled before the check"),
    ("M91", "a cancelled search stops", "routing/budget.py",
     "            raise BudgetExceeded(self.current, \"cancelled\")", "            pass"),
    ("M92", "a search past its memory ceiling stops", "routing/budget.py",
     "                if used is not None and used > self.memory_mb:", "                if False:"),
    ("M93", "the order travellers are listed in does not change the result", "routing/collective.py",
     "    travellers = tuple(sorted(travellers, key=lambda t: str(getattr(t, \"traveller_id\", \"\"))))",
     "    travellers = tuple(travellers)"),
    ("M94", "the Pareto filter polls the budget", "routing/collective.py",
     "    frontier = filter_pareto_plans(valid, poll=lambda: budget.tick(16))",
     "    frontier = filter_pareto_plans(valid)"),
    ("M95", "a kept journey's change-point siblings join the menu", "routing/collective.py",
     "            if _action_key(x) not in have:\n                have.add(_action_key(x))\n                out.append(x)",
     "            if False:\n                out.append(x)"),
    ("M96", "people changing together can change together elsewhere", "routing/collective.py",
     "                aligned = _align_change_points(winners + neighbours, menus, budget=budget)",
     "                aligned = []"),
    ("M97", "a stop listed twice on one side is refused (C2)", "routing/collective.py",
     "            if len(names) != len(set(names)):", "            if False:"),
    ("M98", "delivery to the door is refused in the trial (C1)", "routing/collective.py",
     "        if c.mode == \"escort_to_destination\" and not allow_delivery:", "        if False:"),
    ("M99", "one escort serves one door (C1)", "routing/collective.py",
     "    if clash:\n        return", "    if False:\n        return"),
    ("M100", "a split at a through boundary is shown to the rider staying aboard (C4)", "projection.py",
     "                if leaving:\n                    out.append({\"action\": \"stay_aboard\", \"at\": s.to_stop_id,",
     "                if False:\n                    out.append({\"action\": \"stay_aboard\", \"at\": s.to_stop_id,"),
    ("M101", "views take the requirements from the result (C4)", "projection.py",
     "                  \"requirements\": _requirements(result.constraints, who),",
     "                  \"requirements\": [],"),
    ("M102", "a separate journey under a requirement is never activatable (C4)", "projection.py",
     "    if binding:\n", "    if False:\n"),
    ("M103", "a change of dated company affects the companion (C3)", "replanning.py",
     "            if changed:\n                why.append(\"different company with \"",
     "            if False:\n                why.append(\"different company with \""),
    ("M104", "an approval names the exact proposal (C3)", "replanning.py",
     "    waiting = sorted(t for t in proposal.pending if approvals.get(t) != proposal.proposal_id)",
     "    waiting = sorted(t for t in proposal.pending if not approvals.get(t))"),
    ("M105", "cancelling a budget reaches running native kernels (C5)", "routing/budget.py",
     "            for canceller in self._native:\n                canceller()",
     "            for canceller in self._native:\n                pass"),
    ("M106", "out-of-range rows never cross into the kernel (C5)", "routing/native_dp.py",
     "        raise NativeRejected(\"a value is outside the kernel's bounds\")", "        pass"),
    ("M107", "a request past its deadline in the queue never starts (C5)", "service.py",
     "                if remaining <= 0:", "                if False:"),
    ("M108", "a past service day is refused (C5)", "service.py",
     "    if day < today and not allow_past_dates:", "    if False:"),
    ("M109", "the slower-walker policy scales walking-based change times (interchange reliability)",
     "ingestion/london.py", "        return int(math.ceil(sec * self.interchange_scale))", "        return sec"),
    ("M110", "replay checks a change's typical-walker time (interchange reliability)", "validation.py",
     "        if s.typical_seconds is not None and s.typical_seconds != e.typical_seconds:", "        if False:"),
    # Review of Engineering 4.6 (docs/engineering/18) and the trial web app (docs/engineering/19)
    ("M111", "names in a request are checked before anything is keyed by them (S1)", "service.py",
     "    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NAME:", "    if False:"),
    ("M112", "a finished plan is not expired by its explanation (S3)", "service.py",
     "elif result.status == \"search_incomplete\" or late:",
     "elif result.status == \"search_incomplete\" or time.monotonic() > ticket.deadline:"),
    ("M113", "old answers are forgotten (S4)", "service.py",
     "            if i < surplus or now - t.finished > self.keep_answers_sec:", "            if False:"),
    ("M114", "a missed-change fact says when the timetable ran out (S5)", "reliability.py",
     "                exact = window_end is None or (ready + horizon_sec if arrival is None else arrival) <= window_end",
     "                exact = True"),
    ("M115", "an approval covers the requirements (S8)", "replanning.py",
     "sorted(r.traveller_id for r in requests), sorted(map(repr, constraints))",
     "sorted(r.traveller_id for r in requests), []"),
    ("M116", "only ordinary days are prepared for a trial (S7)", "ingestion/prepare.py",
     "    if day.isoformat() in events:", "    if False:"),
    ("M117", "a refused survey is not remembered as an answer", "ingestion/interchange_survey.py",
     "                if e.code in REFUSED:", "                if False:"),
    ("M118", "a friend's link never shows the others' stations", "groups.py",
     "for i, e in trip[\"ends\"].items() if host or i == me}", "for i, e in trip[\"ends\"].items()}"),
    ("M119", "only the organiser holds the links and whole plans", "groups.py",
     "for i, p in trip[\"people\"].items()}} if host else {})}", "for i, p in trip[\"people\"].items()}} if True else {})}"),
    # One link for the group, line information and restarts (docs/engineering/20)
    ("M120", "a yes or a tap counts only for the plan it names", "groups.py",
     "if trip is None or fields[\"trip\"] != trip[\"id\"] or me not in", "if trip is None or me not in"),
    ("M121", "a plan is chosen only for the group it was made for", "groups.py",
     "if group[\"trip\"] or rev != group[\"rev\"]:", "if group[\"trip\"]:"),
    ("M122", "choosing a plan never answers for anyone else", "groups.py",
     "answer=\"in\" if i == me else None)", "answer=\"in\")"),
    ("M123", "a promise that lost someone is never quietly dropped", "groups.py",
     "if p[\"broken\"] or not named <= set(people):", "if not named <= set(people):"),
    ("M124", "a friend in the lobby sees no one else's stations or link", "groups.py",
     "\"link\": p[\"token\"]} if host and i != me else {})})", "\"link\": p[\"token\"]} if i != me else {})})"),
    ("M125", "nobody under way is planned again from the start", "groups.py",
     "if trip and any(p[\"done\"] for p in trip[\"people\"].values()):", "if False:"),
    ("M126", "trips are deleted when their day ends", "groups.py", "if g[\"expires\"] <= now]:", "if False]:"),
    ("M127", "only the organiser plans and changes the group", "groups.py", "        if me != group[\"organiser\"]:", "        if False:"),
    ("M128", "a trip cannot start in the past", "web.py", "        if gone and not self.replay:", "        if False:"),
    ("M129", "an old line check is not known, never clear", "line_status.py",
     "if now - v[0] <= (self.LIVE_KEEP if k == \"live\" else self.PLANNED_KEEP)}", "if True}"),
    ("M130", "a closure counts only along its stretch and direction", "line_status.py",
     "a in at and b in at and at[a] < at[b]", "a in at or b in at"),
    ("M131", "planned works count only on their own days", "line_status.py", "            if planned and not _overlaps(s, day):", "            if False:"),
    ("M132", "one address cannot start trips without limit", "web.py", "            if len(times) >= LIMITS[kind]:", "            if False:"),
    ("M133", "the memory check is safe while another request is planned (Windows)", "routing/budget.py",
     "        m = _Memory(cb=ctypes.sizeof(_Memory))",
     "        own = type(\"own\", (_Memory,), {})\n"
     "        _k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(own), ctypes.c_ulong]\n"
     "        m = own(cb=ctypes.sizeof(own))"),
    ("M134", "a station change time never shortens a published rule", "ingestion/london.py",
     "if PROVENANCE_PRECEDENCE[e.provenance] < PROVENANCE_PRECEDENCE[\"tfl_station_values\"] and e.board_after_sec >= sec:", "if False:"),
    ("M135", "a change nothing describes gets the cautious time", "ingestion/london.py",
     "if apart and e.provenance == \"hub_interchange_policy\":", "if False:"),
    ("M136", "a prediction carries its margin", "ingestion/change_times.py", "found.append((p, self.margin,", "found.append((p, 0,"),
    ("M137", "an old value is not trusted alone at a rebuilt station", "ingestion/change_times.py",
     "(exact is None or complex_ in self.rebuilt)", "exact is None"),
    ("M138", "a few timings can only lengthen a change", "ingestion/change_times.py",
     "(n >= RAISE_FROM and (best is None or sec > sum(best[:2])))", "n >= RAISE_FROM"),
    ("M139", "tapping through a plan at home is not a timing", "groups.py", "            if abs(self._clock() - due) > 1800:", "            if False:"),
    ("M140", "one person times a change once", "groups.py", " or step in part.get(\"timed\", []):", ":"),
    ("M141", "changes are not timed in practice", "web.py", "if self.replay or self.timings is None:", "if self.timings is None:"),
]


def run_suite(src: Path, tests: Path) -> tuple[bool, str]:
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(src), str(tests)]))
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(tests)],
                          capture_output=True, text=True, env=env, timeout=600)
    failed = [ln.split(" (")[0].split(": ", 1)[-1] for ln in proc.stderr.splitlines()
              if ln.startswith(("FAIL:", "ERROR:"))]
    return proc.returncode == 0, ", ".join(failed[:4])


def main() -> None:
    # Optional mutation ids rerun a subset and merge it into the saved results
    chosen = [m for m in MUTATIONS if len(sys.argv) < 2 or m[0] in sys.argv[1:]]
    # Every target is checked before the long run starts
    for mid, _, rel, old, _ in chosen:
        if (ROOT / "src" / "unison" / rel).read_text(encoding="utf-8").count(old) != 1:
            raise SystemExit(f"{mid}: target text not found exactly once in {rel}")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        tests = work / "tests"
        shutil.copytree(ROOT / "tests", tests)
        # Engineering 4.5 tests read the registered pools and ledger of Experiment 17 beside tests/
        shutil.copytree(ROOT / "experiments/17_engineering_4_5", work / "experiments/17_engineering_4_5",
                        ignore=shutil.ignore_patterns("results", "__pycache__"))
        ok, _ = run_suite(ROOT / "src", tests)
        if not ok:
            raise SystemExit("the unmutated suite fails; fix it before mutating")

        def attempt(mutation: tuple) -> dict:
            mid, rule, rel, old, new = mutation
            src = work / f"src_{mid}"
            shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
            target = src / "unison" / rel
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise SystemExit(f"{mid}: target text not found exactly once in {rel}")
            target.write_text(text.replace(old, new), encoding="utf-8")
            passed, failing = run_suite(src, tests)
            print(f"{mid} {'killed  ' if not passed else 'SURVIVED'} {rule}" + (f"  [{failing}]" if failing else ""),
                  flush=True)
            shutil.rmtree(src)
            return {"id": mid, "rule": rule, "file": rel, "killed": not passed, "failing_tests": failing}

        # Each mutation has its own copy of the source and its own process. `failing_tests` shows whether
        # the intended test failed, not one that ran out of time on a busy machine.
        with ThreadPoolExecutor(int(os.environ.get("MUTATION_WORKERS", "1"))) as pool:
            results = list(pool.map(attempt, chosen))
    out = HERE / "results/mutations.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if len(chosen) < len(MUTATIONS) and out.exists():
        rerun = {r["id"] for r in results}
        kept = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))["mutations"] if r["id"] not in rerun}
        kept.update({r["id"]: r for r in results})
        results = [kept[m[0]] for m in MUTATIONS if m[0] in kept]
    out.write_text(json.dumps({"killed": sum(r["killed"] for r in results), "total": len(results),
                               "mutations": results}, indent=2), encoding="utf-8")
    print(f"{sum(r['killed'] for r in results)}/{len(results)} killed. Saved {out}")


if __name__ == "__main__":
    main()
