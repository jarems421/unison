"""Generalised Collective Routing Engine (`GRP-01–15`, `OPT-01–14`).

Supports all four origin/destination combinations (1->1, 1->k, k->1 staggered join,
M->N mixed/crossing subgroups), group sizes 2..12, strict companion & escort
constraints, minimal conflict explanations, and run-conditioned candidate recovery.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations, product
import time

from unison.fares import evaluate_journey_fare
from unison.models import (
    CollectivePlan,
    CollectiveResult,
    CompanionConstraint,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TravellerRequest,
)
from unison.recommendations import (
    balanced_score,
    categorise_collective_plans,
    extract_shared_intervals_and_events,
    filter_pareto_plans,
)
from unison.routing.exact import (
    INF,
    Aboard,
    TravellerBounds,
    origin_states,
    traveller_bounds,
)
from unison.routing.individual import CompiledTimetableIndex, find_individual_journeys
from unison.routing.split_tree import SplitTreeSolver
from unison.validation import revisits_station


def _start_states(index: CompiledTimetableIndex, req: TravellerRequest) -> list:
    if req.onboard is None:
        return origin_states(req.origins, req.ready_time_sec)
    trip = index.graph.trips.get(req.onboard.trip_id)
    if trip is None:
        return []
    for idx, call in enumerate(trip.calls):
        if call.seq == req.onboard.next_call_seq and idx > 0:
            return [Aboard(trip.trip_id, idx - 1)]
    return []


def _priced(graph: TimetableGraph, j: IndividualJourney, req: TravellerRequest) -> IndividualJourney:
    return IndividualJourney(
        traveller_id=j.traveller_id,
        ready_time_sec=j.ready_time_sec,
        leave_origin_sec=j.leave_origin_sec,
        arrival_sec=j.arrival_sec,
        steps=j.steps,
        fare=evaluate_journey_fare(graph, j, req),
    )


def _split_tree_eligible(travellers: tuple[TravellerRequest, ...]) -> bool:
    first = travellers[0]
    return 2 <= len(travellers) <= 4 and all(
        t.onboard is None and t.origins == first.origins and t.ready_time_sec == first.ready_time_sec
        for t in travellers
    )


def _satisfies_constraint(
    journeys: dict[str, IndividualJourney],
    graph: TimetableGraph,
    constraint: CompanionConstraint,
) -> bool:
    members = set(constraint.traveller_ids)
    if not members.issubset(journeys.keys()):
        return False

    # Count seconds during which ALL members of `constraint.traveller_ids` ride the exact same physical run
    atom_counts: dict[tuple[str, int, int], tuple[int, str]] = {}
    member_Presence: dict[tuple[str, int, int], set[str]] = {}
    for tid in members:
        for atom in journeys[tid].ride_atoms:
            key = (atom.physical_run_id, atom.departure_sec, atom.arrival_sec)
            atom_counts[key] = (atom.duration_sec, atom.to_stop_id)
            member_Presence.setdefault(key, set()).add(tid)

    shared_keys = [k for k, present in member_Presence.items() if present == members]
    shared_sec = sum(atom_counts[k][0] for k in shared_keys)
    if shared_sec < constraint.min_shared_sec:
        return False

    if constraint.mode == "escort_to_destination" and constraint.escorted_traveller_id:
        escorted = journeys[constraint.escorted_traveller_id]
        escorted_rides = [s for s in escorted.steps if isinstance(s, RideLeg)]
        if not escorted_rides:
            return False
        final_hub = graph.hub_or_parent(escorted_rides[-1].to_stop_id)
        # Require at least one shared atom arriving at the escorted person's final transit hub
        arrives_together_at_dest = any(
            graph.hub_or_parent(atom_counts[k][1]) == final_hub
            for k in shared_keys
        )
        if not arrives_together_at_dest:
            return False

    return True


def _diagnose_minimal_conflicts(
    menus: dict[str, list[IndividualJourney]],
    graph: TimetableGraph,
    constraints: tuple[CompanionConstraint, ...],
) -> tuple[str, ...]:
    """Identify which strict companion constraints cannot be satisfied within detour bounds (`GRP-11`)."""
    explanations: list[str] = []
    for c in constraints:
        members = c.traveller_ids
        sub_menus = [menus.get(m, []) for m in members]
        if any(not sm for sm in sub_menus):
            explanations.append(
                f"Strict companion requirement for {members} failed: one or more members have no feasible journey."
            )
            continue
        # Test pairwise / subset compatibility directly
        possible = False
        if len(members) == 2:
            m0, m1 = members
            atoms0 = {
                (a.physical_run_id, a.departure_sec, a.arrival_sec): a
                for j in menus[m0]
                for a in j.ride_atoms
            }
            atoms1 = {
                (a.physical_run_id, a.departure_sec, a.arrival_sec): a
                for j in menus[m1]
                for a in j.ride_atoms
            }
            common = set(atoms0) & set(atoms1)
            if common:
                for j0 in menus[m0]:
                    for j1 in menus[m1]:
                        if _satisfies_constraint({m0: j0, m1: j1}, graph, c):
                            possible = True
                            break
                    if possible:
                        break
        else:
            for combo in product(*sub_menus):
                jmap = dict(zip(members, combo))
                if _satisfies_constraint(jmap, graph, c):
                    possible = True
                    break

        if not possible:
            explanations.append(
                f"Cannot satisfy {c.mode} requirement for {', '.join(members)} within current detour limits; "
                f"relaxing detour allowance or removing this companion lock will restore feasible plans."
            )

    if not explanations and len(constraints) >= 2:
        explanations.append(
            "Each companion constraint is individually satisfiable, but their combination conflicts across travellers; "
            "relax at least one companion lock."
        )
    return tuple(explanations)


def _solve_large_group_dp(
    traveller_order: list[str],
    menus: dict[str, list[IndividualJourney]],
    baselines: dict[str, IndividualJourney],
    graph: TimetableGraph,
    constraints: tuple[CompanionConstraint, ...],
    objective: str = "balanced",
) -> dict[str, IndividualJourney] | None:
    """Compressed occupancy Dynamic Programming for larger groups k <= 12 (`06-solvers.md` §2.1).

    Tracks occupancy capped at 2 over the universe of shared RideAtoms (`0`, `1`, `>=2`),
    pruning atoms no longer reachable by remaining travellers so memory stays bounded.
    """
    # Universe of RideAtoms appearing in >= 2 travellers' menus
    atom_holders: dict[tuple[str, int, int], set[str]] = {}
    atom_dur: dict[tuple[str, int, int], int] = {}
    for tid in traveller_order:
        for j in menus[tid]:
            for a in j.ride_atoms:
                key = (a.physical_run_id, a.departure_sec, a.arrival_sec)
                atom_holders.setdefault(key, set()).add(tid)
                atom_dur[key] = a.duration_sec

    shared_universe = sorted(k for k, holders in atom_holders.items() if len(holders) >= 2)
    atom_to_idx = {k: idx for idx, k in enumerate(shared_universe)}
    m = len(shared_universe)

    # Last layer index where each atom can still appear
    pos_of = {tid: pos for pos, tid in enumerate(traveller_order)}
    last_layer = [
        max(pos_of[t] for t in atom_holders[k])
        for k in shared_universe
    ]

    # Precompute active atom indices per layer
    # State key: tuple of occupancies (0, 1, 2) for atoms active after layer `layer_idx`
    active_after: list[list[int]] = []
    for layer_idx in range(len(traveller_order)):
        active_after.append([a_idx for a_idx in range(m) if last_layer[a_idx] > layer_idx])

    init_active = [a_idx for a_idx in range(m) if last_layer[a_idx] >= 0]
    # Map active atom index -> slot in state tuple
    prev_active: list[int] = []
    states: dict[tuple[int, ...], tuple[float, tuple[int, ...]]] = {(): (0.0, ())}

    for layer_idx, tid in enumerate(traveller_order):
        prev_slot = {a_idx: s for s, a_idx in enumerate(prev_active)}
        next_active = active_after[layer_idx]
        next_states: dict[tuple[int, ...], tuple[float, tuple[int, ...]]] = {}
        base_arr = baselines[tid].arrival_sec
        base_fare = (
            baselines[tid].fare.amount_pence
            if (baselines[tid].fare and baselines[tid].fare.amount_pence is not None)
            else 0
        )

        for occ_tuple, (cur_score, choice_indices) in states.items():
            for j_idx, j in enumerate(menus[tid]):
                delay_sec = max(0, j.arrival_sec - base_arr)
                j_atoms = {
                    atom_to_idx[(a.physical_run_id, a.departure_sec, a.arrival_sec)]
                    for a in j.ride_atoms
                    if (a.physical_run_id, a.departure_sec, a.arrival_sec) in atom_to_idx
                }

                inc_shared_sec = 0
                for a_idx in j_atoms:
                    occ = occ_tuple[prev_slot[a_idx]] if a_idx in prev_slot else 0
                    # Telescoping passenger-seconds increment: 0 -> 0, 1 -> 2*d, >=2 -> d (`06-solvers.md`)
                    d = atom_dur[shared_universe[a_idx]]
                    inc_shared_sec += (0, 2 * d, d)[occ]

                cur_fare = (
                    j.fare.amount_pence
                    if (j.fare and j.fare.amount_pence is not None)
                    else (base_fare + 9999 if objective == "cheapest" else base_fare)
                )
                if objective == "max_together":
                    delta_score = float(inc_shared_sec) - 0.05 * delay_sec
                elif objective == "fastest":
                    delta_score = -float(delay_sec) + 0.05 * inc_shared_sec
                elif objective == "cheapest":
                    delta_score = -float(cur_fare) * 10.0 + 0.1 * inc_shared_sec - 0.2 * delay_sec
                else:
                    delta_score = float(inc_shared_sec) - 1.2 * float(delay_sec) - 0.5 * (cur_fare - base_fare)

                new_occ = []
                for a_idx in next_active:
                    old_v = occ_tuple[prev_slot[a_idx]] if a_idx in prev_slot else 0
                    new_v = min(2, old_v + (1 if a_idx in j_atoms else 0))
                    new_occ.append(new_v)
                nkey = tuple(new_occ)
                nscore = cur_score + delta_score
                if nkey not in next_states or nscore > next_states[nkey][0]:
                    next_states[nkey] = (nscore, choice_indices + (j_idx,))

        # Cap beam only if astronomical (> 25,000 states) to remain safe on memory
        if len(next_states) > 25000:
            top_items = sorted(next_states.items(), key=lambda kv: kv[1][0], reverse=True)[:25000]
            next_states = dict(top_items)
        states = next_states
        prev_active = next_active

    for _, choices in sorted(states.values(), key=lambda v: v[0], reverse=True):
        jmap = {
            traveller_order[idx]: menus[traveller_order[idx]][c_idx]
            for idx, c_idx in enumerate(choices)
        }
        if all(_satisfies_constraint(jmap, graph, c) for c in constraints):
            return jmap
    return None


def plan_collective_journey(
    index: CompiledTimetableIndex,
    travellers: tuple[TravellerRequest, ...],
    companion_constraints: tuple[CompanionConstraint, ...] = (),
    horizon_padding_sec: int = 7200,
    max_changes: int = 4,
    cartesian_exact_limit: int = 12000,
    use_split_tree: bool = True,
    menu_search: str = "auto",
) -> CollectiveResult:
    """Plan coordinated journeys across `travellers` (size 1..12, all 4 O/D patterns).

    Baselines, deadlines and viable connections come from exact connection scans
    (`routing.exact`). Candidate plans come from the per-traveller menu search below
    and, when every traveller shares one origin and readiness time (k <= 4), also from
    the exact split-tree solver; their union is Pareto-filtered before categorisation.

    `menu_search`: "auto" skips the heuristic menu search when the split-tree solver
    covers the request shape (Experiment 04 found the menu adds no non-dominated plan
    there and costs up to ~80 s), "always" runs both (used for validation), "never"
    runs only the split-tree solver and falls back to the menu if it is not applicable.
    """
    t_start = time.perf_counter()
    graph = index.graph

    # Step 1: exact earliest arrival, detour deadline, profile and viable connections per traveller
    bounds: dict[str, TravellerBounds] = {}
    earliest_arr: dict[str, int] = {}
    viable_atoms_by_traveller: dict[str, set[tuple[str, int, int]]] = {}
    viable_conns_by_traveller: dict[str, list] = {}
    for req in travellers:
        dest = {d.stop_id: d.walk_seconds for d in req.destinations}
        b = traveller_bounds(index, req.traveller_id, _start_states(index, req), dest,
                             req.ready_time_sec, req.max_detour_sec, horizon_padding_sec)
        if b.baseline is None:
            return CollectiveResult(
                status="unreachable_traveller",
                graph_version=graph.graph_version,
                service_date=graph.service_date,
                baselines={},
                recommended_by_category={},
                alternatives=(),
                fallback_separate={},
                conflicts=(f"Traveller {req.traveller_id} cannot reach destination within horizon.",),
            )
        bounds[req.traveller_id] = b
        earliest_arr[req.traveller_id] = b.earliest_arrival
        conns = [index.connections_fwd[pos] for pos in sorted(b.viable)]
        viable_conns_by_traveller[req.traveller_id] = conns
        viable_atoms_by_traveller[req.traveller_id] = {
            (c.physical_run_id, c.atom.from_seq, c.atom.to_seq) for c in conns
        }

    if len(travellers) == 1:
        req = travellers[0]
        best = _priced(graph, bounds[req.traveller_id].baseline, req)  # type: ignore[arg-type]
        plan = CollectivePlan(
            journeys={req.traveller_id: best},
            baselines={req.traveller_id: best},
            shared_intervals=(),
            events=(),
            categories=("Fastest", "Balanced"),
            explanation="Single-traveller earliest-arrival itinerary.",
            source="exact",
        )
        return CollectiveResult(
            status="ok",
            graph_version=graph.graph_version,
            service_date=graph.service_date,
            baselines={req.traveller_id: best},
            recommended_by_category={"Balanced": plan, "Fastest": plan},
            alternatives=(plan,),
            fallback_separate={req.traveller_id: best},
        )

    req_by_id = {r.traveller_id: r for r in travellers}
    baselines: dict[str, IndividualJourney] = {
        t: _priced(graph, b.baseline, req_by_id[t]) for t, b in bounds.items()  # type: ignore[arg-type]
    }
    split_tree_ok = use_split_tree and _split_tree_eligible(travellers)
    # Strict companion / escort constraints use the menu search's escort-aware candidates
    # and its conflict diagnosis; the split-tree solver is not validated for them.
    run_menu = (
        menu_search == "always"
        or not split_tree_ok
        or bool(companion_constraints)
        or menu_search not in ("auto", "never")
    )
    menus: dict[str, list[IndividualJourney]] = {}
    menu_gap_sec: dict[str, int] = {}
    candidate_plans: list[CollectivePlan] = []
    search_mode = "menu_skipped"
    shared_viable_atoms: set[tuple[str, int, int]] = set()
    menu_product = 0
    if run_menu:
        # Step 2: Intersect Viable RideAtoms Across Travellers to Discover All Shareable Runs
        atom_frequency: Counter[tuple[str, int, int]] = Counter()
        for aset in viable_atoms_by_traveller.values():
            for ak in aset:
                atom_frequency[ak] += 1

        shared_viable_atoms = {ak for ak, cnt in atom_frequency.items() if cnt >= 2}
        candidate_shared_runs_by_traveller: dict[str, list[str]] = {}
        run_shared_duration: Counter[str] = Counter()
        for phys_id, tids in index.trips_by_physical_run.items():
            for tid in tids:
                tr = graph.trips[tid]
                for idx in range(len(tr.calls) - 1):
                    ak = (phys_id, tr.calls[idx].seq, tr.calls[idx + 1].seq)
                    if ak in shared_viable_atoms:
                        run_shared_duration[phys_id] += (
                            tr.calls[idx + 1].arrival_sec - tr.calls[idx].departure_sec
                        )

        for req in travellers:
            my_runs = {ak[0] for ak in (viable_atoms_by_traveller[req.traveller_id] & shared_viable_atoms)}
            ranked_runs = sorted(my_runs, key=lambda r: -run_shared_duration[r])[:18]
            candidate_shared_runs_by_traveller[req.traveller_id] = ranked_runs

        # Step 3: Build Enriched Candidate Menu per Traveller (Baselines + Ties + Fare Diversity + Run-Anchored!)
        has_escort = any(c.mode == "escort_to_destination" for c in companion_constraints)
        for req in travellers:
            tid = req.traveller_id
            deadline = earliest_arr[tid] + req.max_detour_sec
            v_slice = viable_conns_by_traveller[tid]

            # 3a. Unconstrained individual journeys (retaining earliest ties + Zone-1-free options)
            base_candidates = find_individual_journeys(
                index=index,
                req=req,
                max_arrival_sec=deadline,
                max_changes=max_changes,
                slack_sec=min(req.max_detour_sec, 420),
                shared_atoms_bonus=None,
                allow_hub_revisit=False,
                connections_slice=v_slice,
            )
            # 3b. Shared-atom-guided search (surfaces multi-leg shared trunks automatically)
            guided_candidates = (
                find_individual_journeys(
                    index=index,
                    req=req,
                    max_arrival_sec=deadline,
                    max_changes=max_changes,
                    slack_sec=req.max_detour_sec,
                    shared_atoms_bonus=shared_viable_atoms,
                    allow_hub_revisit=has_escort,
                    connections_slice=v_slice,
                )
                if shared_viable_atoms
                else []
            )

            # 3c. Explicit Run-Conditioned queries for top candidate shared physical runs
            # Guarantees recovery of individually Pareto-dominated shared services (`02-code-and-reuse.md`)!
            anchored_candidates: list[IndividualJourney] = []
            existing_runs = {
                s.physical_run_id
                for j in (base_candidates + guided_candidates)
                for s in j.steps
                if isinstance(s, RideLeg)
            }
            for phys_run in candidate_shared_runs_by_traveller[tid]:
                if phys_run in existing_runs and not has_escort:
                    continue
                forced = find_individual_journeys(
                    index=index,
                    req=req,
                    max_arrival_sec=deadline,
                    max_changes=max_changes,
                    slack_sec=req.max_detour_sec,
                    shared_atoms_bonus=shared_viable_atoms,
                    required_physical_run_id=phys_run,
                    allow_hub_revisit=has_escort,
                    connections_slice=v_slice,
                )
                anchored_candidates.extend(forced[:3])

            # Merge, deduplicate, and price whole-path itineraries
            merged: dict[tuple, IndividualJourney] = {}
            for j in base_candidates + guided_candidates + anchored_candidates:
                sig = (
                    tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)),
                    j.arrival_sec,
                )
                prev = merged.get(sig)
                if prev is None or j.leave_origin_sec > prev.leave_origin_sec:
                    priced = IndividualJourney(
                        traveller_id=j.traveller_id,
                        ready_time_sec=j.ready_time_sec,
                        leave_origin_sec=j.leave_origin_sec,
                        arrival_sec=j.arrival_sec,
                        steps=j.steps,
                        fare=evaluate_journey_fare(graph, j, req),
                    )
                    merged[sig] = priced

            menu_list = sorted(
                merged.values(),
                key=lambda j: (
                    j.arrival_sec,
                    j.vehicle_changes,
                    -j.leave_origin_sec,
                    j.fare.amount_pence if (j.fare and j.fare.amount_pence is not None) else 99999,
                ),
            )
            baselines[tid] = _priced(graph, bounds[tid].baseline, req)  # type: ignore[arg-type]
            menu_earliest = min((j.arrival_sec for j in base_candidates), default=INF)
            menu_gap_sec[tid] = menu_earliest - baselines[tid].arrival_sec

            # Keep bounded diverse menu per traveller (preserving all earliest ties + shared-atom options + lowest-fare)
            if len(menu_list) > 24:
                earliest_ties = [j for j in menu_list if j.arrival_sec == baselines[tid].arrival_sec]
                cheapest_opts = sorted(
                    [j for j in menu_list if j.fare and j.fare.amount_pence is not None],
                    key=lambda j: (j.fare.amount_pence, j.arrival_sec),  # type: ignore[arg-type]
                )[:4]
                shared_rich = sorted(
                    menu_list,
                    key=lambda j: (
                        -sum(
                            a.duration_sec
                            for a in j.ride_atoms
                            if (a.physical_run_id, a.from_seq, a.to_seq) in shared_viable_atoms
                        ),
                        j.arrival_sec,
                    ),
                )[:14]
                keep_map = {
                    (tuple((s.trip_id, s.from_seq, s.to_seq) for s in j.steps if isinstance(s, RideLeg)), j.arrival_sec): j
                    for j in (earliest_ties + cheapest_opts + shared_rich)
                }
                menu_list = list(keep_map.values())
            menus[tid] = menu_list

        # Step 4: Joint Multi-Traveller Coordination (Exact Cartesian Frontier or Compressed Occupancy DP)
        t_ids = [r.traveller_id for r in travellers]
        menu_product = 1
        for tid in t_ids:
            menu_product *= max(1, len(menus[tid]))

        search_mode = "exact_menu_cartesian"

        if menu_product <= cartesian_exact_limit:
            for combo in product(*(menus[tid] for tid in t_ids)):
                jmap = dict(zip(t_ids, combo))
                if not all(_satisfies_constraint(jmap, graph, c) for c in companion_constraints):
                    continue
                intervals, events = extract_shared_intervals_and_events(graph, jmap)
                candidate_plans.append(
                    CollectivePlan(
                        journeys=jmap,
                        baselines=baselines,
                        shared_intervals=intervals,
                        events=events,
                        source="menu",
                    )
                )
        else:
            search_mode = "compressed_occupancy_dp"
            # Place constrained travellers first so DP prunes infeasible branches early
            constrained_first = []
            for c in companion_constraints:
                for m in c.traveller_ids:
                    if m not in constrained_first:
                        constrained_first.append(m)
            for tid in t_ids:
                if tid not in constrained_first:
                    constrained_first.append(tid)

            seen_assignments: set[tuple] = set()
            for obj in ("balanced", "fastest", "cheapest", "max_together"):
                sol = _solve_large_group_dp(
                    traveller_order=constrained_first,
                    menus=menus,
                    baselines=baselines,
                    graph=graph,
                    constraints=companion_constraints,
                    objective=obj,
                )
                if sol is not None:
                    sig = tuple(
                        (
                            tid,
                            sol[tid].arrival_sec,
                            tuple((s.trip_id, s.from_seq, s.to_seq) for s in sol[tid].steps if isinstance(s, RideLeg)),
                        )
                        for tid in t_ids
                    )
                    if sig not in seen_assignments:
                        seen_assignments.add(sig)
                        intervals, events = extract_shared_intervals_and_events(graph, sol)
                        candidate_plans.append(
                            CollectivePlan(
                                journeys=sol,
                                baselines=baselines,
                                shared_intervals=intervals,
                                events=events,
                                source="menu",
                            )
                        )

    menu_plan_count = len(candidate_plans)
    exact_plan_count = 0
    exact_status = "not_applicable"
    if split_tree_ok:
        st_res = SplitTreeSolver(index, travellers, precomputed_bounds=bounds).solve()
        exact_status = st_res.status
        if st_res.consistency_errors:
            exact_status += f" ({len(st_res.consistency_errors)} reconstruction mismatches)"
        for ep in st_res.plans:
            jmap = {t: _priced(graph, j, req_by_id[t]) for t, j in ep.journeys.items()}
            if not all(_satisfies_constraint(jmap, graph, c) for c in companion_constraints):
                continue
            intervals, events = extract_shared_intervals_and_events(graph, jmap)
            candidate_plans.append(
                CollectivePlan(journeys=jmap, baselines=baselines, shared_intervals=intervals,
                               events=events, source="split_tree")
            )
            exact_plan_count += 1
        search_mode = "exact_split_tree" if search_mode == "menu_skipped" else search_mode + "+exact_split_tree"

    candidate_plans = _merge_identical_plans(candidate_plans)
    # Product rule (founder, Round 1): no doubling back unless it is genuinely faster. A plan
    # is dropped if a traveller revisits a station while their own earliest route does not.
    backtracking_base = {t for t, j in baselines.items() if revisits_station(graph, j)}
    before = len(candidate_plans)
    candidate_plans = [
        p for p in candidate_plans
        if not any(revisits_station(graph, j) and t not in backtracking_base for t, j in p.journeys.items())
    ]
    dropped_backtracks = before - len(candidate_plans)
    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    diagnostics: dict[str, int | float | str] = {
        "menu_plans": menu_plan_count,
        "split_tree_plans": exact_plan_count,
        "split_tree_status": exact_status,
        "dropped_backtracking_plans": dropped_backtracks,
        **{f"menu_missed_earliest_sec_{t}": gap for t, gap in menu_gap_sec.items() if gap},
        "search_mode": search_mode,
        "shared_viable_atoms": len(shared_viable_atoms),
        "menu_product_size": menu_product,
        "candidate_plans_evaluated": len(candidate_plans),
        "elapsed_ms": elapsed_ms,
    }

    if not candidate_plans and companion_constraints:
        conflicts = _diagnose_minimal_conflicts(menus, graph, companion_constraints)
        return CollectiveResult(
            status="infeasible_constraints",
            graph_version=graph.graph_version,
            service_date=graph.service_date,
            baselines=baselines,
            recommended_by_category={},
            alternatives=(),
            fallback_separate=baselines,
            conflicts=conflicts,
            search_diagnostics=diagnostics,
        )

    frontier = filter_pareto_plans(candidate_plans)
    by_category, ranked_shared = categorise_collective_plans(frontier)
    not_worth_it = bool(by_category) and balanced_score(by_category["Balanced"]) <= 0
    if not_worth_it:
        diagnostics["best_balanced_score"] = round(balanced_score(by_category["Balanced"]), 1)

    if not by_category or not_worth_it:
        # GRP-12: Explain clearly that no worthwhile shared journey exists and return fastest separate routes
        return CollectiveResult(
            status="no_worthwhile_shared_route",
            graph_version=graph.graph_version,
            service_date=graph.service_date,
            baselines=baselines,
            recommended_by_category={},
            alternatives=ranked_shared if not_worth_it else (),
            fallback_separate=baselines,
            frontier=tuple(frontier),
            conflicts=(
                (
                    "Shared options exist but each costs more than it gives under the provisional Balanced "
                    "rule; returning fastest separate journeys (shared options listed as alternatives)."
                )
                if not_worth_it
                else (
                    "No shared riding of at least 5 continuous minutes exists within the detour allowances; "
                    "returning fastest separate journeys."
                ),
            ),
            search_diagnostics=diagnostics,
        )

    return CollectiveResult(
        status="ok",
        graph_version=graph.graph_version,
        service_date=graph.service_date,
        baselines=baselines,
        recommended_by_category=by_category,
        alternatives=ranked_shared,
        fallback_separate=baselines,
        search_diagnostics=diagnostics,
        frontier=tuple(frontier),
    )


def _merge_identical_plans(plans: list[CollectivePlan]) -> list[CollectivePlan]:
    """Collapse plans whose travellers ride exactly the same legs, recording every source."""
    merged: dict[tuple, CollectivePlan] = {}
    for p in plans:
        key = tuple(
            (t, p.journeys[t].arrival_sec,
             tuple((s.trip_id, s.from_seq, s.to_seq) for s in p.journeys[t].steps if isinstance(s, RideLeg)))
            for t in sorted(p.journeys)
        )
        prev = merged.get(key)
        if prev is None:
            merged[key] = p
        elif p.source not in prev.source.split("+"):
            merged[key] = CollectivePlan(
                journeys=prev.journeys, baselines=prev.baselines, shared_intervals=prev.shared_intervals,
                events=prev.events, categories=prev.categories, explanation=prev.explanation,
                source=f"{prev.source}+{p.source}",
            )
    return list(merged.values())
