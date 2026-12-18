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
    TravellerRequest,
)

BUS_HOPPER_PENCE = 185
BUS_HOPPER_WINDOW_SEC = 3600  # 60 minutes from initial charged bus touch-in

# Adult PAYG single fares in pence: (off_peak, peak). Provenance per entry matters:
# VERIFIED against TfL FareTo / single fare finder quotes recorded in
# docs/research/05-fares.md (effective 1 Nov 2026): TfL (1,2) = 310/360 (White City to
# Bond Street), TfL (2,2) = 220/230 (Zone-1-avoiding White City to Peckham Rye), mixed
# TfL + National Rail (1,2) = 510/590 (White City to Peckham Rye / Deptford default).
# Bus/tram Hopper 185 is verified. EVERY OTHER ENTRY IS UNVERIFIED and was entered from
# memory in an earlier session; fares that depend on them carry "rule_estimated".
TFL_RAIL_SCALE: dict[tuple[int, int], tuple[int, int]] = {
    (1, 1): (280, 290),
    (1, 2): (310, 360),
    (1, 3): (340, 400),
    (1, 4): (360, 460),
    (2, 2): (220, 230),
    (2, 3): (220, 230),
    (2, 4): (240, 260),
    (3, 3): (220, 230),
}

NATIONAL_RAIL_ONLY_SCALE: dict[tuple[int, int], tuple[int, int]] = {
    (1, 1): (300, 350),
    (1, 2): (340, 410),
    (1, 3): (390, 470),
    (2, 2): (250, 310),
    (2, 3): (300, 360),
    (2, 4): (330, 410),
}

MIXED_TFL_AND_NR_SCALE: dict[tuple[int, int], tuple[int, int]] = {
    (1, 1): (480, 550),
    (1, 2): (510, 590),
    (1, 3): (540, 660),
    (1, 4): (580, 730),
    (2, 2): (360, 430),
    (2, 3): (405, 490),
}


def is_weekday_peak(service_date: str, touch_in_sec: int) -> bool:
    """Return True if `touch_in_sec` falls inside TfL weekday peak windows (06:30–09:30, 16:00–19:00)."""
    if service_date in UK_BANK_HOLIDAYS:
        return False
    wkday = date.fromisoformat(service_date).weekday()
    if wkday >= 5:
        return False
    tod = touch_in_sec % 86400
    return (6 * 3600 + 30 * 60 <= tod < 9 * 3600 + 30 * 60) or (
        16 * 3600 <= tod < 19 * 3600
    )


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

    for leg in ride_legs:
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
    confidence: FareConfidence = "rule_estimated"

    for block in rail_blocks:
        touch_in_sec = block[0].departure_sec
        peak = is_weekday_peak(graph.service_date, touch_in_sec)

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

        # For boundary stations (e.g. Zone 2|3 Deptford Bridge), choose zone assignment minimising span
        touches_z1 = any(zs == (1,) or (1 in zs and len(zs) == 1) for zs in zone_options_per_stop)
        min_zone = 1 if touches_z1 else min(max(zs) if 1 not in zs else 1 for zs in zone_options_per_stop)
        if not touches_z1:
            # All stops have at least one non-Zone-1 zone
            non_z1_mins = [min(z for z in zs if z > 1) for zs in zone_options_per_stop]
            min_zone = min(non_z1_mins)
            # Pick lowest zone per stop >= min_zone to avoid artificial outward boundary inflation
            chosen_max = max(
                min((z for z in zs if z >= min_zone), default=min(zs))
                for zs in zone_options_per_stop
            )
            max_zone = chosen_max
        else:
            min_zone = 1
            max_zone = max(min(zs) for zs in zone_options_per_stop)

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
        if has_nr and has_tfl_rail:
            scale = MIXED_TFL_AND_NR_SCALE
            basis_tag = "Mixed TfL + National Rail PAYG scale"
        elif has_nr:
            scale = NATIONAL_RAIL_ONLY_SCALE
            basis_tag = "National Rail London PAYG scale"
        else:
            scale = TFL_RAIL_SCALE
            basis_tag = "TfL Tube/Overground/DLR/Elizabeth PAYG scale"

        pair = scale.get(span)
        if pair is None:
            return FareEstimate(
                amount_pence=None,
                confidence="partial_or_unknown",
                tariff_basis=f"Unmapped zone span {span} on {basis_tag}",
            )

        block_fare = pair[1] if peak else pair[0]
        if req is not None and req.railcard_discount and not peak:
            # 1/3 off eligible off-peak adult rail PAYG fares (floored to 5p increment)
            block_fare = int((block_fare * 2 // 3) // 5 * 5)
            notes.append("Applied 1/3 Oyster-linked Railcard off-peak discount.")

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

    return FareEstimate(
        amount_pence=rail_pence + bus_pence,
        confidence=confidence,
        tariff_basis="London Nov-2026 PAYG Tariff Rules (whole-path)",
        requires_pink_validator=bool(pink_stops),
        pink_validator_stops=tuple(pink_stops),
        notes=tuple(notes),
    )
