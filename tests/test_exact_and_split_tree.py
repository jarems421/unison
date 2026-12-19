"""Exactness checks for `routing.exact` and `routing.split_tree` on seeded random timetables.

Every claim of exactness in those modules is checked here against exhaustive
enumeration (`routing.oracle`), which applies no dominance pruning at all.
"""

from __future__ import annotations

import random
import unittest

from unison.models import (
    AccessStop,
    InSeatLink,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TravellerRequest,
    Trip,
)
from unison.routing.exact import (
    INF,
    Aboard,
    ReadyAt,
    build_arrival_profile,
    compact,
    forward_earliest,
    origin_states,
)
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.routing.split_tree import merge_same_trip_legs, solve_split_tree
from unison.validation import replay_journey, replay_plan

SEEDS = range(40)


def random_graph(seed: int, n_stops: int = 7, n_trips: int = 14, rich: bool = False) -> TimetableGraph:
    """Seeded random timetable. `rich` adds what the plain generator lacks (review): pick-up
    and set-down restrictions, stay-aboard links (continuations, divisions, joins) and
    transfers whose walking time differs from their minimum."""
    rng = random.Random(seed)
    g = TimetableGraph(graph_version=f"rand-{seed}", service_date="2026-12-18")
    stops = [f"S{i}" for i in range(n_stops)]
    for s in stops:
        g.add_stop(Stop(s, s, fare_zones=(2,)))
    for t in range(n_trips):
        k = rng.randint(2, 4)
        seq = rng.sample(stops, k)
        clock = rng.randrange(0, 50) * 60
        calls = []
        for i, s in enumerate(seq):
            dwell = rng.choice((0, 0, 60))
            pick = drop = True
            if rich and 0 < i < k - 1:
                pick, drop = rng.choice(((True, True), (True, True), (False, True), (True, False)))
            calls.append(StopCall(i + 1, s, clock, clock + dwell, pick, drop))
            clock += dwell + rng.randint(2, 9) * 60
        g.add_trip(Trip(f"T{t}", "2026-12-18", f"R{t}", f"L{t}", "underground", "TEST", tuple(calls)))
    for _ in range(n_stops):
        u, v = rng.sample(stops, 2)
        m = rng.randint(1, 5) * 60
        w = m - rng.choice((0, 0, 30, 60)) if rich else m
        g.add_transfer(TransferEdge(u, v, m, max(0, w), "street_walk_estimate", "uncertain"))
    for s in stops:
        g.add_transfer(TransferEdge(s, s, 60, 0, "same_platform", "verified"))
    if rich:
        trips = list(g.trips.values())
        for a in trips:
            for b in trips:
                if a is b:
                    continue
                for j, ca in enumerate(a.calls):
                    for k, cb in enumerate(b.calls[:-1]):
                        if ca.stop_id == cb.stop_id and 0 <= cb.departure_sec - ca.arrival_sec <= 300                                 and (j == len(a.calls) - 1 or k == 0) and rng.random() < 0.5:
                            kind = "continuation" if j == len(a.calls) - 1 and k == 0 else (
                                "division" if k == 0 else "join")
                            g.add_in_seat_link(InSeatLink(a.trip_id, ca.seq, b.trip_id, cb.seq, kind))
    return g


class ExactScanTests(unittest.TestCase):
    def test_forward_earliest_matches_exhaustive_enumeration(self) -> None:
        compared = 0
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 1000)
            o, d = rng.sample(sorted(g.stops), 2)
            req = TravellerRequest("X", (AccessStop(o),), (AccessStop(d),), 0)
            brute = enumerate_all_feasible_journeys(idx, req, 4 * 3600, max_changes=8, allow_hub_revisit=True)
            expected = min((j.arrival_sec for j in brute), default=INF)
            res = forward_earliest(idx, "X", origin_states(req.origins, 0), {d: 0}, 0)
            self.assertEqual(res.arrival_sec, expected, f"seed {seed}")
            if res.journey is not None:
                compared += 1
                self.assertEqual(res.journey.arrival_sec, expected)
                # A walk along a change edge from the origin is a valid journey (review R1)
                self.assertTrue(replay_journey(g, req, res.journey).ok, f"seed {seed}")
        self.assertGreater(compared, 10)

    def test_fewest_rides_at_earliest_arrival_matches_exhaustive_enumeration(self) -> None:
        from unison.routing.exact import fewest_rides_journey
        from unison.validation import replay_journey

        checked = 0
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 1000)
            o, d = rng.sample(sorted(g.stops), 2)
            req = TravellerRequest("X", (AccessStop(o),), (AccessStop(d),), 0)
            brute = enumerate_all_feasible_journeys(idx, req, 4 * 3600, max_changes=8, allow_hub_revisit=True)
            if not brute:
                continue
            target = min(j.arrival_sec for j in brute)
            want = min(sum(1 for x in j.steps if isinstance(x, RideLeg) and not x.in_seat_from_previous)
                       for j in brute if j.arrival_sec == target)
            got = fewest_rides_journey(idx, "X", origin_states(req.origins, 0), {d: 0}, 0, target)
            self.assertIsNotNone(got, f"seed {seed}")
            rides = sum(1 for x in got.steps if isinstance(x, RideLeg) and not x.in_seat_from_previous)
            self.assertEqual(rides, want, f"seed {seed} rich {rich}")
            self.assertLessEqual(got.arrival_sec, target)
            self.assertTrue(replay_journey(g, req, got).ok, f"seed {seed}")
            checked += 1
        self.assertGreater(checked, 30)

    def test_profile_agrees_with_forward_scan_from_every_state(self) -> None:
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            ct = compact(idx)
            d = sorted(g.stops)[seed % len(g.stops)]
            deadline = 4 * 3600
            prof = build_arrival_profile(idx, {d: 0}, 0, deadline)
            for s in sorted(g.stops):
                for t in (0, 600, 1500, 2700):
                    fwd = forward_earliest(idx, "X", [ReadyAt(s, t)], {d: 0}, t, reconstruct=False)
                    want = fwd.arrival_sec if fwd.arrival_sec <= deadline else INF
                    got = prof.from_state(ReadyAt(s, t))  # board at s, or take a change edge first
                    self.assertEqual(min(got, INF), want, f"seed {seed} stop {s} t {t}")
            for tid, trip in g.trips.items():
                for ci in range(len(trip.calls) - 1):
                    fwd = forward_earliest(idx, "X", [Aboard(tid, ci)], {d: 0}, trip.calls[ci].departure_sec,
                                           reconstruct=False)
                    want = fwd.arrival_sec if fwd.arrival_sec <= deadline else INF
                    got = prof.from_state(Aboard(tid, ci))
                    self.assertEqual(got, want, f"seed {seed} aboard {tid}@{ci}")


    def test_reachable_restricted_profile_agrees_on_every_reachable_state(self) -> None:
        """Engineering 4: traveller_bounds builds its profile over forward-reachable connections
        only; it must agree with the full profile on every state the traveller can reach."""
        from unison.routing.exact import traveller_bounds
        checked = 0
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            ct = compact(idx)
            rng = random.Random(seed + 1000)
            o, d = rng.sample(sorted(g.stops), 2)
            starts = origin_states((AccessStop(o),), 0)
            b = traveller_bounds(idx, "X", starts, {d: 0}, 0, 1800)
            if b.baseline is None:
                continue
            full = build_arrival_profile(idx, {d: 0}, 0, b.deadline)
            reach = forward_earliest(idx, "X", starts, {d: 0}, 0, scan_until_sec=b.deadline, reconstruct=False)
            for pos in ct.window(0, b.deadline):
                if reach.boarded_call.get(ct.trip[pos], INF) <= ct.call[pos]:
                    self.assertEqual(b.profile.aboard(pos), full.aboard(pos), f"seed {seed} pos {pos}")
                    checked += 1
            for st in starts:
                self.assertEqual(b.profile.from_state(st), full.from_state(st))
        self.assertGreater(checked, 500)

    def test_latest_ready_is_the_exact_threshold_of_at_stop(self) -> None:
        """Engineering 4: the split tree tests stop liveness as `t <= latest_ready(...)`; that is
        only exact if it matches `at_stop(s, t) <= limit` at every time."""
        checked = 0
        for seed in SEEDS:
            g = random_graph(seed, rich=True)
            idx = CompiledTimetableIndex.build(g)
            ct = compact(idx)
            d = sorted(g.stops)[seed % len(g.stops)]
            prof = build_arrival_profile(idx, {d: 60}, 0, 4000)
            for s in range(len(ct.stop_ids)):
                for limit in (900, 1500, 2600, 4000):
                    lr = prof.latest_ready(s, limit)
                    for t in range(0, 4000, 37):
                        self.assertEqual(prof.at_stop(s, t) <= limit, t <= lr, f"seed {seed} stop {s} t {t}")
                        checked += 1
        self.assertGreater(checked, 10000)


def _tree_outcomes(journeys_a, journeys_b, group_of) -> set[tuple[int, int, int]]:
    """(arrA, arrB, accompanied seconds) for every tree-shaped pair, by brute force."""
    out = set()
    for ja in journeys_a:
        for jb in journeys_b:
            aa, ab = list(ja.ride_atoms), list(jb.ride_atoms)
            k = 0
            while k < min(len(aa), len(ab)) and (aa[k].trip_id, aa[k].from_seq) == (ab[k].trip_id, ab[k].from_seq):
                k += 1
            if {(x.trip_id, x.from_seq) for x in aa[k:]} & {(x.trip_id, x.from_seq) for x in ab[k:]}:
                continue  # shared again after splitting: not a tree
            # Stations visited by the joint prefix, walks included: a walk from the origin
            # before the first boarding visits the origin (the solver's loop rule, review R1)
            visits: list[str] = []
            seen = 0
            for step in ja.steps:
                if seen >= k:
                    break
                if isinstance(step, RideLeg):
                    stops = []
                    for x in step.atoms:
                        if seen < k:
                            stops += [x.from_stop_id, x.to_stop_id]
                            seen += 1
                else:
                    stops = [x for x in (step.from_stop_id, step.to_stop_id) if x not in ("ORIGIN", "DESTINATION")]
                for s in stops:
                    if not visits or visits[-1] != group_of(s):
                        visits.append(group_of(s))
            if len(visits) != len(set(visits)):
                continue  # joint prefix revisits a station, excluded by the solver's loop rule
            shared = 2 * sum(x.duration_sec for x in aa[:k])
            out.add((ja.arrival_sec, jb.arrival_sec, shared))
    return out


def _pareto(points):
    pts = sorted(set(points))
    return {p for p in pts if not any(q != p and q[0] <= p[0] and q[1] <= p[1] and q[2] >= p[2] for q in pts)}


class SplitTreeExactnessTests(unittest.TestCase):
    def test_pair_frontier_equals_exhaustive_tree_frontier(self) -> None:
        nontrivial = 0
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, n_stops=6, n_trips=16, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 7)
            o, da, db = rng.sample(sorted(g.stops), 3)
            detour = 20 * 60
            trav = (
                TravellerRequest("A", (AccessStop(o),), (AccessStop(da),), 0, detour),
                TravellerRequest("B", (AccessStop(o),), (AccessStop(db),), 0, detour),
            )
            res = solve_split_tree(idx, trav, max_plans=500, forbid_backtracking=False)
            if res.status != "ok":
                continue
            self.assertEqual(res.consistency_errors, [], f"seed {seed}")
            reqs = {t.traveller_id: t for t in trav}
            for plan in res.plans:  # every returned plan must survive independent replay
                rep = replay_plan(g, reqs, plan)
                self.assertTrue(rep.ok, f"seed {seed} rich {rich}: {rep.reasons}")
            dl = {t: res.baselines[t].arrival_sec + detour for t in ("A", "B")}
            ja = [j for j in enumerate_all_feasible_journeys(idx, trav[0], dl["A"], max_changes=8,
                                                             allow_hub_revisit=True)]
            jb = [j for j in enumerate_all_feasible_journeys(idx, trav[1], dl["B"], max_changes=8,
                                                             allow_hub_revisit=True)]
            brute = _pareto(_tree_outcomes(ja, jb, g.hub_or_parent))
            got = _pareto(
                (p.journeys["A"].arrival_sec, p.journeys["B"].arrival_sec, p.accompanied_person_moving_sec)
                for p in res.plans
            )
            # The solver may report extra coincidental co-travel after a split, which only
            # improves a point; require that it reaches every brute-force Pareto point.
            for b in brute:
                self.assertTrue(
                    any(x[0] <= b[0] and x[1] <= b[1] and x[2] >= b[2] for x in got),
                    f"seed {seed}: missed {b}; solver {sorted(got)}",
                )
            if any(p[2] > 0 for p in brute):
                nontrivial += 1
        self.assertGreater(nontrivial, 8)

    def test_no_doubling_back_rule_reports_only_achievable_plans(self) -> None:
        """With the product rule on, nothing reported doubles back (unless the traveller's own
        earliest route does), every reported point is achievable by a non-backtracking pair,
        and the conservative bans lose only a minority of brute-force points."""
        from unison.validation import revisits_station

        reachable_total = missed_total = 0
        for seed in SEEDS:
            g = random_graph(seed, n_stops=6, n_trips=16)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 7)
            o, da, db = rng.sample(sorted(g.stops), 3)
            detour = 20 * 60
            trav = (
                TravellerRequest("A", (AccessStop(o),), (AccessStop(da),), 0, detour),
                TravellerRequest("B", (AccessStop(o),), (AccessStop(db),), 0, detour),
            )
            res = solve_split_tree(idx, trav, max_plans=500, forbid_backtracking=True)
            if res.status != "ok":
                continue
            exempt = {t for t, j in res.baselines.items() if revisits_station(g, j)}
            for p in res.plans:
                for t, j in p.journeys.items():
                    self.assertFalse(t not in exempt and revisits_station(g, j), f"seed {seed}")
            dl = {t: res.baselines[t].arrival_sec + detour for t in ("A", "B")}
            ok = lambda j: j.traveller_id in exempt or not revisits_station(g, j)  # noqa: E731
            ja = [j for j in enumerate_all_feasible_journeys(idx, trav[0], dl["A"], max_changes=8,
                                                             allow_hub_revisit=True) if ok(j)]
            jb = [j for j in enumerate_all_feasible_journeys(idx, trav[1], dl["B"], max_changes=8,
                                                             allow_hub_revisit=True) if ok(j)]
            brute_all = _tree_outcomes(ja, jb, g.hub_or_parent)
            brute = _pareto(brute_all)
            got = {(p.journeys["A"].arrival_sec, p.journeys["B"].arrival_sec, p.accompanied_person_moving_sec)
                   for p in res.plans}
            for x in got:  # achievable: some brute-force pair is at least as good
                self.assertTrue(any(b[0] <= x[0] and b[1] <= x[1] and b[2] >= x[2] for b in brute_all),
                                f"seed {seed}: unachievable {x}")
            for b in brute:
                reachable_total += 1
                if not any(x[0] <= b[0] and x[1] <= b[1] and x[2] >= b[2] for x in got):
                    missed_total += 1
        self.assertGreater(reachable_total, 20)
        self.assertLessEqual(missed_total, reachable_total // 4, f"missed {missed_total}/{reachable_total}")

    def test_staying_rider_keeps_one_leg_and_one_fare(self) -> None:
        """A rides O->S->DA on one train; B leaves at S. A's journey must be one ride leg."""
        g = TimetableGraph("stay", "2026-12-18")
        for s in ("O", "S", "DA", "DB"):
            g.add_stop(Stop(s, s, fare_zones=(2,)))
        g.add_trip(Trip("T1", "2026-12-18", "R", "Line", "overground", "T",
                        (StopCall(1, "O", 0, 0), StopCall(2, "S", 600, 660), StopCall(3, "DA", 1200, 1200))))
        g.add_trip(Trip("T2", "2026-12-18", "R2", "Branch", "overground", "T",
                        (StopCall(1, "S", 900, 900), StopCall(2, "DB", 1500, 1500))))
        idx = CompiledTimetableIndex.build(g)
        trav = (TravellerRequest("A", (AccessStop("O"),), (AccessStop("DA"),), 0, 600),
                TravellerRequest("B", (AccessStop("O"),), (AccessStop("DB"),), 0, 600))
        res = solve_split_tree(idx, trav)
        best = max(res.plans, key=lambda p: p.accompanied_person_moving_sec)
        a_rides = [s for s in best.journeys["A"].steps if isinstance(s, RideLeg)]
        self.assertEqual(len(a_rides), 1)
        self.assertEqual(best.journeys["A"].vehicle_changes, 0)
        self.assertEqual(best.accompanied_person_moving_sec, 2 * 600)

    def test_subgroups_may_set_off_separately_from_the_origin(self) -> None:
        """A and B share a line at no cost while C goes another way from the start.

        A shape that requires the whole group to ride together first misses this plan
        (found on the London four-traveller scenario, Experiment 04 S7)."""
        g = TimetableGraph("sub", "2026-12-18")
        for s in ("O", "M", "DA", "DB", "DC"):
            g.add_stop(Stop(s, s, fare_zones=(2,)))
        g.add_trip(Trip("AB", "2026-12-18", "R1", "Shared", "underground", "T",
                        (StopCall(1, "O", 0, 0), StopCall(2, "M", 600, 600), StopCall(3, "DA", 900, 900))))
        g.add_trip(Trip("B2", "2026-12-18", "R2", "Branch", "underground", "T",
                        (StopCall(1, "M", 700, 700), StopCall(2, "DB", 1000, 1000))))
        g.add_trip(Trip("C", "2026-12-18", "R3", "Other", "underground", "T",
                        (StopCall(1, "O", 0, 0), StopCall(2, "DC", 800, 800))))
        idx = CompiledTimetableIndex.build(g)
        trav = tuple(TravellerRequest(t, (AccessStop("O"),), (AccessStop(d),), 0, 600)
                     for t, d in (("A", "DA"), ("B", "DB"), ("C", "DC")))
        res = solve_split_tree(idx, trav)
        zero_delay = [p for p in res.plans if p.max_delay_sec == 0]
        self.assertTrue(zero_delay)
        self.assertEqual(max(p.accompanied_person_moving_sec for p in zero_delay), 2 * 600)

    def test_merge_same_trip_legs_joins_only_contiguous_same_trip(self) -> None:
        g = TimetableGraph("m", "2026-12-18")
        g.add_trip(Trip("T", "2026-12-18", "R", "L", "underground", "T",
                        (StopCall(1, "A", 0, 0), StopCall(2, "B", 60, 60), StopCall(3, "C", 120, 120))))
        from unison.routing.individual import build_ride_leg
        tr = g.trips["T"]
        merged = merge_same_trip_legs([build_ride_leg(g, tr, 0, 1), build_ride_leg(g, tr, 1, 2)])
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0].from_stop_id, merged[0].to_stop_id), ("A", "C"))
        self.assertEqual(len(merged[0].atoms), 2)


if __name__ == "__main__":
    unittest.main()
