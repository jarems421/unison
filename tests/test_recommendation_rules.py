"""Provisional Balanced rule vs the founder's elicited comparisons, and the plan audit.

The comparisons come from docs/product-discovery/03-optimisation-and-recommendations.md.
They are hypothetical and few, so passing them shows consistency, not calibration.
"""

from __future__ import annotations

from dataclasses import replace
import unittest

from unison.models import (
    CollectivePlan,
    FareEstimate,
    IndividualJourney,
    RideAtom,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferLeg,
    Trip,
)
from unison.recommendations import _balanced_utility, extract_shared_intervals_and_events

G = TimetableGraph("syn", "2026-12-18")
for _s in ("O", "M", "DA", "DB"):
    G.add_stop(Stop(_s, _s, fare_zones=(2,)))


def _leg(tid: str, u: str, v: str, t0: int, t1: int) -> RideLeg:
    atom = RideAtom("2026-12-18", tid, tid, 1, 2, u, v, t0, t1, "underground", tid)
    return RideLeg(trip_id=tid, physical_run_id=tid, route_id=tid, line_name=tid, mode="underground",
                   operator="T", from_stop_id=u, to_stop_id=v, from_seq=1, to_seq=2,
                   departure_sec=t0, arrival_sec=t1, atoms=(atom,))


def _journey(who: str, shared_min: int, dur_min: int, dest: str, fare: int, tag: str) -> IndividualJourney:
    steps = []
    if shared_min:
        steps.append(_leg("SHARED" + tag, "O", "M", 0, shared_min * 60))
    if dur_min > shared_min:
        steps.append(_leg(f"PRIV{who}{tag}", "M" if shared_min else "O", dest, shared_min * 60, dur_min * 60))
    return IndividualJourney(who, 0, 0, dur_min * 60, tuple(steps), FareEstimate(fare, "verified_tariff", "syn"))


def _plan(shared: int, dur_a: int, dur_b: int, base: int, fare: int = 310, tag: str = "") -> CollectivePlan:
    js = {"A": _journey("A", shared, dur_a, "DA", fare, tag), "B": _journey("B", shared, dur_b, "DB", fare, tag)}
    bl = {"A": _journey("A", 0, base, "DA", 310, "base"), "B": _journey("B", 0, base, "DB", 310, "base")}
    iv, ev = extract_shared_intervals_and_events(G, js)
    return CollectivePlan(js, bl, iv, ev)


def _choice(options: dict[str, CollectivePlan]) -> str:
    return max(options, key=lambda k: _balanced_utility(options[k]))


class FounderComparisonTests(unittest.TestCase):
    def test_example_b_small_equal_delay_for_near_complete_co_travel(self) -> None:
        options = {"A": _plan(0, 40, 40, 40, tag="a"), "B": _plan(30, 42, 42, 40, tag="b"),
                   "C": _plan(40, 45, 45, 40, tag="c")}
        self.assertEqual(_choice(options), "C")

    def test_example_c_ninety_pence_saving_for_five_minutes(self) -> None:
        options = {"A": _plan(30, 45, 45, 45, fare=310, tag="a"), "B": _plan(30, 50, 50, 45, fare=220, tag="b")}
        self.assertEqual(_choice(options), "B")

    @unittest.expectedFailure
    def test_example_a_prefers_zero_delay_route(self) -> None:
        """Known disagreement: Example A predates the founder's clarification of "additional
        time", and the provisional rule picks route B (35 shared, +3 for one traveller)."""
        options = {"A": _plan(25, 50, 50, 50, tag="a"), "B": _plan(35, 50, 53, 50, tag="b"),
                   "C": _plan(45, 58, 51, 50, tag="c"), "D": _plan(50, 64, 50, 50, tag="d")}
        self.assertEqual(_choice(options), "A")

    def test_example_a_still_rejects_the_fourteen_minute_detour(self) -> None:
        a, d = _plan(25, 50, 50, 50, tag="a"), _plan(50, 64, 50, 50, tag="d")
        self.assertGreater(_balanced_utility(a)[0], _balanced_utility(d)[0])


if __name__ == "__main__":
    unittest.main()
