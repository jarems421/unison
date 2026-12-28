"""Core domain and timetable models for Unison collective routing."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Literal


TransferProvenance = Literal[
    "in_seat_continuation",
    "same_platform",
    "station_pathway_measured",
    "feed_transfer_rule",
    "tfl_planner_model",
    "tfl_station_values",
    "traveller_timed",
    "station_layout_model",
    "hub_interchange_policy",
    "rail_to_street_estimate",
    "street_walk_estimate",
]

# How much a transfer time can be trusted, strongest first:
# - verified:  checked against a measurement or a deterministic test fixture
# - published: taken from an official feed rule (e.g. National Rail minimum connection time)
# - assumed:   a hand-entered policy value with no measurement behind it
# - estimated: a generic default (same-stop buffer, configured station default)
# - uncertain: derived from straight-line geometry; needs measurement before it is trusted
TransferCertainty = Literal["verified", "published", "assumed", "estimated", "uncertain"]

CERTAINTY_RANK: dict[str, int] = {"verified": 0, "published": 1, "assumed": 2, "estimated": 3, "uncertain": 4}

# When two sources describe the same directed stop pair, the more authoritative one wins,
# even if it is slower. A hand-entered guess must never shorten a published minimum.
PROVENANCE_PRECEDENCE: dict[str, int] = {
    "in_seat_continuation": 0,
    "station_pathway_measured": 1,
    "feed_transfer_rule": 2,
    # TfL's planner allowances (Wi-Fi-calibrated model, Engineering 3 survey): weaker than a
    # published rule, stronger than any Unison default, assumption or straight-line estimate
    "tfl_planner_model": 3,
    # Station change times (ingestion.change_times): TfL's released values, travellers' timings and a
    # prediction from the station's layout. Wiring keeps the longer of these and a stronger source.
    "tfl_station_values": 4,
    "traveller_timed": 5,
    "station_layout_model": 6,
    "hub_interchange_policy": 7,
    "same_platform": 8,
    "rail_to_street_estimate": 9,
    "street_walk_estimate": 10,
}

FareConfidence = Literal["official_route_quote", "verified_tariff", "rule_estimated", "partial_or_unknown"]

# Prices good enough to decide a ranking, a dominance or a saving: an official route quote or a
# tariff cell verified against TfL's fares. An approximation ("rule_estimated") is shown, labelled,
# but never decides anything (Engineering 4, review R5).
DECISION_GRADE: tuple[str, ...] = ("official_route_quote", "verified_tariff")


def decision_fare(fare: "FareEstimate | None") -> int | None:
    return fare.amount_pence if fare is not None and fare.confidence in DECISION_GRADE else None


def format_hhmmss(seconds: int) -> str:
    """Format service-day seconds (including >= 86400 post-midnight) as HH:MM:SS."""
    neg = seconds < 0
    val = abs(int(seconds))
    h, rem = divmod(val, 3600)
    m, s = divmod(rem, 60)
    prefix = "-" if neg else ""
    return f"{prefix}{h:02d}:{m:02d}:{s:02d}"


def format_clock_hhmm(seconds: int) -> str:
    """Format service-day seconds as wall-clock HH:MM (+1d if >= 24:00)."""
    days, rem = divmod(int(seconds), 86400)
    h, rem2 = divmod(rem, 3600)
    m = rem2 // 60
    suffix = f" (+{days}d)" if days > 0 else ""
    return f"{h:02d}:{m:02d}{suffix}"


def parse_hhmmss(text: str) -> int:
    """Parse HH:MM or HH:MM:SS (supporting GTFS extended hours >= 24) to seconds."""
    parts = text.strip().split(":")
    if len(parts) == 2:
        h, m = int(parts[0]), int(parts[1])
        s = 0
    elif len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), int(float(parts[2]))
    else:
        raise ValueError(f"Invalid time string: {text!r}")
    return h * 3600 + m * 60 + s


@dataclass(frozen=True)
class Stop:
    stop_id: str
    name: str
    lat: float | None = None
    lon: float | None = None
    mode_hint: str = "rail"  # rail, underground, overground, dlr, bus, hub
    parent_station: str | None = None
    hub_id: str | None = None
    crs_code: str | None = None
    fare_zones: tuple[int, ...] = ()
    has_pink_validator: bool = False
    source: str = "unknown"


@dataclass(frozen=True, slots=True)
class TransferEdge:
    from_stop_id: str
    to_stop_id: str
    min_seconds: int
    walk_seconds: int
    provenance: TransferProvenance
    certainty: TransferCertainty = "estimated"
    distance_m: float | None = None
    notes: str = ""
    # Engineering 4.6: the change time for a typical walker (the calibrated policy) when the graph
    # was wired for slower walkers (`RELIABLE_POLICY`); None means the same as `min_seconds`.
    typical_seconds: int | None = None

    @property
    def board_after_sec(self) -> int:
        """Earliest boarding after starting this change: the minimum, and never less than the
        walk itself (a walk longer than a published minimum still has to be walked). Search,
        reconstruction and replay all use this one rule."""
        return max(self.min_seconds, self.walk_seconds)


@dataclass(frozen=True, slots=True)
class StopCall:
    seq: int
    stop_id: str
    arrival_sec: int
    departure_sec: int
    pickup_allowed: bool = True
    dropoff_allowed: bool = True


@dataclass(frozen=True)
class Trip:
    trip_id: str
    service_date: str  # YYYY-MM-DD
    route_id: str
    line_name: str
    mode: str  # underground, overground, elizabeth-line, national-rail, dlr, bus
    operator: str
    calls: tuple[StopCall, ...]
    source_feed: str = "unknown"
    is_frequency_expanded: bool = False
    headsign: str = ""


InSeatKind = Literal["continuation", "division", "join"]


@dataclass(frozen=True)
class InSeatLink:
    """Stay aboard from a named call of one dated trip onto a named call of another
    (GTFS `transfer_type=4`). Both calls are at the same station and the onward call
    departs no earlier than the arrival.

    * continuation: the first trip ends and the second starts at that call
    * division: the first trip carries on elsewhere; a portion becomes the second trip
    * join: the first trip ends; its portion couples to the second, already running
    """

    from_trip_id: str
    from_seq: int
    to_trip_id: str
    to_seq: int
    kind: InSeatKind = "continuation"


@dataclass(frozen=True, slots=True)
class RideAtom:
    """An elementary vehicle movement between two consecutive calls of a dated trip.

    The canonical movement identity is (trip_id, from_seq). `physical_run_id` equals
    the trip id: portions that join or divide are separate trips, so two travellers
    only "share" a movement when they are on the same trip between the same calls.
    """

    service_date: str
    physical_run_id: str
    trip_id: str
    from_seq: int
    to_seq: int
    from_stop_id: str
    to_stop_id: str
    departure_sec: int
    arrival_sec: int
    mode: str
    line_name: str

    @property
    def duration_sec(self) -> int:
        return max(0, self.arrival_sec - self.departure_sec)


@dataclass
class TimetableGraph:
    """Versioned, read-only-intended multimodal timetable and directed transfer graph."""

    graph_version: str
    service_date: str
    stops: dict[str, Stop] = field(default_factory=dict)
    trips: dict[str, Trip] = field(default_factory=dict)
    transfers_from: dict[str, list[TransferEdge]] = field(default_factory=dict)
    # (from_trip_id, from_seq) -> stay-aboard links leaving that call
    in_seat_links: dict[tuple[str, int], list[InSeatLink]] = field(default_factory=dict)
    # Directed stop pairs where a source forbids changing (GTFS transfer_type=3)
    prohibited_transfers: set[tuple[str, str]] = field(default_factory=set)
    # Source rows deliberately not applied, by reason (never silently defaulted)
    ingestion_exceptions: dict[str, int] = field(default_factory=dict)
    unresolved_stops: set[str] = field(default_factory=set)
    conflict_log: list[str] = field(default_factory=list)
    manifest_summary: dict[str, str] = field(default_factory=dict)
    # (kind 'walk' | 'bound', from station, to station, from line, to line) -> seconds, from the
    # TfL planner survey (ingestion.interchange_survey)
    planner_interchanges: dict[tuple[str, str, str, str, str], int] = field(default_factory=dict)
    # ingestion.change_times: how long changes between lines take at each station, as generated
    change_times: dict | None = None
    # Stations (or stops) whose fare zones came from the StopPoint table, not the station export
    zones_from_stoppoint: set[str] = field(default_factory=set)
    # Service-day clock window the timetable covers: every trip departing inside it is present in
    # full; nothing that starts after it is. None means the graph is complete (test fixtures).
    # A search reaching past the end cannot prove that no journey exists (Engineering 4.5).
    time_window_sec: tuple[int, int] | None = None

    def add_stop(self, stop: Stop) -> None:
        self.stops[stop.stop_id] = stop

    def add_transfer(self, edge: TransferEdge) -> None:
        """Insert a directed transfer; when two describe the same pair, keep the stronger.

        Stronger means more authoritative provenance, then stronger certainty. Two published
        minima for the same pair are both constraints, so the larger one binds. Otherwise a
        tie keeps the slower value: a guess must never shorten a stronger rule.
        """
        if (edge.from_stop_id, edge.to_stop_id) in self.prohibited_transfers:
            self.note_exception("transfer_blocked_by_prohibition")
            return
        existing = self.transfers_from.setdefault(edge.from_stop_id, [])
        for idx, cur in enumerate(existing):
            if cur.to_stop_id != edge.to_stop_id:
                continue
            if edge.certainty == cur.certainty == "published" and edge.provenance == cur.provenance:
                if edge.min_seconds > cur.min_seconds:
                    existing[idx] = edge
                return
            new_key = (PROVENANCE_PRECEDENCE[edge.provenance], CERTAINTY_RANK[edge.certainty], -edge.min_seconds)
            cur_key = (PROVENANCE_PRECEDENCE[cur.provenance], CERTAINTY_RANK[cur.certainty], -cur.min_seconds)
            if new_key < cur_key:
                existing[idx] = edge
            return
        existing.append(edge)

    def transfer_options(self, stop_id: str, default_same_stop_sec: int) -> list[TransferEdge]:
        """Every change available after alighting at `stop_id`: explicit edges plus, if there
        is no explicit same-stop edge and the same-stop change is not prohibited, a default
        buffer. Search and replay both use this, so they cannot disagree about what is legal."""
        edges = [e for e in self.transfers_from.get(stop_id, ())
                 if (e.from_stop_id, e.to_stop_id) not in self.prohibited_transfers]
        if (stop_id, stop_id) not in self.prohibited_transfers and not any(e.to_stop_id == stop_id for e in edges):
            edges.append(TransferEdge(stop_id, stop_id, default_same_stop_sec, 0, "same_platform", "estimated",
                                      notes="Default same-stop minimum transfer buffer"))
        return edges

    def note_exception(self, reason: str, count: int = 1) -> None:
        self.ingestion_exceptions[reason] = self.ingestion_exceptions.get(reason, 0) + count

    def add_trip(self, trip: Trip) -> None:
        if len(trip.calls) < 2:
            return
        self.trips[trip.trip_id] = trip

    def add_in_seat_link(self, link: InSeatLink) -> None:
        self.in_seat_links.setdefault((link.from_trip_id, link.from_seq), []).append(link)

    def physical_run_id(self, trip_id: str) -> str:
        """Movement identity is the trip itself (see RideAtom)."""
        return trip_id

    def hub_or_parent(self, stop_id: str) -> str:
        st = self.stops.get(stop_id)
        if st is None:
            return stop_id
        return st.hub_id or st.parent_station or stop_id

    def stop_label(self, stop_id: str) -> str:
        st = self.stops.get(stop_id)
        return f"{st.name} ({stop_id})" if st else stop_id

    def resolve_query_stops(self, token: str) -> list[str]:
        """Resolve a stop_id, parent_station, hub_id, or CRS code to concrete boardable stop_ids."""
        if token in self.stops:
            children = [
                sid
                for sid, s in self.stops.items()
                if (s.parent_station == token or s.hub_id == token) and sid != token
            ]
            return sorted(set([token] + children))
        matched = [
            sid
            for sid, s in self.stops.items()
            if s.parent_station == token or s.hub_id == token or s.crs_code == token
        ]
        if matched:
            return sorted(set(matched))
        token_low = token.lower()
        by_name = [
            sid for sid, s in self.stops.items() if s.name.lower() == token_low
        ]
        return sorted(set(by_name))


@dataclass(frozen=True)
class AccessStop:
    stop_id: str
    walk_seconds: int = 0
    notes: str = ""


@dataclass(frozen=True)
class OnboardState:
    """Represents a traveller already aboard a dated vehicle run approaching `next_call_seq`.

    `basis` says what the claim rests on. "schedule": the traveller says which dated trip they
    are on, and the timetable must place that trip between the previous call and the next one
    at the request time (Engineering 4.5, review F10). "live" (a matched vehicle observation) is
    not supported until live overlays are versioned; such a request is refused, never guessed.
    """

    trip_id: str
    next_call_seq: int
    basis: Literal["schedule", "live"] = "schedule"


@dataclass(frozen=True)
class TravellerRequest:
    traveller_id: str
    origins: tuple[AccessStop, ...]
    destinations: tuple[AccessStop, ...]
    ready_time_sec: int
    max_detour_sec: int = 900  # default 15 min exploration bound, not a universal UX cap
    already_capped: bool = False
    railcard_discount: bool = False
    onboard: OnboardState | None = None


COMPANION_MODES = ("shared_segment", "final_ride", "station_handoff", "escort_to_destination")
SHARED_MEASURES = ("total", "continuous")


@dataclass(frozen=True)
class CompanionConstraint:
    """Explicit strict co-travel or deliberate accompaniment requirement (GRP-09, GRP-10).

    Every mode needs the members to ride the same movements for at least `min_shared_sec`:
    in total (`measure="total"`) or in one uninterrupted stretch all of them ride, staying aboard
    or across a stay-aboard link together (`measure="continuous"`). The modes then add, for the
    `escorted_traveller_id` (the recipient) and every other member (an escort):

    * shared_segment: nothing more.
    * final_ride: escorts ride the recipient's last movement with them. This is the weaker
      relation Engineering 4 checked under the name escort_to_destination; it promises nothing
      about getting off or reaching the door.
    * station_handoff: final_ride, and every escort gets off at that same call with the recipient
      (an agreed handover at the station, not delivery beyond it).
    * escort_to_destination: station_handoff, and every escort accompanies the recipient to their
      destination: either finishing with the same final walk, or walking there and back (a
      recorded `escort` leg of twice the recipient's time from the platform to the door) and then
      travelling on. Escorts may take `extra_allowance_sec` beyond their own detour allowance for
      this, knowingly; the onward journey must still reach their own destination in time.

    The mode is validated when a request is planned: an unknown mode is refused, never read as
    ordinary sharing (review F3).
    """

    traveller_ids: tuple[str, ...]
    mode: str = "shared_segment"
    escorted_traveller_id: str | None = None
    min_shared_sec: int = 120
    measure: str = "total"
    extra_allowance_sec: int = 0

    @property
    def escorts(self) -> tuple[str, ...]:
        if self.mode == "shared_segment" or self.escorted_traveller_id is None:
            return ()
        return tuple(t for t in self.traveller_ids if t != self.escorted_traveller_id)


@dataclass(frozen=True)
class RideLeg:
    kind: Literal["ride"] = "ride"
    trip_id: str = ""
    physical_run_id: str = ""
    route_id: str = ""
    line_name: str = ""
    mode: str = ""
    operator: str = ""
    from_stop_id: str = ""
    to_stop_id: str = ""
    from_seq: int = 0
    to_seq: int = 0
    departure_sec: int = 0
    arrival_sec: int = 0
    atoms: tuple[RideAtom, ...] = ()
    in_seat_from_previous: bool = False

    @property
    def moving_seconds(self) -> int:
        return sum(a.duration_sec for a in self.atoms)


@dataclass(frozen=True)
class TransferLeg:
    """A leg on foot. `escort`: leave the network at a stop to walk a companion to their door and
    back (from_stop_id == to_stop_id), then start afresh there, as from an origin."""

    kind: Literal["walk", "access", "egress", "transfer", "escort"] = "transfer"
    from_stop_id: str = ""
    to_stop_id: str = ""
    start_sec: int = 0
    end_sec: int = 0
    walk_seconds: int = 0
    min_required_seconds: int = 0
    provenance: str = "street_walk_estimate"
    certainty: TransferCertainty = "estimated"
    typical_seconds: int | None = None  # the edge's typical-walker time (TransferEdge.typical_seconds)

    @property
    def slack_seconds(self) -> int:
        return max(0, (self.end_sec - self.start_sec) - self.min_required_seconds)


JourneyStep = RideLeg | TransferLeg


@dataclass(frozen=True)
class FareEstimate:
    amount_pence: int | None
    confidence: FareConfidence
    tariff_basis: str
    requires_pink_validator: bool = False
    pink_validator_stops: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class IndividualJourney:
    traveller_id: str
    ready_time_sec: int
    leave_origin_sec: int
    arrival_sec: int
    steps: tuple[JourneyStep, ...]
    fare: FareEstimate | None = None
    # Already riding the first movement when the request was made (an onboard request). Replay
    # checks it against the request; events use it so that rider is never told to board.
    started_aboard: bool = False

    @property
    def elapsed_from_readiness_sec(self) -> int:
        return self.arrival_sec - self.ready_time_sec

    @property
    def duration_after_leaving_sec(self) -> int:
        return self.arrival_sec - self.leave_origin_sec

    @property
    def home_hold_sec(self) -> int:
        """Time traveller can stay at origin before leaving to synchronize downstream join."""
        return max(0, self.leave_origin_sec - self.ready_time_sec)

    @property
    def riding_sec(self) -> int:
        """Riding time from readiness onwards (a ride already in progress counts its remainder)."""
        return sum(a.duration_sec for a in self.ride_atoms)

    @property
    def walking_sec(self) -> int:
        return sum(s.walk_seconds for s in self.steps if isinstance(s, TransferLeg))

    @property
    def waiting_and_dwell_sec(self) -> int:
        return max(
            0,
            self.duration_after_leaving_sec - self.riding_sec - self.walking_sec,
        )

    @property
    def vehicle_changes(self) -> int:
        rides = [s for s in self.steps if isinstance(s, RideLeg) and not s.in_seat_from_previous]
        return max(0, len(rides) - 1)

    @property
    def ride_atoms(self) -> tuple[RideAtom, ...]:
        """Movements from readiness onwards. For a traveller already aboard, the movement in
        progress is clipped to start at the request time, so history never counts towards
        shared time, companion requirements or comparisons."""
        out: list[RideAtom] = []
        for s in self.steps:
            if isinstance(s, RideLeg):
                for a in s.atoms:
                    # history: departed before the request and over by then (a zero-second movement
                    # leaving at the request moment is still ridden: Engineering 4.5)
                    if a.arrival_sec <= self.ready_time_sec and a.departure_sec < self.ready_time_sec:
                        continue
                    if a.departure_sec < self.ready_time_sec:
                        a = replace(a, departure_sec=self.ready_time_sec)
                    out.append(a)
        return tuple(out)

    @property
    def has_uncertain_transfer(self) -> bool:
        return any(
            isinstance(s, TransferLeg) and s.certainty == "uncertain"
            for s in self.steps
        )


def seated_successors(j: IndividualJourney) -> dict[tuple[str, int], tuple[str, int]]:
    """Movement -> the next movement this traveller rides without leaving their seat: the next
    call of the same trip, or the first movement after a stay-aboard link. A change of vehicle,
    even to the same line, is an interruption."""
    out: dict[tuple[str, int], tuple[str, int]] = {}
    prev: tuple[str, int] | None = None
    for s in j.steps:
        if isinstance(s, RideLeg):
            for k, a in enumerate(a for a in s.atoms
                                  if not (a.arrival_sec <= j.ready_time_sec and a.departure_sec < j.ready_time_sec)):
                key = (a.trip_id, a.from_seq)
                if prev is not None and (k > 0 or s.in_seat_from_previous):
                    out[prev] = key
                prev = key
        else:
            prev = None
    return out


def pair_continuous_sec(journeys: dict[str, IndividualJourney]) -> dict[tuple[str, str], int]:
    """For each pair, the longest run of consecutive movements both ride without interruption
    (see `seated_successors`), in moving seconds counted from readiness."""
    dur: dict[tuple[str, int], int] = {}
    moves: dict[str, set[tuple[str, int]]] = {}
    succ: dict[str, dict] = {}
    for t, j in journeys.items():
        moves[t] = set()
        for a in j.ride_atoms:
            dur[(a.trip_id, a.from_seq)] = a.duration_sec
            moves[t].add((a.trip_id, a.from_seq))
        succ[t] = seated_successors(j)
    out: dict[tuple[str, str], int] = {}
    ids = sorted(journeys)
    for x, a in enumerate(ids):
        for b in ids[x + 1:]:
            common = moves[a] & moves[b]
            heads = common - {succ[a][m] for m in common if m in succ[a] and succ[a][m] == succ[b].get(m)}
            best = 0
            for m in heads:
                total, cur = 0, m
                while cur in common:
                    total += dur[cur]
                    nxt = succ[a].get(cur)
                    if nxt is None or nxt != succ[b].get(cur):
                        break
                    cur = nxt
                best = max(best, total)
            out[(a, b)] = best
    return out


@dataclass(frozen=True)
class SharedRideInterval:
    travellers: tuple[str, ...]
    physical_run_id: str
    trip_ids: tuple[str, ...]
    line_name: str
    mode: str
    board_stop_id: str
    alight_stop_id: str
    departure_sec: int
    arrival_sec: int
    moving_seconds: int


@dataclass(frozen=True)
class CoordinationEvent:
    kind: Literal["join", "couple", "split", "divide", "handover"]
    stop_id: str
    time_sec: int
    staying_aboard: tuple[str, ...]
    joining_or_alighting: tuple[str, ...]
    physical_run_id: str
    description: str


@dataclass(frozen=True)
class CollectivePlan:
    journeys: dict[str, IndividualJourney]
    baselines: dict[str, IndividualJourney]
    shared_intervals: tuple[SharedRideInterval, ...]
    events: tuple[CoordinationEvent, ...]
    categories: tuple[str, ...] = ()
    explanation: str = ""
    source: str = ""  # which search produced it: "menu", "split_tree", "fare_class", joined by "+"
    comparison: dict[str, "PersonComparison"] = field(default_factory=dict)

    def delay_vs_earliest_sec(self, traveller_id: str) -> int:
        return self.journeys[traveller_id].arrival_sec - self.baselines[traveller_id].arrival_sec

    @property
    def max_delay_sec(self) -> int:
        return max(self.delay_vs_earliest_sec(t) for t in self.journeys)

    @property
    def total_delay_sec(self) -> int:
        return sum(self.delay_vs_earliest_sec(t) for t in self.journeys)

    @property
    def total_duration_after_leaving_sec(self) -> int:
        return sum(j.duration_after_leaving_sec for j in self.journeys.values())

    @property
    def latest_arrival_sec(self) -> int:
        return max(j.arrival_sec for j in self.journeys.values())

    @cached_property
    def accompanied_person_moving_sec(self) -> int:
        """Counts each accompanied passenger once per shared RideAtom (07-recommendations.md §3)."""
        atom_riders: dict[tuple[str, int, int, int], set[str]] = {}
        for tid, j in self.journeys.items():
            for a in j.ride_atoms:
                key = (a.physical_run_id, a.departure_sec, a.arrival_sec, a.duration_sec)
                atom_riders.setdefault(key, set()).add(tid)
        return sum(
            dur * len(riders)
            for (_, _, _, dur), riders in atom_riders.items()
            if len(riders) >= 2
        )

    @cached_property
    def full_party_moving_sec(self) -> int:
        k = len(self.journeys)
        if k < 2:
            return 0
        atom_riders: dict[tuple[str, int, int, int], set[str]] = {}
        for tid, j in self.journeys.items():
            for a in j.ride_atoms:
                key = (a.physical_run_id, a.departure_sec, a.arrival_sec, a.duration_sec)
                atom_riders.setdefault(key, set()).add(tid)
        return sum(
            dur
            for (_, _, _, dur), riders in atom_riders.items()
            if len(riders) == k
        )

    @cached_property
    def pair_moving_sec(self) -> int:
        atom_riders: dict[tuple[str, int, int, int], set[str]] = {}
        for tid, j in self.journeys.items():
            for a in j.ride_atoms:
                key = (a.physical_run_id, a.departure_sec, a.arrival_sec, a.duration_sec)
                atom_riders.setdefault(key, set()).add(tid)
        return sum(
            dur * (len(riders) * (len(riders) - 1) // 2)
            for (_, _, _, dur), riders in atom_riders.items()
            if len(riders) >= 2
        )

    @cached_property
    def longest_continuous_shared_sec(self) -> int:
        """Longest stretch some pair rides together without interruption: consecutive movements
        both ride, staying aboard or across a stay-aboard link both take, whoever else joins or
        leaves meanwhile (review F4). Dwell is not moving time. `shared_intervals` keep the
        fixed-membership pieces for display."""
        return max(pair_continuous_sec(self.journeys).values(), default=0)

    @property
    def all_fares_known(self) -> bool:
        """Every member's fare is decision-grade (an approximation does not count)."""
        return all(decision_fare(j.fare) is not None for j in self.journeys.values())

    @property
    def total_known_fare_pence(self) -> int | None:
        if not self.all_fares_known:
            return None
        return sum(decision_fare(j.fare) or 0 for j in self.journeys.values())


@dataclass(frozen=True)
class PersonComparison:
    """What one traveller gets from a plan, against their own best separate journey.

    Extra time is arrival minus the independent earliest arrival (same readiness, same
    graph). Saving is the independent fare minus the proposed fare in pence; negative means
    extra cost; None when either price is unknown or when a tied earliest journey has no price
    (it could be cheaper). The comparator is the cheapest of the tied earliest journeys found
    when all are priced, so an expensive tie never inflates a saving.
    """

    traveller_id: str
    ready_sec: int
    leave_sec: int
    arrive_sec: int
    baseline_arrive_sec: int
    extra_time_sec: int
    fare_pence: int | None
    baseline_fare_pence: int | None
    saving_pence: int | None
    fare_basis: str
    baseline_tie_fares: tuple[int, ...]  # known fares of every tied earliest journey found
    baseline_ties_unpriced: int  # tied earliest journeys found without a price (saving withheld if > 0)
    companions: tuple[str, ...]
    shared_moving_sec: int
    alone_moving_sec: int
    walking_sec: int
    waiting_sec: int
    changes: int
    tightest_connection: tuple[int, str, str] | None  # (spare seconds, stop, certainty)
    fragile: bool  # some change is tight and rests on an estimated, assumed or straight-line time
    connections: tuple[tuple[int, str, str], ...] = ()  # every change: (spare seconds, stop, certainty)
    fragile_connections: tuple[tuple[int, str, str], ...] = ()
    cheaper_solo: tuple[int, int] | None = None  # (fare pence, arrival) of a cheaper separate journey found


@dataclass(frozen=True)
class CollectiveResult:
    """Outcome of a group request.

    status:
      ok                          plans found (see coverage for how complete the search was)
      no_worthwhile_shared_route  sharing exists but none is worth it under the stated policy,
                                  or none of at least 5 minutes; separate journeys returned
      constraint_conflict_proven  a companion requirement is impossible: no single vehicle can
                                  carry the members together and still get each home in time
      no_plan_found               the searched candidates contain no plan meeting the
                                  requirements; the search was not exhaustive, so one may exist
      unreachable_traveller       a traveller has no journey within the horizon (exact scan)
      unsupported_request         the request cannot be represented (e.g. unknown onboard trip)
      search_error                an internal result failed independent replay
      search_incomplete           the search stopped at its time budget; nothing is claimed
    """

    status: Literal[
        "ok",
        "no_worthwhile_shared_route",
        "constraint_conflict_proven",
        "no_plan_found",
        "unreachable_traveller",
        "unsupported_request",
        "search_error",
        "search_incomplete",
    ]
    graph_version: str
    service_date: str
    baselines: dict[str, IndividualJourney]
    recommended_by_category: dict[str, CollectivePlan]
    alternatives: tuple[CollectivePlan, ...]
    fallback_separate: dict[str, IndividualJourney]
    conflicts: tuple[str, ...] = ()
    search_diagnostics: dict[str, int | float | str] = field(default_factory=dict)
    frontier: tuple[CollectivePlan, ...] = ()  # every non-dominated candidate, sharing or not
    # How complete the search was and what its categories mean; see routing.collective
    coverage: dict[str, object] = field(default_factory=dict)
    # The request this result answers (Engineering 4.6, review C4): views read the requirements from
    # here, so a consumer cannot render a plan without the promises it was planned under.
    requests: tuple = ()
    constraints: tuple = ()
