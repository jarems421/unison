"""Engineering 4.5 P10: people riding the same two vehicles can change between them at the same call.

Found on London G20: Engineering 4's Balanced plan had B and C change from one bus to the next one
call later than the new plan, 86 s more of their longest uninterrupted ride with everything else
equal. The menu cap had kept only the earlier change point for B, and the combination step, whose
proxies do not price continuity, could not move both people at once."""

from __future__ import annotations

import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.models import RideLeg
from unison.routing import collective
from unison.routing.collective import _align_change_points, _change_point_siblings, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def two_vehicles(t_ox: int, d: int, u_yd: int) -> dict:
    """t runs O-X-Y and u runs X-Y-D; both people go O to D and can change at X or at Y. t and u take
    the same time from X to Y, so time together is equal either way; where they change decides the
    longest uninterrupted ride: at X max(t_ox, d + u_yd), at Y max(t_ox + d, u_yd)."""
    t = ("OXY", 100, 100 + t_ox, 100 + t_ox + d)
    u = ("XYD", 200 + t_ox, 200 + t_ox + d, 200 + t_ox + d + u_yd)
    return fx({"t": t, "u": u}, ["OD", "OD"], "XY")


def change_point(j) -> tuple[int, int] | None:
    """(call left on the first vehicle, call boarded on the second) for a two-ride journey. Calls are
    numbered from 1, so a change at X is (2, 1) and at Y (3, 2)."""
    rides = [x for x in j.steps if isinstance(x, RideLeg)]
    return (rides[0].to_seq, rides[1].from_seq) if len(rides) == 2 else None


class ChangePointTests(unittest.TestCase):
    def plan(self, raw, **kw):
        g, travellers, cons = to_production(raw)
        trace: dict = {}
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, trace=trace, **kw)
        return res, trace

    def test_both_change_where_the_longer_uninterrupted_ride_is(self) -> None:
        # one fixture where changing at X is better and one where Y is: whatever order the
        # combination meets the options in, one of them would pick the worse without alignment
        for (t_ox, d, u_yd), best in (((100, 200, 400), 600), ((400, 200, 100), 600)):
            with self.subTest(best_at="X" if t_ox < u_yd else "Y"):
                res, _ = self.plan(two_vehicles(t_ox, d, u_yd), use_split_tree=False, cartesian_exact_limit=0)
                p = res.recommended_by_category["Balanced"]
                self.assertEqual(p.longest_continuous_shared_sec, best)
                self.assertEqual(change_point(p.journeys["0"]), change_point(p.journeys["1"]))

    def test_siblings_of_a_kept_journey_join_and_nothing_else(self) -> None:
        res, trace = self.plan(two_vehicles(100, 200, 400), use_split_tree=False)
        raw = trace["raw"]["0"]
        at_x = next(j for j in raw if change_point(j) == (2, 1))
        siblings = _change_point_siblings([at_x], raw)
        self.assertEqual([change_point(j) for j in siblings], [(3, 2)])  # change at Y instead
        self.assertEqual(_change_point_siblings([at_x], raw, limit=0), [])
        self.assertEqual(_change_point_siblings(raw, raw), [])  # everything kept: nothing to add

    def test_alignment_moves_everyone_changing_together(self) -> None:
        res, trace = self.plan(two_vehicles(100, 200, 400), use_split_tree=False)
        menus = {t: [j for j in m if change_point(j)] for t, m in trace["raw"].items()}
        at = {(t, change_point(j)): j for t, m in menus.items() for j in m}
        both_y = {t: at[(t, (3, 2))] for t in menus}
        aligned = _align_change_points([both_y], menus)
        self.assertEqual([{t: change_point(j) for t, j in jm.items()} for jm in aligned], [{"0": (2, 1), "1": (2, 1)}])
        mixed = {"0": at[("0", (3, 2))], "1": at[("1", (2, 1))]}  # nobody changes together
        self.assertEqual(_align_change_points([mixed], menus), [])


if __name__ == "__main__":
    unittest.main()
