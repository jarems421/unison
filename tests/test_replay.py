"""The independent replay must reject every corrupted journey and accept valid ones.

Mutations follow the Engineering 2 brief: omitted transfers, impossible clocks, wrong
platforms, false stay-seated flags, missing set-down rights, invalid shared intervals and
incorrect destinations. Valid change, through-ride and stay-seated journeys must pass.
"""

from __future__ import annotations

from dataclasses import replace
import unittest

from unison.models import (
    AccessStop,
    CollectivePlan,
    InSeatLink,
    IndividualJourney,
    OnboardState,
    SharedRideInterval,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TransferLeg,
    TravellerRequest,
    Trip,
)
from unison.recommendations import extract_shared_intervals_and_events
from unison.routing.individual import build_ride_leg
from unison.validation import replay_journey, replay_plan


def network() -> TimetableGraph:
    g = TimetableGraph("replay", "2026-12-18")
    for s in ("O", "X", "X2", "Y", "D", "E"):
        g.add_stop(Stop(s, s, fare_zones=(2,)))
    g.add_trip(Trip("T1", "2026-12-18", "R", "L1", "underground", "T",
                    (StopCall(1, "O", 0, 0), StopCall(2, "X", 600, 600))))
    g.add_trip(Trip("T2", "2026-12-18", "R", "L2", "underground", "T",
                    (StopCall(1, "X2", 900, 900), StopCall(2, "D", 1500, 1500))))
    # Through train: T3 continues as T4 at Y; nobody may alight or board at the boundary
    g.add_trip(Trip("T3", "2026-12-18", "R", "L3", "national-rail", "T",
                    (StopCall(1, "O", 0, 0), StopCall(2, "Y", 600, 600, pickup_allowed=False, dropoff_allowed=False))))
    g.add_trip(Trip("T4", "2026-12-18", "R", "L3", "national-rail", "T",
                    (StopCall(1, "Y", 660, 660, pickup_allowed=False, dropoff_allowed=False), StopCall(2, "E", 1200, 1200))))
    g.add_in_seat_link(InSeatLink("T3", 2, "T4", 1, "continuation"))
    g.add_transfer(TransferEdge("X", "X2", 180, 180, "hub_interchange_policy", "assumed"))
    return g


def req(dest: str = "D", ready: int = 0, **kw) -> TravellerRequest:
    return TravellerRequest("A", (AccessStop("O"),), (AccessStop(dest),), ready, **kw)


class ReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g = network()
        tr = self.g.trips
        self.l1 = build_ride_leg(self.g, tr["T1"], 0, 1)
        self.l2 = build_ride_leg(self.g, tr["T2"], 0, 1)
        self.xfer = TransferLeg("transfer", "X", "X2", 600, 780, 180, 180, "hub_interchange_policy", "assumed")
        self.change = IndividualJourney("A", 0, 0, 1500, (self.l1, self.xfer, self.l2))

    def ok(self, j: IndividualJourney, r: TravellerRequest | None = None) -> None:
        res = replay_journey(self.g, r or req(), j)
        self.assertTrue(res.ok, res.reasons)

    def bad(self, j: IndividualJourney, needle: str, r: TravellerRequest | None = None) -> None:
        res = replay_journey(self.g, r or req(), j)
        self.assertFalse(res.ok)
        self.assertTrue(any(needle in x for x in res.reasons), res.reasons)

    # --- valid journeys ---------------------------------------------------------------

    def test_valid_change_passes_and_reports_tight_margin(self) -> None:
        res = replay_journey(self.g, req(), self.change)
        self.assertTrue(res.ok, res.reasons)
        self.assertEqual(res.tightest_connection, (120, "X2", "assumed"))

    def test_valid_through_ride_passes_despite_no_set_down_at_the_boundary(self) -> None:
        tr = self.g.trips
        j = IndividualJourney("A", 0, 0, 1200, (build_ride_leg(self.g, tr["T3"], 0, 1),
                                                build_ride_leg(self.g, tr["T4"], 0, 1, True)))
        self.ok(j, req("E"))

    # --- mutations that must be rejected ------------------------------------------------

    def test_omitted_transfer(self) -> None:
        self.bad(IndividualJourney("A", 0, 0, 1500, (self.l1, self.l2)), "without alighting")

    def test_disconnected_rides_from_the_review_probe(self) -> None:
        """Review R2: O->X then Y->D with no X->Y edge was accepted by the old audit."""
        g = TimetableGraph("r2", "2026-12-18")
        for s in "OXYD":
            g.add_stop(Stop(s, s))
        g.add_trip(Trip("first", "2026-12-18", "a", "a", "underground", "t", (StopCall(1, "O", 0, 0), StopCall(2, "X", 100, 100))))
        g.add_trip(Trip("second", "2026-12-18", "b", "b", "underground", "t", (StopCall(1, "Y", 101, 101), StopCall(2, "D", 200, 200))))
        legs = (build_ride_leg(g, g.trips["first"], 0, 1), build_ride_leg(g, g.trips["second"], 0, 1))
        res = replay_journey(g, req(), IndividualJourney("A", 0, 0, 200, legs))
        self.assertFalse(res.ok)
        # and inserting a transfer leg the graph does not have is also rejected
        fake = TransferLeg("transfer", "X", "Y", 100, 101, 1, 1)
        res = replay_journey(g, req(), IndividualJourney("A", 0, 0, 200, (legs[0], fake, legs[1])))
        self.assertTrue(any("no transfer X->Y" in x for x in res.reasons), res.reasons)

    def test_impossible_clock_transfer_shorter_than_the_graph_minimum(self) -> None:
        short = replace(self.xfer, end_sec=650, min_required_seconds=50, walk_seconds=50)
        self.bad(IndividualJourney("A", 0, 0, 1500, (self.l1, short, self.l2)), "below the graph")

    def test_leg_times_must_match_the_timetable(self) -> None:
        self.bad(IndividualJourney("A", 0, 0, 1500, (self.l1, self.xfer, replace(self.l2, departure_sec=880))),
                 "times differ")

    def test_wrong_platform(self) -> None:
        wrong = replace(self.xfer, to_stop_id="Y")
        self.bad(IndividualJourney("A", 0, 0, 1500, (self.l1, wrong, self.l2)), "no transfer X->Y")

    def test_false_stay_seated_flag(self) -> None:
        self.bad(IndividualJourney("A", 0, 0, 1500, (self.l1, replace(self.l2, in_seat_from_previous=True))),
                 "no stay-aboard link")

    def test_missing_set_down_right(self) -> None:
        tr = self.g.trips
        # Alighting from T3 at Y where set-down is forbidden, then pretending to change
        j = IndividualJourney("A", 0, 0, 1200, (build_ride_leg(self.g, tr["T3"], 0, 1),
                                                TransferLeg("transfer", "Y", "Y", 600, 660, 0, 60),
                                                build_ride_leg(self.g, tr["T4"], 0, 1)))
        self.bad(j, "set-down is not allowed", req("E"))

    def test_incorrect_destination(self) -> None:
        self.bad(self.change, "destination", req("E"))

    def test_claimed_arrival_must_equal_replayed_arrival(self) -> None:
        self.bad(replace(self.change, arrival_sec=1400), "differs from claimed")

    def test_departing_before_ready(self) -> None:
        self.bad(self.change, "before the traveller is ready", req(ready=30))

    def test_prohibited_change(self) -> None:
        self.g.prohibited_transfers.add(("X", "X2"))
        self.bad(self.change, "prohibited")

    # --- travellers already aboard --------------------------------------------------------

    def test_onboard_journey_must_start_on_the_current_vehicle(self) -> None:
        r = TravellerRequest("A", (), (AccessStop("D"),), 50, onboard=OnboardState("T1", 2))
        self.ok(replace(self.change, ready_time_sec=50, leave_origin_sec=50, started_aboard=True), r)
        other = IndividualJourney("A", 50, 50, 1500, (replace(self.l2),), started_aboard=True)
        self.bad(other, "not the vehicle", r)
        self.bad(replace(self.change, ready_time_sec=50, leave_origin_sec=50), "started aboard", r)


class PlanReplayTests(unittest.TestCase):
    def test_invalid_shared_interval_and_wrong_accompanied_total(self) -> None:
        g = network()
        tr = g.trips
        a = IndividualJourney("A", 0, 0, 1500, (build_ride_leg(g, tr["T1"], 0, 1),
                                                TransferLeg("transfer", "X", "X2", 600, 780, 180, 180,
                                                            "hub_interchange_policy", "assumed"),
                                                build_ride_leg(g, tr["T2"], 0, 1)))
        b = IndividualJourney("B", 0, 0, 1200, (build_ride_leg(g, tr["T3"], 0, 1),
                                                build_ride_leg(g, tr["T4"], 0, 1, True)))
        reqs = {"A": req(), "B": TravellerRequest("B", (AccessStop("O"),), (AccessStop("E"),), 0)}
        iv, ev = extract_shared_intervals_and_events(g, {"A": a, "B": b})
        honest = CollectivePlan({"A": a, "B": b}, {"A": a, "B": b}, iv, ev)
        self.assertTrue(replay_plan(g, reqs, honest).ok)
        fake_iv = SharedRideInterval(("A", "B"), "T1", ("T1",), "L1", "underground", "O", "X", 0, 600, 600)
        lie = CollectivePlan({"A": a, "B": b}, {"A": a, "B": b}, (fake_iv,), ev)
        rep = replay_plan(g, reqs, lie)
        self.assertFalse(rep.ok)
        self.assertTrue(any("not ridden together" in x for x in rep.reasons), rep.reasons)


if __name__ == "__main__":
    unittest.main()
