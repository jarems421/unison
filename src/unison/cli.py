"""Command-line entry point for building the London snapshot and inspecting collective journeys.

    python -m unison.cli build
    python -m unison.cli prepare --date 2027-01-12
    python -m unison.cli plan --origin 940GZZLUWCY --destinations 910GPCKHMRY 910GDEPTFD --time 19:30
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from unison.env_file import load_env
from unison.ingestion.london import TransferPolicy, access_stops_near, boardable_grid
from unison.ingestion.snapshot import load_london_graph, load_or_build_base_graph
from unison.models import (
    AccessStop,
    CollectivePlan,
    CollectiveResult,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TransferLeg,
    TravellerRequest,
    format_clock_hhmm,
    parse_hhmmss,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex

CATEGORY_ORDER = ("Balanced", "Fastest", "Cheapest", "Maximum Time Together")


def _fare(j: IndividualJourney) -> str:
    if j.fare is None or j.fare.amount_pence is None:
        return "fare unknown"
    pink = f", touch pink reader at {', '.join(j.fare.pink_validator_stops)}" if j.fare.requires_pink_validator else ""
    return f"£{j.fare.amount_pence / 100:.2f}{pink}"


def _steps(graph: TimetableGraph, j: IndividualJourney) -> list[str]:
    out = []
    for s in j.steps:
        if isinstance(s, RideLeg):
            seated = " (stay seated)" if s.in_seat_from_previous else ""
            out.append(
                f"{s.line_name}{seated}  {graph.stops[s.from_stop_id].name} {format_clock_hhmm(s.departure_sec)}"
                f" -> {graph.stops[s.to_stop_id].name} {format_clock_hhmm(s.arrival_sec)}  [{s.trip_id}]"
            )
        elif isinstance(s, TransferLeg) and (s.walk_seconds or s.min_required_seconds):
            secs = max(s.walk_seconds, s.min_required_seconds)
            out.append(f"  {s.kind} {secs // 60}m{secs % 60:02d}s ({s.certainty}, {s.provenance})")
    return out


def _journey_line(j: IndividualJourney, delay: int | None = None) -> str:
    d = "" if delay is None else f", {delay // 60:+d} min vs earliest"
    return (
        f"leave {format_clock_hhmm(j.leave_origin_sec)} -> arrive {format_clock_hhmm(j.arrival_sec)}{d}; "
        f"ride {j.riding_sec // 60}m, walk {j.walking_sec // 60}m, wait {j.waiting_and_dwell_sec // 60}m, "
        f"{j.vehicle_changes} change(s); {_fare(j)}"
    )


def _money(pence: int | None) -> str:
    return "unknown" if pence is None else f"£{pence / 100:.2f}"


def _comparison_lines(graph: TimetableGraph, plan: CollectivePlan) -> list[str]:
    """Per-person comparison against each traveller's own best separate journey."""
    if not plan.comparison:
        return []
    lines = ["  Per person (vs their own fastest separate journey):"]
    for t, c in sorted(plan.comparison.items()):
        if c.baseline_ties_unpriced:
            money = "saving withheld (a tied separate journey has no price)"
        elif c.saving_pence is None:
            money = "saving unknown"
        elif c.saving_pence >= 0:
            money = f"saves {_money(c.saving_pence)}"
        else:
            money = f"costs {_money(-c.saving_pence)} more"
        ties = f"; tied separate fares {', '.join(_money(x) for x in c.baseline_tie_fares)}"             if len(c.baseline_tie_fares) > 1 else ""
        tight = ""
        if c.tightest_connection is not None:
            spare, stop, cert = c.tightest_connection
            name = graph.stops[stop].name if stop in graph.stops else stop
            tight = f"; tightest change {spare // 60}m{spare % 60:02d}s spare at {name} ({cert})"
        for spare, stop, cert in c.fragile_connections:
            name = graph.stops[stop].name if stop in graph.stops else stop
            tight += f"; FRAGILE change {spare // 60}m{spare % 60:02d}s spare at {name} ({cert})"
        lines.append(
            f"    {t}: arrive {format_clock_hhmm(c.arrive_sec)} ({c.extra_time_sec // 60:+d} min vs "
            f"{format_clock_hhmm(c.baseline_arrive_sec)}), {_money(c.fare_pence)} vs {_money(c.baseline_fare_pence)} "
            f"-> {money}{ties}; with {', '.join(c.companions) or 'nobody'} for {c.shared_moving_sec // 60} min, "
            f"alone {c.alone_moving_sec // 60} min{tight}"
        )
    return lines


def _plan_block(graph: TimetableGraph, plan: CollectivePlan) -> list[str]:
    lines = [f"  {plan.explanation}", f"  Found by: {plan.source or 'unknown'}"]
    lines.extend(_comparison_lines(graph, plan))
    for ev in plan.events:
        lines.append(f"  {format_clock_hhmm(ev.time_sec)}  {ev.description}")
    for tid, j in sorted(plan.journeys.items()):
        lines.append(f"  Traveller {tid}: {_journey_line(j, plan.delay_vs_earliest_sec(tid))}")
        lines.extend(f"      {s}" for s in _steps(graph, j))
    return lines


def format_result_report(graph: TimetableGraph, result: CollectiveResult) -> str:
    lines = [
        f"Unison collective routing | graph {result.graph_version}",
        f"Status: {result.status}",
        f"Search: {result.search_diagnostics}",
        *(f"Coverage: {x}" for x in result.coverage.get("limits", [])),
        "",
        "Earliest individual arrivals (same readiness clock):",
    ]
    for tid, j in sorted(result.baselines.items()):
        lines.append(f"  {tid}: {_journey_line(j)}")
        lines.extend(f"      {s}" for s in _steps(graph, j))
    if result.conflicts:
        lines.append("")
        lines.extend(f"Notice: {c}" for c in result.conflicts)
    shown: list[int] = []
    for cat in CATEGORY_ORDER:
        plan = result.recommended_by_category.get(cat)
        if plan is None or id(plan) in shown:
            continue
        shown.append(id(plan))
        notes = result.coverage.get("category_notes", {})
        lines += ["", f"=== {', '.join(plan.categories) or cat} ==="]
        lines += [f"  ({notes[c]})" for c in plan.categories if c in notes]
        lines += _plan_block(graph, plan)
    if result.alternatives:
        lines += ["", "All non-dominated shared plans (accompanied passenger-minutes; delay per traveller):"]
        for p in result.alternatives:
            delays = " ".join(f"{t}{p.delay_vs_earliest_sec(t) // 60:+d}" for t in sorted(p.journeys))
            fare = f"£{p.total_known_fare_pence / 100:.2f}" if p.all_fares_known else "fare unknown"
            lines.append(
                f"  {p.accompanied_person_moving_sec / 60:5.1f}  {delays:22s} {fare:12s} {p.source:16s} "
                f"{', '.join(p.categories)}"
            )
    return "\n".join(lines)


def _destination_access(graph, token: str, policy: TransferPolicy, radius_m: float, grid) -> tuple[AccessStop, ...]:
    stops = graph.resolve_query_stops(token)
    if not stops:
        return ()
    if radius_m <= 0:
        return tuple(AccessStop(s, 0) for s in stops)
    for sid in stops:
        st = graph.stops[sid]
        if st.lat is not None and st.lon is not None:
            return access_stops_near(graph, st.lat, st.lon, policy, radius_m, grid)
    return tuple(AccessStop(s, 0) for s in stops)


def main(argv: list[str] | None = None) -> int:
    load_env()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Unison London collective routing prototype.")
    sub = parser.add_subparsers(dest="command")

    b = sub.add_parser("build", help="Parse data/raw into a cached snapshot under data/processed")
    b.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    b.add_argument("--date", default="2026-12-18")
    b.add_argument("--window", default="17:00-24:00", help="Service-day window HH:MM-HH:MM")

    t = sub.add_parser("prepare", help="Download fresh feeds and build the timetable for one trial date")
    t.add_argument("--date", required=True)
    t.add_argument("--window", default="17:00-24:00", help="Service-day window HH:MM-HH:MM")
    t.add_argument("--refresh", action="store_true", help="Download the feeds again")
    t.add_argument("--without-tfl-changes", action="store_true", help="Skip TfL's change times: practice only")

    p = sub.add_parser("plan", help="Plan a collective journey")
    p.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    p.add_argument("--date", default="2026-12-18")
    p.add_argument("--window", default="17:00-24:00")
    p.add_argument("--time", default="19:30")
    p.add_argument("--origin", default="940GZZLUWCY", help="Shared origin stop/station code")
    p.add_argument("--destinations", nargs="+", default=["910GPCKHMRY", "910GDEPTFD"],
                   help="One station code per traveller (treated as a station-centred point)")
    p.add_argument("--max-detour-min", type=int, default=18,
                   help="Search bound per traveller relative to their earliest arrival")
    p.add_argument("--access-radius-m", type=float, default=800.0,
                   help="Walkable stops around each destination station (0 = the station only)")
    p.add_argument("--station-access-sec", type=int, default=180)
    p.add_argument("--no-split-tree", action="store_true", help="Use only the heuristic menu search")

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("build", "prepare", "plan", "-h", "--help"):
        argv = ["plan", *argv]  # `plan` is the default command
    args = parser.parse_args(argv)
    command = args.command
    lo, hi = (parse_hhmmss(x) for x in args.window.split("-"))

    if command == "build":
        load_or_build_base_graph(args.raw_dir, args.date, (lo, hi))
        return 0

    if command == "prepare":
        from unison.ingestion.prepare import PrepareError, prepare

        try:
            print(json.dumps(prepare(args.date, (lo, hi), refresh=args.refresh,
                                     tfl_changes=not args.without_tfl_changes), indent=1))
        except PrepareError as exc:
            print(f"Not prepared: {exc}", file=sys.stderr)
            return 1
        return 0

    policy = TransferPolicy(station_access_sec=args.station_access_sec)
    graph = load_london_graph(policy, args.raw_dir, args.date, (lo, hi))
    index = CompiledTimetableIndex.build(graph)
    t_sec = parse_hhmmss(args.time)
    if not lo <= t_sec <= hi - 3600:
        print(f"Query time must fall inside the snapshot window {args.window} with an hour to spare",
              file=sys.stderr)
        return 1
    origins = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(args.origin))
    if not origins:
        print(f"Could not resolve origin {args.origin!r}", file=sys.stderr)
        return 1
    grid = boardable_grid(graph)
    travellers = []
    for i, tok in enumerate(args.destinations):
        dest = _destination_access(graph, tok, policy, args.access_radius_m, grid)
        if not dest:
            print(f"Could not resolve destination {tok!r}", file=sys.stderr)
            return 1
        travellers.append(TravellerRequest(chr(ord("A") + i), origins, dest, t_sec, args.max_detour_min * 60))

    res = plan_collective_journey(index, tuple(travellers), use_split_tree=not args.no_split_tree)
    print(format_result_report(graph, res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
