"""Engineering 4.6: interchange reliability (docs/research/16-interchange-reliability.md).

The slower-walker policy scales walking-based change times only: published minimum connection
times and stay-aboard links are untouched, the typical-walker time is kept on every scaled edge and
carried into journeys, replay checks that claim against the graph, and a missed departure's
consequence is computed exactly from the timetable."""

from __future__ import annotations

from dataclasses import replace
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.ingestion.london import CALIBRATED_POLICY, RELIABLE_POLICY, wire_london_transfers
from unison.models import RideLeg, Stop, TimetableGraph, TransferEdge, TransferLeg
from unison.reliability import if_missed
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex
from unison.validation import replay_journey


def mini_graph() -> TimetableGraph:
    """Two Underground platforms of one station, a bus stop about 200 m away, and two rail
    platforms with a published minimum connection time between them."""
    g = TimetableGraph("mini", "2026-12-21")
    g.stops.update({
        "P1": Stop("P1", "Platform 1", 51.5000, -0.1000, "underground", parent_station="S"),
        "P2": Stop("P2", "Platform 2", 51.5001, -0.1000, "underground", parent_station="S"),
        "B1": Stop("B1", "Bus stop", 51.5018, -0.1000, "bus"),
        "N1": Stop("N1", "Rail 1", 51.6000, -0.1000, "rail", parent_station="R"),
        "N2": Stop("N2", "Rail 2", 51.6001, -0.1000, "rail", parent_station="R"),
    })
    g.add_transfer(TransferEdge("N1", "N2", 420, 420, "feed_transfer_rule", "published", notes="MCT"))
    return g


def edge(g: TimetableGraph, u: str, v: str) -> TransferEdge:
    return next(e for e in g.transfers_from[u] if e.to_stop_id == v)


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cal, self.rel = mini_graph(), mini_graph()
        wire_london_transfers(self.cal, CALIBRATED_POLICY)
        wire_london_transfers(self.rel, RELIABLE_POLICY)

    def test_walking_based_changes_are_scaled_and_keep_their_typical_time(self) -> None:
        for u, v in (("P1", "P2"), ("P1", "P1"), ("P1", "B1")):
            c, r = edge(self.cal, u, v), edge(self.rel, u, v)
            self.assertIsNone(c.typical_seconds, (u, v))  # calibrated: the minimum is the typical time
            self.assertGreater(r.min_seconds, c.min_seconds, (u, v))
            self.assertEqual(r.typical_seconds, c.min_seconds, (u, v))
            self.assertEqual((r.provenance, r.certainty), (c.provenance, c.certainty))
        self.assertEqual(edge(self.rel, "P1", "P2").min_seconds, 206)  # 180 s x 1.11 / 0.97, rounded up

    def test_published_rules_are_never_scaled(self) -> None:
        for g in (self.cal, self.rel):
            e = edge(g, "N1", "N2")
            self.assertEqual((e.min_seconds, e.provenance, e.typical_seconds), (420, "feed_transfer_rule", None))

    def test_the_calibrated_policy_keeps_its_version(self) -> None:
        self.assertEqual(CALIBRATED_POLICY.tag(), "acc180-stn180-pol:3b7a22a9")
        self.assertNotEqual(RELIABLE_POLICY.tag(), CALIBRATED_POLICY.tag())


def two_departures():
    """O -> X on t (arrives 200); X -> D on u1 (300, arrives 600) or u2 (900, arrives 1200)."""
    return fx({"t": ("OX", 100, 200), "u1": ("XD", 300, 600), "u2": ("XD", 900, 1200)}, ["OD"],
              changes=[("X", "X", 60, 60)])


class JourneyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g, self.travellers, _ = to_production(two_departures())
        edges = self.g.transfers_from["X"]
        self.g.transfers_from["X"] = [replace(e, typical_seconds=45) if e.to_stop_id == "X" else e for e in edges]
        self.index = CompiledTimetableIndex.build(self.g)
        self.res = plan_collective_journey(self.index, self.travellers)
        self.j = self.res.baselines["0"]

    def change(self):
        return next(s for s in self.j.steps if isinstance(s, TransferLeg) and s.kind == "transfer")

    def test_the_typical_time_travels_with_the_change_and_replay_checks_it(self) -> None:
        self.assertEqual(self.change().typical_seconds, 45)
        req = self.travellers[0]
        self.assertTrue(replay_journey(self.g, req, self.j, None, self.index.default_same_stop_transfer_sec).ok)
        steps = tuple(replace(s, typical_seconds=30) if s is self.change() else s for s in self.j.steps)
        bad = replace(self.j, steps=steps)
        rep = replay_journey(self.g, req, bad, None, self.index.default_same_stop_transfer_sec)
        self.assertFalse(rep.ok)
        self.assertTrue(any("typical" in x for x in rep.reasons))

    def test_a_missed_departure_costs_the_next_service(self) -> None:
        self.assertEqual(self.j.arrival_sec, 600)
        out = if_missed(self.index, self.res.frontier[0] if self.res.frontier else _solo(self.res), {"0": self.travellers[0]})
        (m,) = out["0"]
        self.assertEqual((m.stop_id, m.departure_sec, m.next_arrival_sec, m.delay_sec), ("X", 300, 1200, 600))


def _solo(res):
    from unison.models import CollectivePlan
    return CollectivePlan(dict(res.baselines), dict(res.baselines), (), ())


if __name__ == "__main__":
    unittest.main()
