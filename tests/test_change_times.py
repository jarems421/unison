"""Station change times: reading TfL's released sheet, which evidence wins, and how it reaches the planner."""

import json
import os
from pathlib import Path
import tempfile
import unittest

from unison.ingestion.change_times import ChangeTimes, change_key, quantile, read_sheet_cell, solve, stale, timed
from unison.ingestion.london import TransferPolicy, wire_london_transfers
from unison.models import Stop, StopCall, TimetableGraph, TransferEdge, Trip


def data(**over):
    return {"tfl": {}, "predicted": {}, "timed": {}, "walks": {}, "rebuilt": [], "unknown_sec": 480, "model": {"margin_sec": 90}, **over}


class SheetTests(unittest.TestCase):
    def test_the_ways_the_sheet_writes_a_change(self) -> None:
        for cell, pairs, sec in (
                ("Bakerloo to Circle: 8 minutes", [("bakerloo", "circle")], 480),
                ("Circle to District – 4 minutes", [("circle", "district")], 240),
                ("District <> Piccadilly line: 2 minutes", [("district", "piccadilly")], 120),
                ("Northern to Waterloo & City: 4.5 minutes", [("northern", "waterloo & city")], 270),
                ("Hammersmith & City  to London Overground: 5 minutes", [("hammersmith & city", "overground")], 300),
                ("Victoria to London Overground/NR: 9 minutes", [("overground", "victoria"), ("national rail", "victoria")], 540),
                ("Connections between District, Hammersmith & City Circle line trains: 4 minutes",
                 [("circle", "district"), ("circle", "hammersmith & city"), ("district", "hammersmith & city")], 240),
                ("Metropolitan (different branches): 4 minutes", [("metropolitan", "metropolitan")], 240),
                ("Interchange between branches: 4 minutes", [("", "")], 240)):
            got = read_sheet_cell(cell)
            self.assertEqual((sorted(got[0]), got[1]), (sorted(pairs), sec), cell)
        self.assertIsNone(read_sheet_cell("Hammersmith & City to Jubilee"))  # no time stated: not guessed

    def test_the_fit_and_the_percentile(self) -> None:
        self.assertEqual([round(c, 6) for c in solve([[1, 0, 0], [1, 1, 0], [1, 0, 1], [1, 2, 3]], [3, 5, 4, 10])], [3, 2, 1])
        self.assertEqual((quantile(list(range(1, 11)), 0.9), quantile([5], 0.85)), (9, 5))

    def test_timings_are_read_by_change(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            self.assertEqual(timed(p), {})
            p.write_text("".join(json.dumps({"change": c, "seconds": s}) + "\n" for c, s in (("X|a|b", 60), ("X|a|b", 90))), encoding="utf-8")
            self.assertEqual(timed(p), {"X|a|b": [60, 90]})

    def test_new_timings_make_the_file_stale(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            made, kept = Path(d) / "made.json", Path(d) / "kept.jsonl"
            self.assertTrue(stale(made, kept))
            made.write_text("{}", encoding="utf-8")
            self.assertFalse(stale(made, kept))
            kept.write_text("", encoding="utf-8")
            os.utime(made, (1000, 1000))
            self.assertTrue(stale(made, kept))
            os.utime(kept, (900, 900))
            self.assertFalse(stale(made, kept))


class EvidenceTests(unittest.TestCase):
    K = change_key("X", "victoria", "northern")

    def find(self, **over):
        return ChangeTimes(data(**over)).find("X", "northern", "victoria")

    def test_tfl_first_and_the_prediction_only_fills_gaps(self) -> None:
        self.assertIsNone(self.find())
        self.assertEqual(self.find(predicted={self.K: 300}), (300, 90, "station_layout_model"))
        self.assertEqual(self.find(tfl={self.K: 200}, predicted={self.K: 300}), (200, 0, "tfl_station_values"))
        # Rebuilt since: the longer of the two.
        self.assertEqual(self.find(tfl={self.K: 200}, predicted={self.K: 300}, rebuilt=["X"])[2], "station_layout_model")
        self.assertEqual(self.find(tfl={self.K: 500}, predicted={self.K: 300}, rebuilt=["X"])[2], "tfl_station_values")

    def test_few_timings_only_lengthen_and_many_replace(self) -> None:
        tfl = {self.K: 200}
        self.assertEqual(self.find(tfl=tfl, timed={self.K: [5, 150]})[0], 200)
        self.assertEqual(self.find(tfl=tfl, timed={self.K: [5, 260]}), (260, 0, "traveller_timed"))
        self.assertEqual(self.find(tfl=tfl, timed={self.K: [4, 260]})[0], 200)
        self.assertEqual(self.find(tfl=tfl, timed={self.K: [20, 150]}), (150, 0, "traveller_timed"))

    def test_a_line_tfl_took_over_uses_the_national_rail_value(self) -> None:
        times = ChangeTimes(data(tfl={change_key("X", "national rail", "victoria"): 420}))
        self.assertEqual(times.find("X", "victoria", "overground"), (420, 0, "tfl_station_values"))


class WiringTests(unittest.TestCase):
    def wire(self, changes, published=None, scale=1.0):
        g = TimetableGraph(graph_version="t", service_date="2026-12-29")
        g.add_stop(Stop("FAR", "Far", 51.9, -0.9, "underground"))
        for stop, lines in (("P1", ["Northern"]), ("P2", ["Victoria"]), ("P3", ["Northern", "Bakerloo"])):
            g.add_stop(Stop(stop, stop, 51.5, -0.1, "underground", parent_station="X"))
            for n in lines:
                g.add_trip(Trip(stop + n, g.service_date, n, n, "underground", "t", (StopCall(1, stop, 0, 0), StopCall(2, "FAR", 600, 600))))
        if published:
            g.add_transfer(TransferEdge("P1", "P2", published, published, "feed_transfer_rule", "published"))
        g.change_times = changes
        wire_london_transfers(g, TransferPolicy(interchange_scale=scale))
        return {(u, e.to_stop_id): e for u, es in g.transfers_from.items() for e in es}

    def test_the_longest_claim_reaches_the_planner(self) -> None:
        changes = data(tfl={change_key("X", "northern", "victoria"): 300})
        e = self.wire(changes)[("P1", "P2")]
        self.assertEqual((e.provenance, e.min_seconds), ("tfl_station_values", 300))
        e = self.wire(changes, published=600)[("P1", "P2")]
        self.assertEqual((e.provenance, e.min_seconds), ("feed_transfer_rule", 600))  # never shortened
        e = self.wire(changes, published=120)[("P1", "P2")]
        self.assertEqual((e.provenance, e.min_seconds), ("tfl_station_values", 300))
        e = self.wire(changes, scale=1.2)[("P1", "P2")]
        self.assertEqual((e.min_seconds, e.typical_seconds), (360, 300))  # a slower walker is allowed more

    def test_what_is_left_alone(self) -> None:
        edges = self.wire(data(tfl={change_key("X", "northern", "victoria"): 300}))
        self.assertEqual(edges[("P1", "P1")].provenance, "same_platform")
        self.assertEqual((edges[("P1", "P3")].provenance, edges[("P1", "P3")].min_seconds), ("hub_interchange_policy", 180))  # Northern to Northern
        # Lines that nothing describes: the cautious time, still called a default.
        edges = self.wire(data())
        self.assertEqual((edges[("P1", "P2")].provenance, edges[("P1", "P2")].min_seconds), ("hub_interchange_policy", 480))
        self.assertEqual(self.wire(None)[("P1", "P2")].min_seconds, 180)


if __name__ == "__main__":
    unittest.main()
