"""Independent checks on solver output: physical feasibility and lost alternatives.

These checks re-read the timetable rather than trusting the solver's own bookkeeping,
so they catch reconstruction and stitching errors (the failure modes found in the
Phase 0 API-stitching probe: instant transfers, phantom through-running, double fares).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from unison.models import CollectivePlan, IndividualJourney, RideLeg, TimetableGraph, TransferLeg


@dataclass
class AuditReport:
    violations: list[str] = field(default_factory=list)
    transfers_by_certainty: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.violations


def audit_journey(graph: TimetableGraph, j: IndividualJourney, report: AuditReport) -> None:
    tag = j.traveller_id
    clock = j.leave_origin_sec
    prev_ride: RideLeg | None = None
    if j.leave_origin_sec < j.ready_time_sec:
        report.violations.append(f"{tag}: leaves before ready")
    for s in j.steps:
        if isinstance(s, RideLeg):
            trip = graph.trips.get(s.trip_id)
            if trip is None:
                report.violations.append(f"{tag}: unknown trip {s.trip_id}")
                continue
            by_seq = {c.seq: c for c in trip.calls}
            board, alight = by_seq.get(s.from_seq), by_seq.get(s.to_seq)
            if board is None or alight is None or s.from_seq >= s.to_seq:
                report.violations.append(f"{tag}: {s.trip_id} invalid call range {s.from_seq}->{s.to_seq}")
                continue
            if board.stop_id != s.from_stop_id or alight.stop_id != s.to_stop_id:
                report.violations.append(f"{tag}: {s.trip_id} stop mismatch")
            if board.departure_sec != s.departure_sec or alight.arrival_sec != s.arrival_sec:
                report.violations.append(f"{tag}: {s.trip_id} time mismatch with timetable")
            if not s.in_seat_from_previous and not board.pickup_allowed:
                report.violations.append(f"{tag}: boards {s.trip_id} where pick-up is not allowed")
            if not alight.dropoff_allowed:
                report.violations.append(f"{tag}: alights {s.trip_id} where set-down is not allowed")
            if s.departure_sec < clock:
                report.violations.append(
                    f"{tag}: boards {s.line_name} at {s.departure_sec} before ready at {clock}"
                )
            if prev_ride is not None and prev_ride.trip_id == s.trip_id and prev_ride.to_seq == s.from_seq:
                report.violations.append(f"{tag}: unmerged stay-seated legs on {s.trip_id} (fare/changes risk)")
            prev_ride = s
            clock = s.arrival_sec
        elif isinstance(s, TransferLeg):
            report.transfers_by_certainty[s.certainty] = report.transfers_by_certainty.get(s.certainty, 0) + 1
            if s.start_sec < clock:
                report.violations.append(f"{tag}: {s.kind} starts before previous step ends")
            if s.end_sec - s.start_sec < s.walk_seconds and s.kind != "transfer":
                report.violations.append(f"{tag}: {s.kind} shorter than its walk")
            if s.kind == "transfer" and s.end_sec - s.start_sec < s.min_required_seconds:
                report.violations.append(f"{tag}: transfer below its minimum")
            clock = s.end_sec
    if j.arrival_sec < clock:
        report.violations.append(f"{tag}: arrival precedes final step")


def revisits_station(graph: TimetableGraph, j: IndividualJourney) -> bool:
    """True if the journey passes or stops at the same station twice (doubling back).

    Counts every call the traveller rides through, so riding past London Bridge to
    Bermondsey and coming back to London Bridge is a revisit even without alighting.
    """
    seen: list[str] = []
    for s in j.steps:
        if isinstance(s, RideLeg):
            for a in s.atoms:
                for stop in (a.from_stop_id, a.to_stop_id):
                    g = graph.hub_or_parent(stop)
                    if not seen or seen[-1] != g:
                        seen.append(g)
        elif isinstance(s, TransferLeg) and s.to_stop_id not in ("DESTINATION", "ORIGIN"):
            g = graph.hub_or_parent(s.to_stop_id)
            if not seen or seen[-1] != g:
                seen.append(g)
    return len(seen) != len(set(seen))


def audit_plan(graph: TimetableGraph, plan: CollectivePlan) -> AuditReport:
    report = AuditReport()
    for j in plan.journeys.values():
        audit_journey(graph, j, report)
    # Same-run proof: every shared interval must be one dated trip ridden by all its travellers
    for iv in plan.shared_intervals:
        for t in iv.travellers:
            covered = any(
                isinstance(s, RideLeg)
                and s.physical_run_id == iv.physical_run_id
                and s.departure_sec <= iv.departure_sec
                and s.arrival_sec >= iv.arrival_sec
                for s in plan.journeys[t].steps
            )
            if not covered:
                report.violations.append(f"shared interval on {iv.line_name} not ridden by {t}")
    return report


@dataclass(frozen=True)
class PlanPoint:
    arrivals: tuple[int, ...]
    accompanied_sec: int

    @staticmethod
    def of(plan: CollectivePlan, order: tuple[str, ...]) -> PlanPoint:
        return PlanPoint(tuple(plan.journeys[t].arrival_sec for t in order), plan.accompanied_person_moving_sec)

    def weakly_dominated_by(self, other: PlanPoint) -> bool:
        return other.accompanied_sec >= self.accompanied_sec and all(
            o <= s for o, s in zip(other.arrivals, self.arrivals)
        )


def pareto_points(points: list[PlanPoint]) -> list[PlanPoint]:
    out = []
    for p in sorted(set(points), key=lambda x: (sum(x.arrivals), -x.accompanied_sec)):
        if not any(p.weakly_dominated_by(q) for q in out):
            out.append(p)
    return out


def lost_alternatives(
    reference: list[CollectivePlan], candidate: list[CollectivePlan], order: tuple[str, ...]
) -> list[dict]:
    """Reference Pareto points (arrivals, accompanied time) that no candidate plan reaches.

    For each miss, report the closest candidate: the one with arrivals no later that
    keeps the most accompanied time, and the shared-time and arrival shortfall.
    """
    cand_pts = [PlanPoint.of(p, order) for p in candidate]
    misses = []
    for ref in pareto_points([PlanPoint.of(p, order) for p in reference]):
        if any(ref.weakly_dominated_by(c) for c in cand_pts):
            continue
        same_or_better_time = [c for c in cand_pts if all(a <= b for a, b in zip(c.arrivals, ref.arrivals))]
        best_shared = max((c.accompanied_sec for c in same_or_better_time), default=0)
        enough_shared = [c for c in cand_pts if c.accompanied_sec >= ref.accompanied_sec]
        best_lateness = min(
            (max(a - b for a, b in zip(c.arrivals, ref.arrivals)) for c in enough_shared), default=None
        )
        misses.append({
            "arrivals": list(ref.arrivals),
            "accompanied_min": ref.accompanied_sec / 60,
            "candidate_best_shared_min_at_same_or_better_arrivals": best_shared / 60,
            "candidate_min_extra_lateness_min_at_same_shared": None if best_lateness is None else best_lateness / 60,
        })
    return misses
