"""Independent Exact Exhaustive Oracle for tiny/synthetic timetable verification.

Enumerates *every* loop-free, temporally feasible end-to-end itinerary per
traveller without intermediate Pareto dominance pruning, then evaluates the
exact Cartesian / constrained joint optimum (docs/research/01 & 06).
"""

from __future__ import annotations

from itertools import product

from unison.models import (
    CollectivePlan,
    CompanionConstraint,
    IndividualJourney,
    JourneyStep,
    TimetableGraph,
    TransferLeg,
    TravellerRequest,
)
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg


def enumerate_all_feasible_journeys(
    index: CompiledTimetableIndex,
    req: TravellerRequest,
    max_arrival_sec: int,
    max_changes: int = 3,
    allow_hub_revisit: bool = False,
) -> list[IndividualJourney]:
    """Exhaustive DFS over dated trips & transfers for small networks (zero dominance pruning)."""
    graph = index.graph
    dest_egress = {d.stop_id: d.walk_seconds for d in req.destinations}
    results: list[IndividualJourney] = []

    # Pre-index boardable calls by stop_id
    boardings_at: dict[str, list[tuple[str, int]]] = {}
    for tid, tr in graph.trips.items():
        for idx, c in enumerate(tr.calls[:-1]):
            if c.pickup_allowed:
                boardings_at.setdefault(c.stop_id, []).append((tid, idx))

    def finish(leave_sec: int, arr_sec: int, steps: tuple[JourneyStep, ...], eg_stop: str, eg_walk: int) -> None:
        fin = arr_sec + eg_walk
        if fin > max_arrival_sec:
            return
        fin_steps = (
            steps
            + (
                TransferLeg(
                    kind="egress",
                    from_stop_id=eg_stop,
                    to_stop_id="DESTINATION",
                    start_sec=arr_sec,
                    end_sec=fin,
                    walk_seconds=eg_walk,
                    min_required_seconds=eg_walk,
                    provenance="street_walk_estimate",
                    certainty="estimated",
                ),
            )
            if eg_walk > 0
            else steps
        )
        results.append(
            IndividualJourney(
                traveller_id=req.traveller_id,
                ready_time_sec=req.ready_time_sec,
                leave_origin_sec=leave_sec,
                arrival_sec=fin,
                steps=fin_steps,
            )
        )

    def explore_from_stop(
        stop_id: str,
        ready_sec: int,
        leave_sec: int | None,
        changes_used: int,
        visited_hubs: frozenset[str],
        visited_trips: frozenset[str],
        steps: tuple[JourneyStep, ...],
        initial_access_walk: int = 0,
    ) -> None:
        for tid, b_idx in boardings_at.get(stop_id, ()):
            if tid in visited_trips:
                continue
            tr = graph.trips[tid]
            dep_sec = tr.calls[b_idx].departure_sec
            if dep_sec < ready_sec or dep_sec > max_arrival_sec:
                continue
            eff_leave = (
                dep_sec - initial_access_walk
                if leave_sec is None
                else leave_sec
            )
            explore_aboard(
                tid=tid,
                b_idx=b_idx,
                cur_idx=b_idx,
                leave_sec=eff_leave,
                changes_used=changes_used,
                visited_hubs=visited_hubs,
                visited_trips=visited_trips | {tid},
                steps=steps,
                in_seat=False,
            )

    def explore_aboard(
        tid: str,
        b_idx: int,
        cur_idx: int,
        leave_sec: int,
        changes_used: int,
        visited_hubs: frozenset[str],
        visited_trips: frozenset[str],
        steps: tuple[JourneyStep, ...],
        in_seat: bool,
    ) -> None:
        tr = graph.trips[tid]
        hubs = set(visited_hubs)
        for next_idx in range(cur_idx + 1, len(tr.calls)):
            c_prev = tr.calls[next_idx - 1]
            c_now = tr.calls[next_idx]
            h_prev = graph.hub_or_parent(c_prev.stop_id)
            h_now = graph.hub_or_parent(c_now.stop_id)
            if not allow_hub_revisit and h_now != h_prev and h_now in hubs:
                break
            hubs.add(h_now)
            if c_now.arrival_sec > max_arrival_sec:
                break

            leg = build_ride_leg(graph, tr, b_idx, next_idx, in_seat_from_previous=in_seat)
            steps_now = steps + (leg,)

            # Stay seated onto a linked trip from this call (continuation, division or join)
            for link in graph.in_seat_links.get((tid, c_now.seq), ()):
                nxt_tid = link.to_trip_id
                nxt = graph.trips.get(nxt_tid)
                k = None if nxt is None else next((i for i, c in enumerate(nxt.calls) if c.seq == link.to_seq), None)
                if k is not None and nxt_tid not in visited_trips:
                    explore_aboard(
                        tid=nxt_tid,
                        b_idx=k,
                        cur_idx=k,
                        leave_sec=leave_sec,
                        changes_used=changes_used,
                        visited_hubs=frozenset(hubs),
                        visited_trips=visited_trips | {nxt_tid},
                        steps=steps_now,
                        in_seat=True,
                    )

            if not c_now.dropoff_allowed:
                continue

            if c_now.stop_id in dest_egress:
                finish(leave_sec, c_now.arrival_sec, steps_now, c_now.stop_id, dest_egress[c_now.stop_id])

            for edge in index.outgoing_transfers_with_self(c_now.stop_id):
                dh = graph.hub_or_parent(edge.to_stop_id)
                if not allow_hub_revisit and dh != h_now and dh in hubs:
                    continue
                if edge.to_stop_id != c_now.stop_id and edge.to_stop_id in dest_egress:
                    walk_leg = TransferLeg(
                        kind="walk",
                        from_stop_id=c_now.stop_id,
                        to_stop_id=edge.to_stop_id,
                        start_sec=c_now.arrival_sec,
                        end_sec=c_now.arrival_sec + edge.walk_seconds,
                        walk_seconds=edge.walk_seconds,
                        min_required_seconds=edge.min_seconds,
                        provenance=edge.provenance,
                        certainty=edge.certainty,
                    )
                    finish(
                        leave_sec,
                        c_now.arrival_sec + edge.walk_seconds,
                        steps_now + (walk_leg,),
                        edge.to_stop_id,
                        dest_egress[edge.to_stop_id],
                    )
                if changes_used < max_changes:
                    xfer_step = TransferLeg(
                        kind="transfer",
                        from_stop_id=c_now.stop_id,
                        to_stop_id=edge.to_stop_id,
                        start_sec=c_now.arrival_sec,
                        end_sec=c_now.arrival_sec + edge.board_after_sec,
                        walk_seconds=edge.walk_seconds,
                        min_required_seconds=edge.min_seconds,
                        provenance=edge.provenance,
                        certainty=edge.certainty,
                    )
                    explore_from_stop(
                        stop_id=edge.to_stop_id,
                        ready_sec=c_now.arrival_sec + edge.board_after_sec,
                        leave_sec=leave_sec,
                        changes_used=changes_used + 1,
                        visited_hubs=frozenset(hubs | {dh}),
                        visited_trips=visited_trips,
                        steps=steps_now + (xfer_step,),
                    )

    if req.onboard is not None:
        tr = graph.trips.get(req.onboard.trip_id)
        if tr is not None:
            for idx, c in enumerate(tr.calls):
                if c.seq == req.onboard.next_call_seq and idx > 0:
                    explore_aboard(
                        tid=tr.trip_id,
                        b_idx=idx - 1,
                        cur_idx=idx - 1,
                        leave_sec=req.ready_time_sec,
                        changes_used=0,
                        visited_hubs=frozenset({graph.hub_or_parent(tr.calls[idx - 1].stop_id)}),
                        visited_trips=frozenset({tr.trip_id}),
                        steps=(),
                        in_seat=False,
                    )
                    break
    else:
        for acc in req.origins:
            t0 = req.ready_time_sec + acc.walk_seconds
            init_steps: tuple[JourneyStep, ...] = (
                (
                    TransferLeg(
                        kind="access",
                        from_stop_id="ORIGIN",
                        to_stop_id=acc.stop_id,
                        start_sec=req.ready_time_sec,
                        end_sec=t0,
                        walk_seconds=acc.walk_seconds,
                        min_required_seconds=acc.walk_seconds,
                        provenance="street_walk_estimate",
                        certainty="estimated",
                    ),
                )
                if acc.walk_seconds > 0
                else ()
            )
            h0 = graph.hub_or_parent(acc.stop_id)
            explore_from_stop(
                stop_id=acc.stop_id,
                ready_sec=t0,
                leave_sec=None,
                changes_used=0,
                visited_hubs=frozenset({h0}),
                visited_trips=frozenset(),
                steps=init_steps,
                initial_access_walk=acc.walk_seconds,
            )
            # Admissible access (Engineering 4, review R1): any change edge from the origin
            # stop before the first boarding, or a walk straight to a destination stop.
            for edge in index.outgoing_transfers_with_self(acc.stop_id):
                if edge.to_stop_id == acc.stop_id:
                    continue
                meta = dict(walk_seconds=edge.walk_seconds, min_required_seconds=edge.min_seconds,
                            provenance=edge.provenance, certainty=edge.certainty)
                if edge.to_stop_id in dest_egress:
                    walk = TransferLeg(kind="walk", from_stop_id=acc.stop_id, to_stop_id=edge.to_stop_id,
                                       start_sec=t0, end_sec=t0 + edge.walk_seconds, **meta)
                    finish(req.ready_time_sec, t0 + edge.walk_seconds, init_steps + (walk,), edge.to_stop_id,
                           dest_egress[edge.to_stop_id])
                xfer = TransferLeg(kind="transfer", from_stop_id=acc.stop_id, to_stop_id=edge.to_stop_id,
                                   start_sec=t0, end_sec=t0 + edge.board_after_sec, **meta)
                explore_from_stop(
                    stop_id=edge.to_stop_id,
                    ready_sec=t0 + edge.board_after_sec,
                    leave_sec=req.ready_time_sec,
                    changes_used=0,
                    visited_hubs=frozenset({h0, graph.hub_or_parent(edge.to_stop_id)}),
                    visited_trips=frozenset(),
                    steps=init_steps + (xfer,),
                    initial_access_walk=acc.walk_seconds,
                )

    return results
