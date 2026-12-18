"""Engineering 2.1: exhaustive comparisons on seeded random timetables.

* Fare-class masks: the masked earliest-arrival scan against exhaustive enumeration restricted
  to journeys whose every movement the mask allows. The oracle never rides a trip twice,
  which a mask can make necessary (leave before an excluded section, board again after it),
  so the scan may beat it only with such a journey.
* Sharing: the planner's interval and event extraction against the independent derivation in
  `validation.derive_sharing`, on random groups of enumerated journeys. Both follow
  `recommendations.SHARING_DEFINITION`; `replay_plan` requires them to agree exactly.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
import random
import unittest

from test_exact_and_split_tree import SEEDS, random_graph
from unison.models import AccessStop, CollectivePlan, RideLeg, TravellerRequest
from unison.recommendations import extract_shared_intervals_and_events
from unison.routing.exact import INF, fare_class_mask, forward_earliest, origin_states
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.validation import replay_journey, replay_plan


def zoned_graph(seed: int, rich: bool):
    # Denser than the default generator so that riding through an excluded section would
    # sometimes be the earliest path (the pre-2.1 defect, which needs a 4-call trip).
    g = random_graph(seed, n_stops=8, n_trips=24, rich=rich)
    rng = random.Random(seed + 50)
    for s in rng.sample(sorted(g.stops), 3):
        g.stops[s] = replace(g.stops[s], fare_zones=(1,))
    for tid in sorted(g.trips):
        g.trips[tid] = replace(g.trips[tid], mode=rng.choice(("underground", "bus", "national-rail")))
    return g


def allowed(g, name: str, atom) -> bool:
    mode = g.trips[atom.trip_id].mode
    if name == "tfl_only":
        return mode != "national-rail"
    zone1 = {s for s, st in g.stops.items() if st.fare_zones == (1,)}
    return mode in ("bus", "tram") or (atom.from_stop_id not in zone1 and atom.to_stop_id not in zone1)


class MaskedScanTests(unittest.TestCase):
    def test_masked_scan_against_exhaustive_enumeration(self) -> None:
        compared = beat_by_reboarding = 0
        for seed, rich, name in [(s, r, n) for s in SEEDS for r in (False, True) for n in ("avoid_zone_1", "tfl_only")]:
            g = zoned_graph(seed, rich)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 1000)
            for o, d in (rng.sample(sorted(g.stops), 2) for _ in range(6)):
                c, b = self.check(g, idx, name, o, d, f"seed {seed} rich {rich} {name} {o}->{d}")
                compared += c
                beat_by_reboarding += b
        self.assertGreater(compared, 400)

    def check(self, g, idx, name: str, o: str, d: str, label: str) -> tuple[int, int]:
        """(compared, scan beat the oracle by riding a trip twice)."""
        req = TravellerRequest("X", (AccessStop(o),), (AccessStop(d),), 0)
        brute = [j for j in enumerate_all_feasible_journeys(idx, req, 4 * 3600, max_changes=8, allow_hub_revisit=True)
                 if all(allowed(g, name, a) for a in j.ride_atoms)]
        expected = min((j.arrival_sec for j in brute), default=INF)
        res = forward_earliest(idx, "X", origin_states(req.origins, 0), {d: 0}, 0, ready_time_sec=0,
                               mask=fare_class_mask(idx, name))
        self.assertLessEqual(res.arrival_sec, expected, label)
        if res.journey is None:
            self.assertEqual(expected, INF, label)
            return 0, 0
        self.assertTrue(all(allowed(g, name, a) for a in res.journey.ride_atoms), label)
        rep = replay_journey(g, req, res.journey)
        self.assertTrue(rep.ok, (label, rep.reasons))
        if res.arrival_sec < expected:
            trips = Counter(s.trip_id for s in res.journey.steps if isinstance(s, RideLeg))
            self.assertGreater(max(trips.values()), 1, label)
            return 1, 1
        return 1, 0


class SharingAgreementTests(unittest.TestCase):
    def test_extraction_matches_independent_derivation(self) -> None:
        checked = with_events = 0
        for seed, rich in [(s, r) for s in SEEDS for r in (False, True)]:
            g = random_graph(seed, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 2000)
            pool = []
            stops = sorted(g.stops)
            for _ in range(6):
                o, d = rng.sample(stops, 2)
                req = TravellerRequest("X", (AccessStop(o),), (AccessStop(d),), 0)
                pool += [(req, j) for j in enumerate_all_feasible_journeys(idx, req, 4 * 3600, max_changes=3)]
            if len(pool) < 2:
                continue
            for _ in range(12):
                k = rng.randint(2, 4)
                first = rng.choice(pool)
                trips = {s.trip_id for s in first[1].steps if isinstance(s, RideLeg)}
                overlap = [p for p in pool if trips & {s.trip_id for s in p[1].steps if isinstance(s, RideLeg)}]
                picks = [first] + [rng.choice(overlap or pool) for _ in range(k - 1)]
                reqs, journeys = {}, {}
                for n, (r, j) in enumerate(picks):
                    t = f"P{n}"
                    reqs[t] = replace(r, traveller_id=t)
                    journeys[t] = replace(j, traveller_id=t)
                iv, ev = extract_shared_intervals_and_events(g, journeys)
                plan = CollectivePlan(journeys, journeys, iv, ev)
                rep = replay_plan(g, reqs, plan)
                self.assertTrue(rep.ok, (seed, rich, rep.reasons[:3]))
                checked += 1
                with_events += bool(ev)
        self.assertGreater(checked, 500)
        self.assertGreater(with_events, 100)


if __name__ == "__main__":
    unittest.main()
