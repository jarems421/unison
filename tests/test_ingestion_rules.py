"""Ingestion rules that change routing results: timetable supersession, transfer-source
precedence, walking estimates and station-centred access."""

from __future__ import annotations

import unittest

from unison.ingestion.london import (
    TransferPolicy,
    access_stops_near,
    wire_london_transfers,
)
from unison.ingestion.txc import TxcDocument, resolve_superseded_documents, txc_family
from unison.models import Stop, StopCall, TimetableGraph, TransferEdge, Trip


def _doc(label: str, start: str, end: str, departures: list[int]) -> TxcDocument:
    trips = tuple(
        Trip(f"{label}-{d}", "2026-12-18", "R", "Circle", "underground", "TfL",
             (StopCall(1, "A", d, d), StopCall(2, "B", d + 120, d + 120)))
        for d in departures
    )
    return TxcDocument(label, txc_family(label), "underground", start, end, trips, {})


class SupersessionTests(unittest.TestCase):
    def test_family_name_from_tfl_file(self) -> None:
        self.assertEqual(txc_family("tfl_1-CIR-_-y05-400210.xml"), "1-CIR-_")
        self.assertEqual(txc_family("tfl_60-242-N-y05-19.xml"), "60-242-N")

    def test_date_specific_version_replaces_base_instead_of_doubling(self) -> None:
        base = _doc("tfl_1-CIR-_-y05-400210.xml", "2026-12-11", "2027-12-23", [0, 600, 1200])
        variant = _doc("tfl_1-CIR-_-y05-6266101.xml", "2026-12-16", "2026-12-18", [0, 600, 1260])
        kept, notes = resolve_superseded_documents([base, variant])
        self.assertEqual([d.source_label for d in kept], [variant.source_label])
        self.assertEqual(len(notes), 1)
        self.assertIn("2 identical in the kept version", notes[0])

    def test_equal_periods_are_both_kept_as_possibly_complementary(self) -> None:
        a = _doc("tfl_45-1-_-y05-51595.xml", "2026-12-11", "2027-12-23", [0])
        b = _doc("tfl_45-1-_-y05-51596.xml", "2026-12-11", "2027-12-23", [300])
        kept, notes = resolve_superseded_documents([a, b])
        self.assertEqual(len(kept), 2)
        self.assertEqual(notes, [])

    def test_different_families_never_supersede_each_other(self) -> None:
        day = _doc("tfl_60-242-_-y05-26.xml", "2026-12-18", "2026-12-18", [0])
        night = _doc("tfl_60-242-N-y05-19.xml", "2026-12-11", "2027-12-23", [3600])
        kept, _ = resolve_superseded_documents([day, night])
        self.assertEqual(len(kept), 2)


class TransferWiringTests(unittest.TestCase):
    def _graph(self) -> TimetableGraph:
        g = TimetableGraph("w", "2026-12-18")
        # Two platforms of one National Rail station, a nearby bus stop, a distant bus stop
        g.add_stop(Stop("9100XP1", "X P1", 51.5000, -0.1000, "rail", parent_station="910GX"))
        g.add_stop(Stop("9100XP2", "X P2", 51.5001, -0.1001, "rail", parent_station="910GX"))
        g.add_stop(Stop("490BUS1", "X Bus", 51.5020, -0.1000, "bus"))  # ~222 m north
        g.add_stop(Stop("490FAR", "Far Bus", 51.5100, -0.1000, "bus"))  # ~1.1 km
        return g

    def test_published_minimum_beats_faster_default(self) -> None:
        g = self._graph()
        g.add_transfer(TransferEdge("9100XP1", "9100XP2", 600, 600, "feed_transfer_rule", "published"))
        wire_london_transfers(g, TransferPolicy())
        edge = next(e for e in g.transfers_from["9100XP1"] if e.to_stop_id == "9100XP2")
        self.assertEqual((edge.min_seconds, edge.certainty), (600, "published"))

    def test_inter_station_fixed_link_is_floored_at_platform_estimate(self) -> None:
        """gb.zip lists Waterloo -> Waterloo East as a 60 s walk; platform to platform takes longer."""
        g = self._graph()
        g.add_stop(Stop("9100YP1", "Y P1", 51.5030, -0.1000, "rail", parent_station="910GY"))  # ~334 m
        g.add_transfer(TransferEdge("9100XP1", "9100YP1", 60, 60, "feed_transfer_rule", "uncertain"))
        policy = TransferPolicy()
        wire_london_transfers(g, policy)
        edge = next(e for e in g.transfers_from["9100XP1"] if e.to_stop_id == "9100YP1")
        self.assertEqual(edge.provenance, "feed_transfer_rule")
        self.assertGreaterEqual(edge.min_seconds, policy.walk_seconds(330, rail_ends=2))

    def test_street_walk_is_uncertain_and_includes_station_access(self) -> None:
        g = self._graph()
        policy = TransferPolicy(station_access_sec=180)
        wire_london_transfers(g, policy)
        edge = next(e for e in g.transfers_from["9100XP1"] if e.to_stop_id == "490BUS1")
        self.assertEqual(edge.certainty, "uncertain")
        self.assertEqual(edge.min_seconds, policy.walk_seconds(edge.distance_m, rail_ends=1))
        self.assertGreater(edge.min_seconds, 180)
        self.assertFalse(any(e.to_stop_id == "490FAR" for e in g.transfers_from["9100XP1"]))

    def test_rail_platforms_join_their_stations_interchange_complex(self) -> None:
        """Engineering 3 (West Brompton): rail platforms carry no hub code, only their parent
        station does. They must still get the complex's interchange, not a street walk with
        two station-access penalties, and the sensitivity delta must shift it."""
        g = self._graph()
        g.add_stop(Stop("910GX", "X", 51.5000, -0.1000, "hub", hub_id="HUBX"))
        g.add_stop(Stop("9400ZZLUX1", "X Underground", 51.5003, -0.1003, "underground",
                        parent_station="940GZZLUX", hub_id="HUBX"))
        wire_london_transfers(g, TransferPolicy())
        edge = next(e for e in g.transfers_from["9400ZZLUX1"] if e.to_stop_id == "9100XP1")
        self.assertEqual((edge.provenance, edge.min_seconds), ("hub_interchange_policy", 300))
        g2 = self._graph()
        g2.add_stop(Stop("910GX", "X", 51.5000, -0.1000, "hub", hub_id="HUBX"))
        g2.add_stop(Stop("9400ZZLUX1", "X Underground", 51.5003, -0.1003, "underground",
                         parent_station="940GZZLUX", hub_id="HUBX"))
        wire_london_transfers(g2, TransferPolicy(interchange_delta_sec=60))
        shifted = next(e for e in g2.transfers_from["9400ZZLUX1"] if e.to_stop_id == "9100XP1")
        self.assertEqual(shifted.min_seconds, 360)

    def test_tfl_planner_allowance_replaces_defaults_but_never_a_published_rule(self) -> None:
        """Engineering 3 survey: a walk TfL showed outranks Unison's default between the platforms
        serving the observed lines only, never a published rule; an upper bound only shortens."""
        g = self._graph()
        g.add_stop(Stop("9100XP3", "X P3", 51.5002, -0.1002, "rail", parent_station="910GX"))
        for name, stop in (("A", "9100XP1"), ("B", "9100XP2"), ("C", "9100XP3")):
            g.add_trip(Trip(name, "2026-12-18", name, name, "national-rail", "t",
                            (StopCall(1, stop, 0, 0), StopCall(2, "490FAR", 600, 600))))
        g.add_transfer(TransferEdge("9100XP1", "9100XP3", 240, 240, "feed_transfer_rule", "published"))
        g.planner_interchanges = {("walk", "910GX", "910GX", "a", "b"): 420,   # TfL showed a 7-minute walk
                                  ("bound", "910GX", "910GX", "a", "c"): 119,  # made within a 1-minute gap
                                  ("bound", "910GX", "910GX", "b", "c"): 900}  # longer than the default
        wire_london_transfers(g, TransferPolicy())
        to = {e.to_stop_id: e for e in g.transfers_from["9100XP1"]}
        self.assertEqual((to["9100XP2"].provenance, to["9100XP2"].min_seconds), ("tfl_planner_model", 420))
        self.assertEqual((to["9100XP3"].provenance, to["9100XP3"].min_seconds), ("feed_transfer_rule", 240))
        back = {e.to_stop_id: e for e in g.transfers_from["9100XP2"]}
        self.assertEqual(back["9100XP1"].provenance, "hub_interchange_policy")  # B -> A not observed
        # A bound never lengthens a shorter Unison default
        self.assertEqual((back["9100XP3"].provenance, back["9100XP3"].min_seconds), ("hub_interchange_policy", 180))

    def test_osm_walking_rule_adds_a_fixed_term(self) -> None:
        """Engineering 3: path = 1.2 x straight line + 30 m (OSM fit), at the policy's speed."""
        from unison.ingestion.london import CALIBRATED_POLICY, ENGINEERING1_POLICY
        self.assertEqual(CALIBRATED_POLICY.walk_seconds(200, 0), 216)  # (240 + 30) / 1.25
        self.assertEqual(TransferPolicy().walk_seconds(200, 0), 216)   # the default is the same policy
        self.assertEqual(ENGINEERING1_POLICY.walk_seconds(200, 0), 208)  # Engineering 1: 200 x 1.3 / 1.25

    def test_station_centred_access_has_zero_walk_for_own_platforms(self) -> None:
        g = self._graph()
        access = {a.stop_id: a.walk_seconds for a in access_stops_near(g, 51.5000, -0.1000, TransferPolicy())}
        self.assertEqual(access["9100XP1"], 0)
        self.assertEqual(access["9100XP2"], 0)
        self.assertGreater(access["490BUS1"], 0)
        self.assertNotIn("490FAR", access)


if __name__ == "__main__":
    unittest.main()
