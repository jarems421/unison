"""GTFS transfer semantics on miniature archives (review R1, GRP-15).

Every `transfers.txt` row is dispatched by type. Linked trips (type 4) become stay-aboard
links between named calls, including divisions and joins; rows that cannot be applied are
counted and never turned into default edges. Published minima are constraints that guesses
cannot shorten, prohibitions block every edge, and time-limited links are only kept when
valid across the snapshot window.
"""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import zipfile

from unison.ingestion.gtfs import load_gtfs_into_graph
from unison.models import AccessStop, TimetableGraph, TransferEdge, TravellerRequest
from unison.routing.exact import build_arrival_profile, compact, forward_earliest, origin_states, Aboard
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.validation import replay_journey

STOPS = (
    "stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station\n"
    "PUR,Purley,51.33,-0.11,1,\n"
    "PUR5,Purley 5,51.33,-0.11,0,PUR\n"
    "PUR6,Purley 6,51.33,-0.11,0,PUR\n"
    "CAT,Caterham,51.28,-0.08,0,\n"
    "TAT,Tattenham Corner,51.30,-0.24,0,\n"
    "LBG,London Bridge,51.50,-0.08,0,\n"
    "SUT,Sutton,51.36,-0.19,1,\n"
    "SUT1,Sutton 1,51.36,-0.19,0,SUT\n"
    "SUT2,Sutton 2,51.36,-0.19,0,SUT\n"
    "WIM,Wimbledon,51.42,-0.20,0,\n"
)
# Division: London Bridge -> Purley -> Caterham divides at Purley; rear runs Purley -> Tattenham.
# Join: Tattenham -> Purley couples at Purley onto Caterham -> Purley -> London Bridge.
# Continuation: Wimbledon -> Sutton continues as Sutton -> London Bridge.
STOP_TIMES = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type\n"
    "DIV,17:00:00,17:00:00,LBG,1,0,1\n"
    "DIV,17:07:00,17:08:00,PUR6,2,0,0\n"
    "DIV,17:27:00,17:27:00,CAT,3,1,0\n"
    "REAR,17:14:00,17:14:00,PUR6,1,0,1\n"
    "REAR,17:38:00,17:38:00,TAT,2,1,0\n"
    "TATP,16:45:00,16:45:00,TAT,1,0,1\n"
    "TATP,17:11:00,17:11:00,PUR5,2,1,0\n"
    "CATL,16:54:00,16:54:00,CAT,1,0,1\n"
    "CATL,17:08:00,17:20:00,PUR5,2,0,0\n"
    "CATL,17:45:00,17:45:00,LBG,3,1,0\n"
    "WS,17:00:00,17:00:00,WIM,1,0,1\n"
    "WS,17:16:00,17:16:00,SUT1,2,1,0\n"
    "SL,17:18:00,17:18:00,SUT1,1,0,1\n"
    "SL,17:54:00,17:54:00,LBG,2,1,0\n"
)


def build_archive(path: Path, transfers: str) -> None:
    files = {
        "agency.txt": "agency_id,agency_name,agency_url,agency_timezone\nA,A,https://example.org,Europe/London\n",
        "stops.txt": STOPS,
        "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                        "S,1,1,1,1,1,1,1,20261201,20261231\n",
        "routes.txt": "route_id,agency_id,route_short_name,route_long_name,route_type\nR,A,R,Rail,2\n",
        "trips.txt": "route_id,service_id,trip_id,trip_headsign\n"
                     + "".join(f"R,S,{t},{t}\n" for t in ("DIV", "REAR", "TATP", "CATL", "WS", "SL")),
        "stop_times.txt": STOP_TIMES,
        "transfers.txt": "from_stop_id,to_stop_id,from_trip_id,to_trip_id,transfer_type,min_transfer_time,mode,"
                         "start_time,end_time\n" + transfers,
    }
    with zipfile.ZipFile(path, "w") as zf:
        for name, body in files.items():
            zf.writestr(name, body)


LINKS = (
    "PUR6,PUR6,DIV,REAR,4,,,,\n"       # division
    "PUR5,PUR5,TATP,CATL,4,,,,\n"      # join
    "SUT1,SUT1,WS,SL,4,,,,\n"          # boundary continuation
)


def load(transfers: str, window: tuple[int, int] | None = (17 * 3600, 24 * 3600)) -> TimetableGraph:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "g.zip"
        build_archive(path, transfers)
        g = TimetableGraph("links", "2026-12-18")
        load_gtfs_into_graph(path, "2026-12-18", g, time_window_sec=window)
        return g


class TransferRowDispatchTests(unittest.TestCase):
    def test_linked_rows_resolve_to_named_calls_with_kinds(self) -> None:
        g = load(LINKS)
        kinds = {(k, l.to_trip_id): (l.to_seq, l.kind) for k, ls in g.in_seat_links.items() for l in ls}
        self.assertEqual(kinds[(("DIV", 2), "REAR")], (1, "division"))
        self.assertEqual(kinds[(("TATP", 2), "CATL")], (2, "join"))
        self.assertEqual(kinds[(("WS", 2), "SL")], (1, "continuation"))

    def test_link_with_missing_trip_is_counted_and_never_becomes_a_default_edge(self) -> None:
        """Review R1: such rows fell through to ordinary handling and created a 120 s self-edge."""
        g = load(LINKS + "PUR5,PUR5,TATP,GHOST,4,,,,\n" + "PUR,PUR,,,2,240,,,\n")
        self.assertEqual(g.ingestion_exceptions.get("in_seat_link_trip_not_in_graph"), 1)
        edge = next(e for e in g.transfers_from["PUR5"] if e.to_stop_id == "PUR5")
        self.assertEqual((edge.min_seconds, edge.certainty), (240, "published"))

    def test_conflicting_published_minima_keep_the_larger(self) -> None:
        g = load("PUR,PUR,,,2,240,,,\nPUR5,PUR5,,,2,300,,,\n")
        edge = next(e for e in g.transfers_from["PUR5"] if e.to_stop_id == "PUR5")
        self.assertEqual(edge.min_seconds, 300)

    def test_blank_minimum_is_not_defaulted(self) -> None:
        g = load("PUR,PUR,,,2,,,,\n")
        self.assertEqual(g.ingestion_exceptions.get("gtfs_minimum_missing"), 1)
        self.assertFalse(any(e.provenance == "feed_transfer_rule" for es in g.transfers_from.values() for e in es))

    def test_prohibition_blocks_feed_rules_and_later_edges(self) -> None:
        g = load("SUT,SUT,,,3,,,,\nSUT,SUT,,,2,120,,,\n")
        self.assertNotIn(("SUT1", "SUT2"), {(e.from_stop_id, e.to_stop_id) for es in g.transfers_from.values() for e in es})
        g.add_transfer(TransferEdge("SUT1", "SUT2", 60, 60, "street_walk_estimate", "uncertain"))
        self.assertFalse(any(e.to_stop_id == "SUT2" for e in g.transfers_from.get("SUT1", ())))

    def test_time_limited_link_is_dropped_unless_it_covers_the_window(self) -> None:
        g = load("WIM,LBG,,,2,600,WALK,06:00:00,16:00:00\nWIM,SUT,,,2,900,WALK,00:01:00,23:59:00\n")
        pairs = {(e.from_stop_id, e.to_stop_id) for es in g.transfers_from.values() for e in es}
        self.assertNotIn(("WIM", "LBG"), pairs)
        self.assertIn(("WIM", "SUT1"), pairs)
        self.assertEqual(g.ingestion_exceptions.get("gtfs_transfer_time_window_partial"), 1)


class RoutingThroughLinksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g = load(LINKS)
        self.idx = CompiledTimetableIndex.build(self.g)

    def route(self, o: str, d: str, ready: int):
        req = TravellerRequest("X", (AccessStop(o),), (AccessStop(d),), ready)
        res = forward_earliest(self.idx, "X", origin_states(req.origins, ready), {d: 0}, ready, ready_time_sec=ready)
        return req, res

    def test_division_rider_stays_aboard_from_the_dividing_call(self) -> None:
        req, res = self.route("LBG", "TAT", 17 * 3600)
        self.assertEqual(res.arrival_sec, 17 * 3600 + 38 * 60)
        rides = [s for s in res.journey.steps if hasattr(s, "trip_id")]
        self.assertEqual([(r.trip_id, r.from_seq, r.to_seq, r.in_seat_from_previous) for r in rides],
                         [("DIV", 1, 2, False), ("REAR", 1, 2, True)])
        self.assertTrue(replay_journey(self.g, req, res.journey).ok)

    def test_join_rider_continues_from_the_coupling_call_not_from_the_start(self) -> None:
        req, res = self.route("TAT", "LBG", 16 * 3600 + 40 * 60)
        rides = [s for s in res.journey.steps if hasattr(s, "trip_id")]
        self.assertEqual([(r.trip_id, r.from_seq, r.to_seq) for r in rides], [("TATP", 1, 2), ("CATL", 2, 3)])
        self.assertTrue(replay_journey(self.g, req, res.journey).ok)

    def test_no_time_travel_after_division_in_profiles(self) -> None:
        """The old model let a rider reaching Caterham at 17:27 'continue' on the 17:14 from Purley."""
        prof = build_arrival_profile(self.idx, {"TAT": 0}, 16 * 3600, 20 * 3600)
        ct = compact(self.idx)
        last_div = ct.trip_conn_pos[ct.trip_idx["DIV"]][1]  # Purley -> Caterham
        self.assertGreater(prof.aboard_after(last_div), 17 * 3600 + 38 * 60)  # cannot reach Tattenham in time
        fwd = forward_earliest(self.idx, "X", [Aboard("DIV", 1)], {"TAT": 0}, 17 * 3600 + 8 * 60, reconstruct=False)
        self.assertEqual(fwd.arrival_sec >= 10**9, prof.from_state(Aboard("DIV", 1)) >= 10**9)

    def test_oracle_agrees_through_links(self) -> None:
        for o, d, t in (("LBG", "TAT", 17 * 3600), ("TAT", "LBG", 16 * 3600 + 40 * 60), ("WIM", "LBG", 17 * 3600)):
            req, res = self.route(o, d, t)
            brute = enumerate_all_feasible_journeys(self.idx, req, 24 * 3600, max_changes=4, allow_hub_revisit=True)
            self.assertEqual(res.arrival_sec, min(j.arrival_sec for j in brute), (o, d))


if __name__ == "__main__":
    unittest.main()
