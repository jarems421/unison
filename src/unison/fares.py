"""Whole-itinerary London PAYG Fare Evaluator (docs/research/05-fares.md).

Evaluates each traveller's complete end-to-end itinerary so that:
1. A rider continuing aboard through a companion's split station is NEVER charged twice.
2. Bus Hopper applies an exact 60-minute non-rolling window (185p per window, Nov 2026 tariff)
   anchored at each charged bus touch-in, persisting across intervening rail legs.
3. Zone-1 avoidance emits explicit Pink Card Reader tap instructions where required.
4. Mixed TfL Underground + National Rail journeys reflect the higher unintegrated mixed tariff
   unless using a TfL-priced interchange corridor, and missing zone data yields `amount_pence=None`
   (`partial_or_unknown`) so unknown prices can never falsely win `Cheapest`.
"""

from __future__ import annotations

from datetime import date

from unison.ingestion.txc import UK_BANK_HOLIDAYS
from unison.models import (
    FareConfidence,
    FareEstimate,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TransferLeg,
    TravellerRequest,
)

BUS_HOPPER_PENCE = 185
BUS_HOPPER_WINDOW_SEC = 3600  # 60 minutes from initial charged bus touch-in

# Adult PAYG single fares in pence: (off_peak, peak); None where the evidence gives no single
# value for that time class (an unknown fare, never a guess).
#
# VERIFIED 18 Dec 2026 against TfL's Single Fare Finder data (StopPoint/FareTo, adult pay as
# you go, valid 1 Nov 2026 to 1 Nov 2027) on two station pairs per cell, sampled from the
# timetable so that the train's own route stays within the cell's zones
# (experiments/10_fare_evidence/tariff_cells.py). A few time classes the sample left open were
# filled from the benchmark's dev split only. Cells whose samples disagreed are left out: those
# fares depend on the station pair (special fares, operators), not just the zones.
# The Engineering 2 values "entered from memory" were wrong in 16 of 29 benchmark comparisons.
TFL_RAIL_SCALE: dict[tuple[int, int], tuple[int | None, int | None]] = {
    (1, 1): (300, 310),
    (1, 2): (310, 360),
    (1, 3): (330, 390),
    (1, 4): (360, 480),
    (1, 5): (380, 530),
    (1, 6): (400, None),
    (1, 7): (520, None),
    (1, 9): (770, None),
    (2, 2): (220, 230),
    (2, 3): (230, 250),
    (2, 4): (240, 320),
    (2, 5): (None, 340),
    (2, 6): (None, 380),
    (2, 7): (370, None),
    (2, 8): (420, 710),
    (2, 9): (380, 590),
    (3, 3): (220, 230),
    (3, 4): (230, 250),
    (3, 5): (240, 320),
    (3, 6): (250, 340),
    (3, 9): (470, 780),
    (4, 4): (220, 230),
    (4, 5): (230, 250),
    (4, 7): (240, 340),
    (5, 5): (220, 230),
    (5, 7): (240, 310),
    (6, 7): (210, None),
    (7, 7): (200, 210),
    (7, 9): (220, 240),
}

# National Rail fares are point to point (TfL guidance), so a zonal scale is an approximation;
# these cells were consistent across their samples, and most are not TfL's values.
NATIONAL_RAIL_ONLY_SCALE: dict[tuple[int, int], tuple[int | None, int | None]] = {
    (1, 1): (300, 310),
    (1, 3): (370, 460),
    (1, 4): (400, 530),
    (1, 6): (520, None),
    (1, 7): (520, None),
    (1, 8): (570, None),
    (2, 3): (300, 360),
    (2, 4): (320, 400),
    (2, 5): (370, 480),
    (2, 6): (390, 550),
    (2, 8): (420, 650),
    (2, 9): (530, 730),
    (3, 3): (270, 300),
    (3, 4): (300, 360),
    (3, 5): (320, 400),
    (3, 6): (370, 480),
    (3, 8): (370, 580),
    (4, 4): (270, 300),
    (4, 5): (300, 360),
    (4, 6): (320, 400),
    (4, 8): (370, 480),
    (4, 9): (360, None),
    (5, 5): (270, 300),
    (5, 6): (300, 360),
    (5, 7): (240, 310),
    (5, 8): (370, 480),
    (5, 9): (300, 360),
    (6, 6): (270, 300),
    (6, 8): (320, 400),
    (6, 9): (200, 220),
    (7, 7): (200, 210),
}

# Mixed TfL and National Rail journeys are point to point and varied too much to tabulate. The
# Engineering 3 table kept one zones 1-2 cell from a single corridor, which then priced every mixed
# zones 1-2 journey (I037: 510p against an official 310p; review R5). It is empty; the quotes that
# corridor rests on are kept as station-pair facts below, for mixed journeys between those stations.
MIXED_TFL_AND_NR_SCALE: dict[tuple[int, int], tuple[int | None, int | None]] = {}

# Official default-route quotes (FareTo, adult PAYG, valid from 1 Nov 2026) for a whole rail
# journey between two stations, in that direction (docs/research/05-fares.md). Applied only to
# mixed journeys: a TfL-only route between the same stations has its own (lower) fare.
STATION_PAIR_FARES: dict[tuple[str, str], tuple[int, int]] = {
    ("940GZZLUWCY", "910GPCKHMRY"): (510, 590),
    ("940GZZLUWCY", "910GDEPTFD"): (510, 590),
}


def is_weekday_peak(service_date: str, touch_in_sec: int, into_zone1_from_outside: bool = False) -> bool:
    """TfL weekday peak (06:30-09:30, 16:00-19:00), except the evening inbound rule: a journey
    starting outside Zone 1 and ending in it is off-peak in the evening window (TfL fares
    guidance; review R5, I059 Colindale-Marylebone 17:26 is 360p, not 480p)."""
    if service_date in UK_BANK_HOLIDAYS:
        return False
    wkday = date.fromisoformat(service_date).weekday()
    if wkday >= 5:
        return False
    tod = touch_in_sec % 86400
    if 16 * 3600 <= tod < 19 * 3600:
        return not into_zone1_from_outside
    return 6 * 3600 + 30 * 60 <= tod < 9 * 3600 + 30 * 60


def _stop_zones(graph: TimetableGraph, stop_id: str) -> tuple[int, ...]:
    st = graph.stops.get(stop_id)
    if st and st.fare_zones:
        return st.fare_zones
    if st and st.parent_station:
        pst = graph.stops.get(st.parent_station)
        if pst and pst.fare_zones:
            return pst.fare_zones
    if st and st.hub_id:
        for other in graph.stops.values():
            if other.hub_id == st.hub_id and other.fare_zones:
                return other.fare_zones
    return ()


def _station_code(graph: TimetableGraph, stop_id: str) -> str:
    st = graph.stops.get(stop_id)
    return (st.parent_station or stop_id) if st else stop_id


def _evaluate_bus_hopper_pence(bus_boarding_times: list[int]) -> int:
    """Exact non-rolling 60-minute Hopper window calculation (`05-fares.md` §2)."""
    if not bus_boarding_times:
        return 0
    total = 0
    window_start: int | None = None
    for t in sorted(bus_boarding_times):
        if window_start is None or (t - window_start) > BUS_HOPPER_WINDOW_SEC:
            total += BUS_HOPPER_PENCE
            window_start = t
    return total


def evaluate_journey_fare(
    graph: TimetableGraph,
    journey: IndividualJourney,
    req: TravellerRequest | None = None,
) -> FareEstimate:
    """Compute per-person whole-path PAYG single fare estimate with explicit provenance."""
    ride_legs = [s for s in journey.steps if isinstance(s, RideLeg)]
    if not ride_legs:
        return FareEstimate(
            amount_pence=0,
            confidence="official_route_quote",
            tariff_basis="Walk-only itinerary (no transit fare)",
        )

    if req is not None and req.already_capped:
        # docs/research/05-fares.md: a generic "capped" toggle cannot give an exact marginal
        # charge (cap zones, remaining headroom and medium all matter), so report unknown.
        return FareEstimate(
            amount_pence=None,
            confidence="partial_or_unknown",
            tariff_basis="Traveller declared a daily/weekly cap; marginal charge depends on cap state",
            notes=("Marginal charge between £0.00 and the single fare; not estimated.",),
        )

    bus_boardings: list[int] = []
    # Group contiguous rail/tube/overground/dlr/elizabeth legs into continuous gated rail journeys.
    # An intervening bus leg breaks a rail gate sequence into two separate rail touches!
    rail_blocks: list[list[RideLeg]] = []
    current_rail_block: list[RideLeg] = []

    exits: list[str] = []
    for leg in journey.steps:
        if isinstance(leg, TransferLeg) and leg.kind == "escort":
            # Leaving the station to accompany someone home, then entering again: two journeys
            if current_rail_block:
                rail_blocks.append(current_rail_block)
                current_rail_block = []
            exits.append(leg.from_stop_id)
            continue
        if not isinstance(leg, RideLeg):
            continue
        if leg.mode in ("bus", "tram"):  # TfL bus and tram share the flat fare and Hopper
            if current_rail_block:
                rail_blocks.append(current_rail_block)
                current_rail_block = []
            bus_boardings.append(leg.departure_sec)
        else:
            current_rail_block.append(leg)
    if current_rail_block:
        rail_blocks.append(current_rail_block)

    bus_pence = _evaluate_bus_hopper_pence(bus_boardings)
    rail_pence = 0
    pink_stops: list[str] = []
    notes: list[str] = []
    # Evidence grade of each part; the fare takes the weakest (bus Hopper and TfL cells verified)
    grades: list[FareConfidence] = ["verified_tariff"] if bus_boardings else []

    for block in rail_blocks:
        touch_in_sec = block[0].departure_sec

        # Collect all stops traversed across every RideAtom in this continuous rail block
        touched_stop_ids: list[str] = []
        modes_in_block: set[str] = set()
        for leg in block:
            modes_in_block.add(leg.mode)
            if not touched_stop_ids:
                touched_stop_ids.append(leg.from_stop_id)
            for atom in leg.atoms:
                touched_stop_ids.append(atom.to_stop_id)

        # Verify zone coverage across all stops in block
        zone_options_per_stop: list[tuple[int, ...]] = []
        missing_zone = False
        for sid in touched_stop_ids:
            zs = _stop_zones(graph, sid)
            if not zs:
                missing_zone = True
                break
            zone_options_per_stop.append(zs)

        if missing_zone:
            return FareEstimate(
                amount_pence=None,
                confidence="partial_or_unknown",
                tariff_basis="Incomplete fare-zone metadata on one or more rail stops",
                notes=("Unknown total fare: excluded from winning Cheapest comparisons.",),
            )

        # Boundary stations (e.g. Zone 2|3) take whichever zone gives the narrowest span: try each
        # candidate lowest zone, give every stop its smallest zone at or above it (review R5: a
        # 2|3 -> 3 journey spans zone 3 only, not 2-3).
        best_span: tuple[int, int] | None = None
        for m in sorted({z for zs in zone_options_per_stop for z in zs}):
            chosen = [min((z for z in zs if z >= m), default=None) for zs in zone_options_per_stop]
            if None in chosen:
                continue
            span = (min(chosen), max(chosen))  # type: ignore[type-var]
            if best_span is None or (span[1] - span[0], span[1]) < (best_span[1] - best_span[0], best_span[1]):
                best_span = span
        min_zone, max_zone = best_span  # type: ignore[misc]
        starts_z1 = 1 in zone_options_per_stop[0]
        ends_z1 = 1 in zone_options_per_stop[-1]
        peak = is_weekday_peak(graph.service_date, touch_in_sec, into_zone1_from_outside=ends_z1 and not starts_z1)

        # Check Pink Card Reader requirement when avoiding Zone 1 between inner multi-zone points
        if min_zone >= 2:
            for leg in block[:-1]:
                st = graph.stops.get(leg.to_stop_id)
                if st and st.has_pink_validator:
                    lbl = st.name
                    if lbl not in pink_stops:
                        pink_stops.append(lbl)

        has_nr = "national-rail" in modes_in_block
        has_tfl_rail = bool(
            modes_in_block & {"underground", "dlr", "overground", "elizabeth-line", "tram"}
        )

        span = (min_zone, max(min_zone, max_zone))
        ends = (_station_code(graph, touched_stop_ids[0]), _station_code(graph, touched_stop_ids[-1]))
        if has_nr and has_tfl_rail and ends in STATION_PAIR_FARES:
            scale = {span: STATION_PAIR_FARES[ends]}
            basis_tag = f"Official default-route quote {ends[0]}->{ends[1]}"
            grades.append("official_route_quote")
        elif has_nr and has_tfl_rail:
            scale = MIXED_TFL_AND_NR_SCALE
            basis_tag = "Mixed TfL + National Rail PAYG scale"
        elif has_nr:
            scale = NATIONAL_RAIL_ONLY_SCALE
            basis_tag = "National Rail London PAYG scale (zonal approximation of point-to-point fares)"
            grades.append("rule_estimated")
        else:
            scale = TFL_RAIL_SCALE
            basis_tag = "TfL Tube/Overground/DLR/Elizabeth PAYG scale"
            grades.append("verified_tariff")

        pair = scale.get(span)
        if pair is None:
            return FareEstimate(
                amount_pence=None,
                confidence="partial_or_unknown",
                tariff_basis=f"Unmapped zone span {span} on {basis_tag}",
            )

        block_fare = pair[1] if peak else pair[0]
        if block_fare is None:
            return FareEstimate(
                amount_pence=None,
                confidence="partial_or_unknown",
                tariff_basis=f"No single verified {'peak' if peak else 'off-peak'} fare for zones {span} on {basis_tag}",
            )
        if req is not None and req.railcard_discount and not peak:
            # 1/3 off eligible off-peak adult rail PAYG fares (floored to 5p increment)
            block_fare = int((block_fare * 2 // 3) // 5 * 5)
            notes.append("Applied 1/3 Oyster-linked Railcard off-peak discount.")
            grades.append("rule_estimated")

        rail_pence += block_fare
        notes.append(
            f"{basis_tag} Z{span[0]}-Z{span[1]} ({'Peak' if peak else 'Off-Peak'}): £{block_fare/100:.2f}"
        )

    if bus_boardings:
        notes.append(
            f"TfL Bus Hopper ({len(bus_boardings)} boarding(s)): £{bus_pence/100:.2f}"
        )
    if pink_stops:
        notes.append(
            f"Touch pink card reader at {', '.join(pink_stops)} to confirm Zone-1 avoidance."
        )
    for stop in exits:
        notes.append(f"Touch out at {stop} to accompany a companion, then touch in again: two journeys.")

    order = ("partial_or_unknown", "rule_estimated", "verified_tariff", "official_route_quote")
    confidence = min(grades, key=order.index) if grades else "verified_tariff"
    return FareEstimate(
        amount_pence=rail_pence + bus_pence,
        confidence=confidence,
        tariff_basis="London Nov-2026 PAYG Tariff Rules (whole-path)",
        requires_pink_validator=bool(pink_stops),
        pink_validator_stops=tuple(pink_stops),
        notes=tuple(notes),
    )
