"""Unit tests for canonical GTFS import/export fidelity, calendar exceptions,
post-midnight timestamps, transfer_type=4 continuations, and fixed-link filtering."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import zipfile

from unison.ingestion.gtfs import export_graph_to_gtfs, load_gtfs_into_graph
from unison.ingestion.manifest import record_artifact
from unison.models import TimetableGraph


class GtfsRoundTripAndIngestionTests(unittest.TestCase):
    def _write_fixture_gtfs(self, zip_path: Path) -> None:
        files = {
            "agency.txt": (
                "agency_id,agency_name,agency_url,agency_timezone\n"
                "TEST,Test Agency,https://example.org,Europe/London\n"
            ),
            "stops.txt": (
                "stop_id,stop_code,stop_name,stop_lat,stop_lon,location_type,parent_station,zone_id\n"
                "S1,ST1,Stop One,51.500,-0.100,0,,2\n"
                "S2,ST2,Stop Two,51.505,-0.090,0,,2\n"
                "S3,ST3,Stop Three,51.510,-0.080,0,,1\n"
            ),
            "calendar.txt": (
                "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                "REG_FRI,0,0,0,0,1,0,0,20261201,20261231\n"
                "CANCELLED_FRI,0,0,0,0,1,0,0,20261201,20261231\n"
            ),
            "calendar_dates.txt": (
                "service_id,date,exception_type\n"
                "CANCELLED_FRI,20261218,2\n"
                "ADDED_FRI,20261218,1\n"
            ),
            "routes.txt": (
                "route_id,agency_id,route_short_name,route_long_name,route_type\n"
                "WIN,TEST,Windrush,Windrush Line,2\n"
            ),
            "trips.txt": (
                "route_id,service_id,trip_id,trip_headsign\n"
                "WIN,REG_FRI,T_NIGHT_A,Night Part A\n"
                "WIN,ADDED_FRI,T_NIGHT_B,Night Part B\n"
                "WIN,CANCELLED_FRI,T_DROPPED,Should Not Load\n"
            ),
            "stop_times.txt": (
                "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type\n"
                "T_NIGHT_A,23:50:00,23:50:00,S1,1,0,1\n"
                "T_NIGHT_A,24:10:00,24:10:00,S2,2,1,0\n"
                "T_NIGHT_B,24:10:00,24:10:00,S2,1,0,1\n"
                "T_NIGHT_B,24:28:00,24:28:00,S3,2,1,0\n"
                "T_DROPPED,19:00:00,19:00:00,S1,1,0,0\n"
                "T_DROPPED,19:20:00,19:20:00,S2,2,0,0\n"
            ),
            "transfers.txt": (
                "from_stop_id,to_stop_id,from_trip_id,to_trip_id,transfer_type,min_transfer_time,mode\n"
                "S2,S2,T_NIGHT_A,T_NIGHT_B,4,,\n"
                "S1,S3,,,2,1200,TRANSFER|TUBE\n"
                "S1,S2,,,2,180,TRANSFER\n"
            ),
        }
        with zipfile.ZipFile(zip_path, "w") as zf:
            for name, body in files.items():
                zf.writestr(name, body)

    def test_gtfs_exceptions_fixed_links_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src_zip = Path(tmp) / "input.gtfs.zip"
            out_zip = Path(tmp) / "roundtrip.gtfs.zip"
            self._write_fixture_gtfs(src_zip)

            g1 = TimetableGraph(graph_version="test-v1", service_date="2026-12-18")
            stats = load_gtfs_into_graph(src_zip, "2026-12-18", g1, reject_fixed_tube_links=True)

            self.assertEqual(stats["gtfs_trips"], 2)
            self.assertNotIn("T_DROPPED", g1.trips)
            self.assertIn("T_NIGHT_A", g1.trips)
            self.assertIn("T_NIGHT_B", g1.trips)
            self.assertEqual(stats["rejected_fixed_tube_links"], 1)
            self.assertEqual(stats["gtfs_in_seat_continuations"], 1)
            link = g1.in_seat_links[("T_NIGHT_A", 2)][0]
            self.assertEqual((link.to_trip_id, link.to_seq, link.kind), ("T_NIGHT_B", 1, "continuation"))

            # Verify post-midnight seconds (> 86400) and boarding restrictions survive round-trip export
            export_graph_to_gtfs(g1, out_zip)
            g2 = TimetableGraph(graph_version="test-v2", service_date="2026-12-18")
            load_gtfs_into_graph(out_zip, "2026-12-18", g2)

            self.assertEqual(set(g1.trips.keys()), set(g2.trips.keys()))
            c_end = g2.trips["T_NIGHT_B"].calls[-1]
            self.assertEqual(c_end.arrival_sec, 24 * 3600 + 28 * 60)
            self.assertFalse(c_end.pickup_allowed)
            self.assertTrue(c_end.dropoff_allowed)
            self.assertEqual(g2.in_seat_links[("T_NIGHT_A", 2)][0].to_trip_id, "T_NIGHT_B")

    def test_stale_vintage_rejected_by_manifest_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dummy = Path(tmp) / "old_jp.zip"
            dummy.write_bytes(b"non-empty-payload")
            with self.assertRaises(ValueError):
                record_artifact(
                    "obsolete_tfl_cdn",
                    dummy,
                    "https://tfl.gov.uk/cdn/static/cms/documents/journey-planner-timetables.zip",
                    "OGL-v3.0",
                    valid_from="2010-06-01",
                    min_year=2025,
                )


if __name__ == "__main__":
    unittest.main()
