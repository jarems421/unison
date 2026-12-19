"""Unit tests for London PAYG whole-itinerary pricing, non-rolling Bus Hopper,
pink card-reader detection, unknown-fare honesty, and recommendation views."""

from __future__ import annotations

from dataclasses import replace
import unittest

from unison.fares import _evaluate_bus_hopper_pence, evaluate_journey_fare
from unison.models import (
    CollectivePlan,
    FareEstimate,
    IndividualJourney,
    RideAtom,
    RideLeg,
    SharedRideInterval,
    Stop,
    TimetableGraph,
    parse_hhmmss,
)
from unison.recommendations import categorise_collective_plans


class FaresAndRecommendationsTests(unittest.TestCase):
    def _make_fare_graph(self) -> TimetableGraph:
        g = TimetableGraph(graph_version="fare-v1", service_date="2026-12-18")
        g.add_stop(Stop("WCY", "White City", fare_zones=(2,), mode_hint="underground"))
        g.add_stop(Stop("SPB", "Shepherd's Bush", fare_zones=(2,), has_pink_validator=True, mode_hint="overground"))
        g.add_stop(Stop("BND", "Bond Street", fare_zones=(1,), mode_hint="underground"))
        g.add_stop(Stop("LBG", "London Bridge", fare_zones=(1,), mode_hint="national-rail"))
        g.add_stop(Stop("CWR", "Canada Water", fare_zones=(2,), has_pink_validator=True, mode_hint="overground"))
        g.add_stop(Stop("CLJ", "Clapham Junction", fare_zones=(2,), has_pink_validator=True, mode_hint="overground"))
        g.add_stop(Stop("PMR", "Peckham Rye", fare_zones=(2,), mode_hint="overground"))
        g.add_stop(Stop("DEP", "Deptford", fare_zones=(2,), mode_hint="national-rail"))
        g.add_stop(Stop("UNZONED", "Mystery Stop", fare_zones=(), mode_hint="national-rail"))
        return g

    def _leg(self, mode: str, u: str, v: str, t0: str, t1: str, tid: str = "T1") -> RideLeg:
        s0, s1 = parse_hhmmss(t0), parse_hhmmss(t1)
        atom = RideAtom("2026-12-18", tid, tid, 1, 2, u, v, s0, s1, mode, mode)
        return RideLeg(
            trip_id=tid,
            physical_run_id=tid,
            route_id=mode,
            line_name=mode,
            mode=mode,
            operator="TfL",
            from_stop_id=u,
            to_stop_id=v,
            from_seq=1,
            to_seq=2,
            departure_sec=s0,
            arrival_sec=s1,
            atoms=(atom,),
        )

    def test_hopper_non_rolling_60_minute_window(self) -> None:
        """05-fares.md §2: 0 & 59m => 185p; 0 & 61m => 370p; 0, 45m & 80m => 370p (non-rolling!)."""
        self.assertEqual(_evaluate_bus_hopper_pence([0, 59 * 60]), 185)
        self.assertEqual(_evaluate_bus_hopper_pence([0, 61 * 60]), 370)
        self.assertEqual(_evaluate_bus_hopper_pence([0, 45 * 60, 80 * 60]), 370)

    def test_continuing_rider_not_double_charged_and_pink_reader_flagged(self) -> None:
        g = self._make_fare_graph()
        # 1. White City -> Bond St -> Canada Water -> Peckham Rye (Off-Peak 19:32): £3.10 whole path
        j_z1_tfl = IndividualJourney(
            "A",
            parse_hhmmss("19:30:00"),
            parse_hhmmss("19:32:00"),
            parse_hhmmss("20:17:00"),
            (
                self._leg("underground", "WCY", "BND", "19:32:00", "19:44:00", "C1"),
                self._leg("underground", "BND", "CWR", "19:49:00", "20:02:00", "J1"),
                self._leg("overground", "CWR", "PMR", "20:05:00", "20:17:00", "W1"),
            ),
        )
        f1 = evaluate_journey_fare(g, j_z1_tfl)
        self.assertEqual(f1.amount_pence, 310)

        # 2. Orbital Zone-1 avoidance via Shepherd's Bush & Clapham Junction: £2.20 + Pink Reader
        j_orbital = IndividualJourney(
            "A",
            parse_hhmmss("19:30:00"),
            parse_hhmmss("19:51:00"),
            parse_hhmmss("20:30:00"),
            (
                self._leg("overground", "SPB", "CLJ", "19:51:00", "20:05:00", "M1"),
                self._leg("overground", "CLJ", "PMR", "20:15:00", "20:30:00", "W2"),
            ),
        )
        f_orb = evaluate_journey_fare(g, j_orbital)
        self.assertEqual(f_orb.amount_pence, 220)
        self.assertTrue(f_orb.requires_pink_validator)
        self.assertIn("Clapham Junction", f_orb.pink_validator_stops)

        # 3. Mixed Tube + National Rail via London Bridge: £5.10 off-peak
        j_mixed = IndividualJourney(
            "B",
            parse_hhmmss("19:30:00"),
            parse_hhmmss("19:32:00"),
            parse_hhmmss("20:12:00"),
            (
                self._leg("underground", "WCY", "BND", "19:32:00", "19:44:00", "C1"),
                self._leg("underground", "BND", "LBG", "19:49:00", "19:58:00", "J1"),
                self._leg("national-rail", "LBG", "DEP", "20:06:00", "20:12:00", "SE1"),
            ),
        )
        # Engineering 4 (review R5): mixed fares are point to point; one corridor's quote no longer
        # prices every mixed zones 1-2 journey, only the station pair it was quoted for
        self.assertIsNone(evaluate_journey_fare(g, j_mixed).amount_pence)
        g.add_stop(Stop("940GZZLUWCY", "White City", fare_zones=(2,), mode_hint="underground"))
        g.add_stop(Stop("910GDEPTFD", "Deptford", fare_zones=(2,), mode_hint="national-rail"))
        quoted = replace(j_mixed, steps=(self._leg("underground", "940GZZLUWCY", "BND", "19:32:00", "19:44:00", "C1"),
                                         j_mixed.steps[1],
                                         self._leg("national-rail", "LBG", "910GDEPTFD", "20:06:00", "20:12:00", "SE1")))
        fare = evaluate_journey_fare(g, quoted)
        self.assertEqual((fare.amount_pence, fare.confidence), (510, "official_route_quote"))

    def test_unknown_fare_never_wins_cheapest_category(self) -> None:
        g = self._make_fare_graph()
        j_unknown = IndividualJourney(
            "A",
            0,
            0,
            1800,
            (self._leg("national-rail", "WCY", "UNZONED", "19:30:00", "20:00:00"),),
        )
        f_unk = evaluate_journey_fare(g, j_unknown)
        self.assertIsNone(f_unk.amount_pence)
        self.assertEqual(f_unk.confidence, "partial_or_unknown")

        j_known = IndividualJourney(
            "A",
            0,
            0,
            1800,
            (self._leg("underground", "WCY", "BND", "19:30:00", "20:00:00"),),
            fare=FareEstimate(310, "verified_tariff", "test"),
        )
        j_unk_priced = IndividualJourney(
            "A", 0, 0, 1700, j_unknown.steps, fare=f_unk
        )
        iv = SharedRideInterval(("A", "B"), "T1", ("T1",), "Line", "underground", "WCY", "BND", 0, 1200, 1200)
        p_known = CollectivePlan({"A": j_known, "B": j_known}, {"A": j_known, "B": j_known}, (iv,), ())
        p_unk = CollectivePlan({"A": j_unk_priced, "B": j_known}, {"A": j_known, "B": j_known}, (iv,), ())

        by_cat, _ = categorise_collective_plans([p_unk, p_known])
        self.assertEqual(by_cat["Cheapest"].journeys, p_known.journeys)
        self.assertTrue(by_cat["Cheapest"].all_fares_known)


if __name__ == "__main__":
    unittest.main()
