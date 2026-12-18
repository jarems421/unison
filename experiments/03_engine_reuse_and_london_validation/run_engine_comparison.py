"""Experiment 03A: Runnable Upstream Routing Engine Reuse & Pruning Trial.

Executes the discriminating integration benchmark specified in
`docs/research/02-code-and-reuse.md` and `docs/research/11-roadmap.md` (Assignment 2)
across four distinct implementations:
  1. MOTIS v2.11.4 (Nigiri C++ timetable engine, MIT)
  2. OpenTripPlanner v2.7.0 (Java 21 RaptorService, LGPL-3.0; plus v2.10.0 JDK-25 note)
  3. Standard scalar RAPTOR (`transnetlab/transit-routing` logic at pinned commit 1789109)
  4. Unison Event-Aware Collective Router (`src/unison/`), checked against
     Unison's zero-pruning Exact Time-Expanded Event-DAG Oracle.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from unison.ingestion.gtfs import export_graph_to_gtfs
from unison.models import (
    AccessStop,
    InSeatContinuation,
    OnboardState,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TravellerRequest,
    Trip,
    parse_hhmmss,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex, find_individual_journeys
from unison.routing.oracle import enumerate_all_feasible_journeys

RESULTS_DIR = Path(__file__).resolve().parent / "results"
WORK_DIR = ROOT / "data/cache/exp03_engine_trial"
MOTIS_EXE = ROOT / "data/cache/tools/motis/motis.exe"
OTP_JAR = ROOT / "data/cache/tools/otp-shaded-2.7.0.jar"


def build_benchmark_graph() -> TimetableGraph:
    """Construct the 6-test discriminating timetable graph."""
    g = TimetableGraph(graph_version="engine-trial-2026-12-18", service_date="2026-12-18")
    for sid, name, lat, lon, mode in [
        ("O", "Origin Station", 51.5120, -0.2240, "rail"),
        ("S_HUB", "Shared Split Hub P1", 51.4980, -0.0500, "rail"),
        ("S_HUB_P2", "Shared Split Hub P2", 51.4981, -0.0501, "rail"),
        ("S_HUB_BUS", "Shared Split Hub Street Bus", 51.4992, -0.0485, "bus"),
        ("DA", "Destination A", 51.4670, -0.0690, "rail"),
        ("DB", "Destination B", 51.4740, -0.0260, "rail"),
    ]:
        g.add_stop(Stop(sid, name, lat=lat, lon=lon, mode_hint=mode, fare_zones=(2,)))

    g.add_transfer(TransferEdge("S_HUB", "S_HUB_P2", 120, 120, "hub_interchange_policy", "verified"))
    g.add_transfer(TransferEdge("S_HUB_P2", "S_HUB", 120, 120, "hub_interchange_policy", "verified"))
    g.add_transfer(TransferEdge("S_HUB", "S_HUB_BUS", 240, 240, "rail_to_street_estimate", "uncertain"))
    g.add_transfer(TransferEdge("S_HUB_BUS", "S_HUB", 240, 240, "rail_to_street_estimate", "uncertain"))

    # 1. Fast direct unshared services (08:00 -> 08:40, 0 changes)
    g.add_trip(
        Trip(
            "T_FAST_A", "2026-12-18", "R_FA", "FastA", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("08:00:00"), parse_hhmmss("08:00:00")),
             StopCall(2, "DA", parse_hhmmss("08:40:00"), parse_hhmmss("08:40:00"))),
        )
    )
    g.add_trip(
        Trip(
            "T_FAST_B", "2026-12-18", "R_FB", "FastB", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("08:00:00"), parse_hhmmss("08:00:00")),
             StopCall(2, "DB", parse_hhmmss("08:40:00"), parse_hhmmss("08:40:00"))),
        )
    )
    # 2. Express A calling at S_HUB (set-down only at 08:34) -> DA 08:41 (defeats stop-only `via=S_HUB`!)
    g.add_trip(
        Trip(
            "T_SOLO_A_EXPRESS", "2026-12-18", "R_EA", "ExpressA", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("08:02:00"), parse_hhmmss("08:02:00"), True, False),
             StopCall(2, "S_HUB", parse_hhmmss("08:34:00"), parse_hhmmss("08:34:00"), False, True),
             StopCall(3, "DA", parse_hhmmss("08:41:00"), parse_hhmmss("08:41:00"), False, True)),
        )
    )
    # 3. Individually dominated shared trunk (08:00 -> 08:32, 32m shared) + 1-change onward to DA/DB at 08:43
    g.add_trip(
        Trip(
            "T_SHARED", "2026-12-18", "R_SH", "SharedTrunk", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("08:00:00"), parse_hhmmss("08:00:00")),
             StopCall(2, "S_HUB", parse_hhmmss("08:32:00"), parse_hhmmss("08:32:00"))),
        )
    )
    g.add_trip(
        Trip(
            "T_ONWARD_A", "2026-12-18", "R_OA", "OnwardA", "national-rail", "TEST",
            (StopCall(1, "S_HUB_P2", parse_hhmmss("08:35:00"), parse_hhmmss("08:35:00")),
             StopCall(2, "DA", parse_hhmmss("08:43:00"), parse_hhmmss("08:43:00"))),
        )
    )
    g.add_trip(
        Trip(
            "T_ONWARD_B", "2026-12-18", "R_OB", "OnwardB", "national-rail", "TEST",
            (StopCall(1, "S_HUB_P2", parse_hhmmss("08:35:00"), parse_hhmmss("08:35:00")),
             StopCall(2, "DB", parse_hhmmss("08:43:00"), parse_hhmmss("08:43:00"))),
        )
    )
    # 4. Physically impossible 30s rail-to-bus connection at S_HUB_BUS (requires 240s)
    g.add_trip(
        Trip(
            "T_TIGHT_BUS", "2026-12-18", "R_BUS", "47X", "bus", "TEST",
            (StopCall(1, "S_HUB_BUS", parse_hhmmss("08:32:30"), parse_hhmmss("08:32:30")),
             StopCall(2, "DB", parse_hhmmss("08:38:00"), parse_hhmmss("08:38:00"))),
        )
    )
    # 5. In-seat continuation (`transfer_type=4`): T_INSEAT_1 (09:00..09:20) -> T_INSEAT_2 (09:20..09:35)
    g.add_trip(
        Trip(
            "T_INSEAT_1", "2026-12-18", "R_SH", "SharedTrunk", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("09:00:00"), parse_hhmmss("09:00:00")),
             StopCall(2, "S_HUB", parse_hhmmss("09:20:00"), parse_hhmmss("09:20:00"))),
        )
    )
    g.add_trip(
        Trip(
            "T_INSEAT_2", "2026-12-18", "R_OA", "OnwardA", "national-rail", "TEST",
            (StopCall(1, "S_HUB", parse_hhmmss("09:20:00"), parse_hhmmss("09:20:00")),
             StopCall(2, "DA", parse_hhmmss("09:35:00"), parse_hhmmss("09:35:00"))),
        )
    )
    g.add_in_seat_continuation(InSeatContinuation("T_INSEAT_1", "T_INSEAT_2", "S_HUB"))

    # 6. Midnight crossing (`23:50 -> 24:25`)
    g.add_trip(
        Trip(
            "T_NIGHT_1", "2026-12-18", "R_SH", "NightTrunk", "national-rail", "TEST",
            (StopCall(1, "O", parse_hhmmss("23:50:00"), parse_hhmmss("23:50:00")),
             StopCall(2, "S_HUB", parse_hhmmss("24:12:00"), parse_hhmmss("24:12:00"))),
        )
    )
    g.add_trip(
        Trip(
            "T_NIGHT_2", "2026-12-18", "R_OA", "NightOnwardA", "national-rail", "TEST",
            (StopCall(1, "S_HUB_P2", parse_hhmmss("24:16:00"), parse_hhmmss("24:16:00")),
             StopCall(2, "DA", parse_hhmmss("24:25:00"), parse_hhmmss("24:25:00"))),
        )
    )
    return g


def run_std_raptor_control(graph: TimetableGraph) -> dict:
    """Replicate standard scalar RAPTOR target/star-label pruning (`transnetlab/transit-routing` lines 79 & 104)."""
    best_at: dict[str, int] = {sid: 10**9 for sid in graph.stops}
    best_at["O"] = parse_hhmmss("08:00:00")
    round_arrivals: list[dict[str, tuple[int, str]]] = []

    for rnd in range(1, 3):
        cur: dict[str, tuple[int, str]] = {}
        for tid, tr in graph.trips.items():
            # Only 08:00 window trips
            if tr.calls[0].departure_sec > parse_hhmmss("08:45:00"):
                continue
            boarded = False
            for c in tr.calls:
                if boarded:
                    # Standard RAPTOR line 79: arr < min(star_label[p_i], star_label[DA])
                    if c.arrival_sec < best_at[c.stop_id]:
                        best_at[c.stop_id] = c.arrival_sec
                        cur[c.stop_id] = (c.arrival_sec, tid)
                if c.pickup_allowed and best_at[c.stop_id] <= c.departure_sec:
                    boarded = True
        for u, (arr_u, _) in list(cur.items()):
            for e in graph.transfers_from.get(u, ()):
                if arr_u + e.min_seconds < best_at[e.to_stop_id]:
                    best_at[e.to_stop_id] = arr_u + e.min_seconds
        round_arrivals.append(cur)

    returned_trips_da = [r["DA"][1] for r in round_arrivals if "DA" in r]
    return {
        "engine": "transnetlab_std_raptor_control",
        "available": True,
        "unconstrained_DA_trips": returned_trips_da,
        "recovers_dominated_T_SHARED_unconstrained": "T_ONWARD_A" in returned_trips_da,
        "reason": "Pruned at round 2 because T_ONWARD_A arrival 08:43 >= star_label[DA] 08:40 (line 79).",
    }


def run_motis_trial(gtfs_zip: Path) -> dict:
    if not MOTIS_EXE.exists():
        return {"engine": "MOTIS v2.11.4 (Nigiri C++)", "available": False}

    mdir = WORK_DIR / "motis"
    if mdir.exists():
        shutil.rmtree(mdir)
    mdir.mkdir(parents=True)

    t0 = time.perf_counter()
    subprocess.run([str(MOTIS_EXE), "config", str(gtfs_zip)], cwd=mdir, check=True)
    cfg = (mdir / "config.yml").read_text(encoding="utf-8").replace(
        "geocoding: false", "geocoding: true\nserver:\n  port: 18180"
    )
    (mdir / "config.yml").write_text(cfg, encoding="utf-8")
    subprocess.run([str(MOTIS_EXE), "import"], cwd=mdir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    log_fh = (mdir / "server.log").open("w", encoding="utf-8")
    proc = subprocess.Popen([str(MOTIS_EXE), "server"], cwd=mdir, stdout=log_fh, stderr=subprocess.STDOUT)
    try:
        for _ in range(30):
            try:
                with socket.create_connection(("127.0.0.1", 18180), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.2)

        with urllib.request.urlopen("http://127.0.0.1:18180/api/v1/geocode?text=Origin", timeout=5) as rg:
            pfx = json.loads(rg.read())[0]["id"][:-1]

        def query(qs: str) -> tuple[float, list]:
            tq = time.perf_counter()
            with urllib.request.urlopen(f"http://127.0.0.1:18180/api/v5/plan?{qs}", timeout=5) as r:
                payload = json.loads(r.read())
            q_ms = round((time.perf_counter() - tq) * 1000.0, 2)
            day_itins = [
                [
                    {
                        "mode": l.get("mode"),
                        "tripId": l.get("tripId"),
                        "from": l.get("from", {}).get("stopId"),
                        "to": l.get("to", {}).get("stopId"),
                        "start": l.get("startTime")[11:19],
                        "end": l.get("endTime")[11:19],
                    }
                    for l in it.get("legs", [])
                ]
                for it in payload.get("itineraries", [])
                if it.get("startTime", "").startswith("2026-12-18")
            ]
            return q_ms, day_itins

        q1_ms, unconst_da = query(f"fromPlace={pfx}O&toPlace={pfx}DA&time=2026-12-18T08:00:00Z&numItineraries=20")
        _, via_da = query(f"fromPlace={pfx}O&toPlace={pfx}DA&time=2026-12-18T08:00:00Z&via={pfx}S_HUB")
        _, via_db = query(f"fromPlace={pfx}O&toPlace={pfx}DB&time=2026-12-18T08:00:00Z&via={pfx}S_HUB")
        _, inseat_o_da = query(f"fromPlace={pfx}O&toPlace={pfx}DA&time=2026-12-18T09:00:00Z")
        _, inseat_hub_da = query(f"fromPlace={pfx}S_HUB&toPlace={pfx}DA&time=2026-12-18T09:18:00Z")
        _, midnight_da = query(f"fromPlace={pfx}O&toPlace={pfx}DA&time=2026-12-18T23:45:00Z")

        has_shared_unconst = any("T_SHARED" in str(it) for it in unconst_da)
        has_shared_via_da = any("T_SHARED" in str(it) for it in via_da)
        has_shared_via_db = any("T_SHARED" in str(it) for it in via_db)
        rejected_tight_bus = not any("T_TIGHT_BUS" in str(it) for it in via_db)

        return {
            "engine": "MOTIS v2.11.4 (Nigiri C++, MIT)",
            "available": True,
            "import_ms": import_ms,
            "query_ms": q1_ms,
            "recovers_dominated_T_SHARED_unconstrained": has_shared_unconst,
            "recovers_T_SHARED_with_stop_via_DA": has_shared_via_da,
            "recovers_T_SHARED_with_stop_via_DB": has_shared_via_db,
            "rejects_impossible_30s_bus_transfer": rejected_tight_bus,
            "supports_in_seat_transfer_type_4": any("09:35:00" in str(it) for it in inseat_o_da),
            "in_seat_outer_trip_id_erasure_trap": (
                "T_INSEAT_2" not in str(inseat_o_da[0]) and "T_INSEAT_2" in str(inseat_hub_da[0])
                if (inseat_o_da and inseat_hub_da)
                else False
            ),
            "supports_post_midnight_24xx": any("T_NIGHT_2" in str(it) for it in midnight_da),
            "samples": {
                "unconstrained_O_DA": unconst_da[:2],
                "stop_via_S_HUB_O_DA": via_da[:2],
                "inseat_upstream_O_DA": inseat_o_da[:1],
                "inseat_downstream_SHUB_DA": inseat_hub_da[:1],
            },
        }
    finally:
        proc.kill()
        log_fh.close()


def run_otp_trial(gtfs_zip: Path) -> dict:
    if not OTP_JAR.exists():
        return {"engine": "OpenTripPlanner v2.7.0 (Java 21, LGPL-3.0)", "available": False}

    odir = WORK_DIR / "otp"
    if odir.exists():
        shutil.rmtree(odir)
    odir.mkdir(parents=True)
    shutil.copy2(gtfs_zip, odir / "benchmark.gtfs.zip")

    log_fh = (odir / "otp.log").open("w", encoding="utf-8")
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        ["java", "-Xmx1G", "-jar", str(OTP_JAR), "--build", "--serve", "--port", "18181", str(odir)],
        cwd=odir,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
    )
    try:
        ready = False
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", 18181), timeout=0.3):
                    ready = True
                    break
            except OSError:
                time.sleep(0.3)
        boot_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if not ready:
            return {"engine": "OpenTripPlanner v2.7.0", "available": False, "error": "Startup timeout"}
        time.sleep(0.8)

        def gql(query_str: str) -> tuple[float, list]:
            tq = time.perf_counter()
            req = urllib.request.Request(
                "http://127.0.0.1:18181/otp/gtfs/v1",
                data=json.dumps({"query": query_str}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                res = json.loads(r.read())
            q_ms = round((time.perf_counter() - tq) * 1000.0, 2)
            itins = res.get("data", {}).get("plan", {}).get("itineraries", [])
            return q_ms, [
                [
                    {
                        "mode": l["mode"],
                        "tripId": (l.get("trip") or {}).get("gtfsId"),
                        "interline": l.get("interlineWithPreviousLeg"),
                    }
                    for l in it["legs"]
                ]
                for it in itins
            ]

        q1_ms, unconst_da = gql('{ plan(fromPlace: "1:O", toPlace: "1:DA", date: "2026-12-18", time: "08:00:00", numItineraries: 10) { itineraries { legs { mode trip { gtfsId } interlineWithPreviousLeg } } } }')
        _, via_pass_da = gql('{ plan(fromPlace: "1:O", toPlace: "1:DA", date: "2026-12-18", time: "08:00:00", numItineraries: 10, via: [{ passThrough: { stopLocationIds: ["1:S_HUB"] } }]) { itineraries { legs { mode trip { gtfsId } } } } }')
        _, via_visit_db = gql('{ plan(fromPlace: "1:O", toPlace: "1:DB", date: "2026-12-18", time: "08:00:00", numItineraries: 10, via: [{ visit: { stopLocationIds: ["1:S_HUB", "1:S_HUB_P2"] } }]) { itineraries { legs { mode trip { gtfsId } } } } }')
        _, inseat_da = gql('{ plan(fromPlace: "1:O", toPlace: "1:DA", date: "2026-12-18", time: "09:00:00", numItineraries: 10) { itineraries { legs { mode trip { gtfsId } interlineWithPreviousLeg } } } }')
        _, midnight_da = gql('{ plan(fromPlace: "1:O", toPlace: "1:DA", date: "2026-12-18", time: "23:45:00", numItineraries: 10) { itineraries { legs { mode trip { gtfsId } } } } }')

        return {
            "engine": "OpenTripPlanner v2.7.0 (Java 21, LGPL-3.0; note v2.10.0 requires JDK 25)",
            "available": True,
            "build_and_boot_ms": boot_ms,
            "query_ms": q1_ms,
            "recovers_dominated_T_SHARED_unconstrained": any("T_SHARED" in str(it) for it in unconst_da),
            "recovers_T_SHARED_with_passThrough_DA": any("T_SHARED" in str(it) for it in via_pass_da),
            "via_visit_without_osm_returns_itineraries": len(via_visit_db) > 0,
            "supports_in_seat_transfer_type_4": any("T_INSEAT_2" in str(it) for it in inseat_da),
            "preserves_both_in_seat_trip_ids": ("T_INSEAT_1" in str(inseat_da) and "T_INSEAT_2" in str(inseat_da)),
            "supports_post_midnight_24xx": any("T_NIGHT_2" in str(it) for it in midnight_da),
            "samples": {
                "unconstrained_O_DA": unconst_da,
                "passThrough_S_HUB_O_DA": via_pass_da,
                "inseat_O_DA": inseat_da,
            },
        }
    finally:
        proc.kill()
        log_fh.close()


def run_unison_and_oracle_trial(graph: TimetableGraph) -> dict:
    t0 = time.perf_counter()
    idx = CompiledTimetableIndex.build(graph)
    build_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    req_a = TravellerRequest("A", (AccessStop("O"),), (AccessStop("DA"),), parse_hhmmss("08:00:00"), max_detour_sec=300)
    req_b = TravellerRequest("B", (AccessStop("O"),), (AccessStop("DB"),), parse_hhmmss("08:00:00"), max_detour_sec=300)
    res = plan_collective_journey(idx, (req_a, req_b))
    max_plan = res.recommended_by_category["Maximum Time Together"]

    # Check in-seat co-travel between upstream O->DA rider (T_INSEAT_1->T_INSEAT_2) and downstream S_HUB->DA joiner (T_INSEAT_2)
    req_up = TravellerRequest("Up", (AccessStop("O"),), (AccessStop("DA"),), parse_hhmmss("09:00:00"), max_detour_sec=300)
    req_dn = TravellerRequest("Dn", (AccessStop("S_HUB", walk_seconds=180),), (AccessStop("DA"),), parse_hhmmss("09:00:00"), max_detour_sec=300)
    res_inseat = plan_collective_journey(idx, (req_up, req_dn))
    inseat_plan = res_inseat.recommended_by_category["Balanced"]

    # Check midnight crossing
    req_n = TravellerRequest("N", (AccessStop("O"),), (AccessStop("DA"),), parse_hhmmss("23:45:00"), max_detour_sec=300)
    night_js = find_individual_journeys(idx, req_n, parse_hhmmss("24:40:00"))

    # Check onboard re-rooting
    req_ob = TravellerRequest(
        "OB", (), (AccessStop("DA"),), parse_hhmmss("08:15:00"),
        onboard=OnboardState("T_SHARED", next_call_seq=2),
    )
    ob_js = find_individual_journeys(idx, req_ob, parse_hhmmss("09:00:00"))

    # Exact Oracle verification
    oracle_a = enumerate_all_feasible_journeys(idx, req_a, parse_hhmmss("08:45:00"))
    oracle_b = enumerate_all_feasible_journeys(idx, req_b, parse_hhmmss("08:45:00"))
    oracle_max_shared_sec = max(
        sum(a.duration_sec for a in (set(ja.ride_atoms) & set(jb.ride_atoms)))
        for ja in oracle_a
        for jb in oracle_b
    )

    return {
        "engine": "Unison Event-Aware Collective Router (Python prototype)",
        "index_build_ms": build_ms,
        "collective_query_ms": res.search_diagnostics["elapsed_ms"],
        "recovers_dominated_T_SHARED": max_plan.longest_continuous_shared_sec == 32 * 60,
        "matches_exact_exhaustive_oracle": max_plan.longest_continuous_shared_sec == oracle_max_shared_sec,
        "rejects_impossible_30s_bus_transfer": max_plan.journeys["B"].arrival_sec == parse_hhmmss("08:43:00"),
        "matches_in_seat_co_travel_across_trip_ids": (
            inseat_plan.longest_continuous_shared_sec == 15 * 60
            and inseat_plan.journeys["Dn"].leave_origin_sec == parse_hhmmss("09:17:00")
        ),
        "supports_post_midnight_24xx": any(j.arrival_sec == parse_hhmmss("24:25:00") for j in night_js),
        "supports_already_onboard_rerooting": any(
            j.arrival_sec == parse_hhmmss("08:43:00")
            and all(isinstance(s, RideLeg) and s.trip_id in ("T_SHARED", "T_ONWARD_A") or not isinstance(s, RideLeg) for s in j.steps)
            for j in ob_js
        ),
    }


def main() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    gtfs_zip = WORK_DIR / "discriminating_benchmark.gtfs.zip"

    graph = build_benchmark_graph()
    export_graph_to_gtfs(graph, gtfs_zip)

    report = {
        "experiment": "03A_upstream_engine_reuse_trial",
        "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "results": [
            run_std_raptor_control(graph),
            run_motis_trial(gtfs_zip),
            run_otp_trial(gtfs_zip),
            run_unison_and_oracle_trial(graph),
        ],
    }

    out_path = RESULTS_DIR / "engine_comparison.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved engine comparison to {out_path}")


if __name__ == "__main__":
    main()
