"""Witness journeys for companion obligations and shared movements (Engineering 4.5, P3/P6).

A witness is a complete journey for one member, from their own start to their own destination
by their own deadline, that does something specific together with others: rides a given
movement, gets off at a given call, delivers someone to their door. Witnesses are built from
the member's exact forward scan (back-pointers give the boarding) and an exact scan onwards,
so each one is a real journey; replay still checks every one before it is used.
"""

from __future__ import annotations

from unison.models import IndividualJourney, RideLeg, TransferLeg, TravellerRequest
from unison.routing.exact import (
    INF,
    Alighted,
    ReadyAt,
    TravellerBounds,
    _chain_builders,
    compact,
    finalise_journey,
    forward_earliest,
)
from unison.routing.individual import CompiledTimetableIndex


class _NotTripAfter:
    """Scan mask: every connection except trip `ti` from call `ci` on (no stepping back on)."""

    def __init__(self, ct, ti: int, ci: int) -> None:
        self.trip, self.call, self.ti, self.ci = ct.trip, ct.call, ti, ci

    def __getitem__(self, pos: int) -> int:
        return 0 if self.trip[pos] == self.ti and self.call[pos] >= self.ci else 1


def escort_journeys(
    index: CompiledTimetableIndex,
    req: TravellerRequest,
    bounds: TravellerBounds,
    recipient: IndividualJourney,
    deliver: bool,
    budget=None,
) -> list[IndividualJourney]:
    """Journeys for escort `req` that ride the recipient's last movement, get off with them at
    that call and then hand over there (`deliver=False`) or accompany them to their door
    (`deliver=True`): finishing together when the escort's destination is the same, otherwise
    walking there and back (an `escort` leg of twice the recipient's platform-to-door time) and
    travelling on from that stop. Each arrives by the escort's own deadline. Empty when the escort
    cannot be aboard that movement or cannot get home in time."""
    rides = [s for s in recipient.steps if isinstance(s, RideLeg)]
    if not rides or bounds.reach is None:
        return []
    last = rides[-1]
    ct = compact(index)
    ti = ct.trip_idx.get(last.trip_id)
    reach = bounds.reach
    if ti is None or ti not in reach.boarded_call or ti not in reach.trip_bp:
        return []
    calls = index.graph.trips[last.trip_id].calls
    k = next(i for i, c in enumerate(calls) if c.seq == last.to_seq)  # the handover call
    i0 = reach.boarded_call[ti]
    if i0 > k - 1:
        return []  # the escort cannot be aboard the recipient's last movement
    ride_chain, _, _ = _chain_builders(index, ct, reach.stop_bp)
    prefix = list(ride_chain(ti, k, (i0, reach.trip_bp[ti])))
    stop, a = calls[k].stop_id, calls[k].arrival_sec
    tail = recipient.steps[recipient.steps.index(last) + 1:]
    door = recipient.arrival_sec - a  # platform to the recipient's door
    dest = {d.stop_id: d.walk_seconds for d in req.destinations}
    out: list[IndividualJourney] = []
    if budget is not None:
        budget.check()
    if deliver and door > 0:
        # Finish together: the same final walk to the same destination
        tail_ends = [s for s in tail if isinstance(s, TransferLeg)]
        end_stop = tail_ends[-1].from_stop_id if tail_ends and tail_ends[-1].kind == "egress" else None
        if end_stop is not None and dest.get(end_stop) == tail_ends[-1].walk_seconds:
            j = finalise_journey(req.traveller_id, req.ready_time_sec, recipient.arrival_sec, tuple(prefix) + tuple(tail))
            if j.arrival_sec <= bounds.deadline:
                out.append(j)
        # Walk there and back, then start again from the stop, as from an origin. That state is
        # not one an ordinary journey reaches (it left the network), so the scan is not restricted.
        leg = TransferLeg("escort", stop, stop, a, a + 2 * door, 2 * door, 2 * door, "street_walk_estimate",
                          "estimated")
        res = forward_earliest(index, req.traveller_id, [ReadyAt(stop, a + 2 * door, 0, "after delivery")], dest,
                               a + 2 * door, ready_time_sec=req.ready_time_sec, cutoff_sec=bounds.deadline)
        if res.journey is not None and res.arrival_sec <= bounds.deadline:
            onward = tuple(s for s in res.journey.steps if not (isinstance(s, TransferLeg) and s.kind == "access"))
            out.append(finalise_journey(req.traveller_id, req.ready_time_sec, res.arrival_sec,
                                        tuple(prefix) + (leg,) + onward))
        return out
    # Hand over at the station (or the destination is the stop itself): get off, then go on
    # Alighted at the handover call is a state the escort can reach, so their viable connections
    # contain every onward journey meeting the deadline (as for `exact.journeys_via_trip`).
    res = forward_earliest(index, req.traveller_id, [Alighted(stop, a)], dest, a, ready_time_sec=req.ready_time_sec,
                           cutoff_sec=bounds.deadline, mask=_NotTripAfter(ct, ti, k),  # type: ignore[arg-type]
                           positions=bounds.viable_sorted)
    if res.journey is not None and res.arrival_sec <= bounds.deadline < INF:
        out.append(finalise_journey(req.traveller_id, req.ready_time_sec, res.arrival_sec,
                                    tuple(prefix) + tuple(res.journey.steps)))
    return out
