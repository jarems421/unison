# Frontend integration contract · `unison-result/1`

21 December 2026, additions 28 December · Engineering 4.6 · implemented by [`unison.service`](../../src/unison/service.py) and [`unison.projection`](../../src/unison/projection.py) · [report](14-engineering-4-6-report.md)

The boundary between the planning service and a consumer app for a supervised London trial. Everything is plain JSON. Fields are only ever added within `unison-result/1`; a field's meaning never changes without a new schema name.

## 1. Running the service

```python
from unison.service import TrialService, load_trial_graph
svc = TrialService(load_trial_graph("2026-12-22"), max_queue=8, workers=1, memory_limit_mb=3000)
svc.health()   # generation, service_date, stale, queue, memory, native kernel state, frozen objects
```

* **Snapshot.** One snapshot per service day, built from freshly acquired feeds:

  ```
  python -m unison.cli prepare --date YYYY-MM-DD
  ```

  This also surveys TfL's change times for that date; `acquire` and `build` alone leave them out ([review](18-review-engineering-4-6.md), S6).

  The trial graph is wired for slower walkers ([research 16](../research/16-interchange-reliability.md)). `swap_generation(graph)` loads a new one; requests already submitted keep the generation they were pinned to.
* **Startup.** The service collects and freezes the loaded objects (`gc.freeze`); without it a full collection pauses every request for about 3 s. It also runs the native kernel's parity check, and switches the kernel off on any difference.
* **Capacity.**
  * Requests in one process share the timetable, but Python runs one at a time, so a second thread adds no throughput. Run one process per core (or per memory share), each needing about 1.3 GB plus a reserve per request.
  * Requests are refused as `overloaded` before any work when the queue is full or memory is above its limit.

## 2. Request

```json
{"request_id": "client-chosen id", "service_date": "2026-12-22", "deadline_sec": 60,
 "travellers": [
   {"id": "A", "origins": [{"stop": "940GZZLUWCY", "walk_sec": 120}], "destinations": [{"stop": "910GPCKHMRY"}],
    "ready_at": "2026-12-22T19:30", "max_detour_sec": 900},
   {"id": "B", "onboard": {"trip_id": "...", "next_call_seq": 7}, "destinations": [{"stop": "910GDEPTFD", "walk_sec": 300}],
    "ready_at": "2026-12-22T19:30"}],
 "requirements": [{"travellers": ["A", "B"], "mode": "shared_segment", "min_shared_sec": 300, "measure": "continuous"}]}
```

* **Times.** `ready_at` is local London time with no offset. A time after midnight belongs to the previous service day when the snapshot window runs past 24:00.
* **Stops.** Each stop is listed at most once per side, with whole seconds from 0 to 3,600 of walking.
* **Requirement modes:**
  * `shared_segment`, with `measure` `total` or `continuous`;
  * `final_ride` (`recipient` named);
  * `station_handoff` (`recipient` named).

  Delivery to the door is not offered in the trial.
* **Search settings** belong to the server. Any other field is refused.

## 3. Responses

Submission answers at once:

```json
{"schema": "unison-result/1", "request_id": "...", "state": "pending", "generation": "london-...", "deadline_sec": 60}
{"schema": "unison-result/1", "request_id": "...", "state": "refused", "generation": "...", "error": {"code": "outside_snapshot", "message": "..."}}
```

| `state` | Meaning |
|---|---|
| `pending`, `running` | Accepted; poll, or wait |
| `done` | Planned; `status`, `organiser` and `travellers` follow |
| `refused` | Not accepted; `error.code` is one of `invalid_request`, `invalid_time`, `outside_snapshot`, `stale_snapshot`, `unsupported_requirement`, `duplicate_request`, `overloaded` |
| `expired` | The deadline (counted from submission) passed in the queue or during the search; nothing is claimed |
| `cancelled` | Cancelled before or during planning; nothing is claimed |
| `error` | Internal failure; nothing is offered |

`done` carries the planner's `status`. Every view repeats it with `status_meaning`:

| `status` | What to show |
|---|---|
| `ok` | The plan(s), with the search scope |
| `no_worthwhile_shared_route` | Separate journeys; sharing was found but is not worth it under the stated policy |
| `constraint_conflict_proven` | The requirement is impossible on this timetable (proven); separate journeys only as a proposal to drop it |
| `no_plan_found` | Not found and not proven impossible; separate journeys only as a proposal |
| `unreachable_traveller` | Someone cannot reach their destination in the horizon |
| `unsupported_request` | The request cannot be planned as stated (for example, a stop listed twice) |
| `search_error`, `search_incomplete` | Nothing is offered |

## 4. Views

`done` responses contain `organiser` (all categories) and `travellers[id]` (one person, Balanced). Common fields:

* `graph_version`, `service_date`;
* `search` (`search`, `complete`, `proof_eligible`, `limits`), and the planner's coverage limits;
* `requirements` (`travellers`, `mode`, `measure`, `min_shared_sec`, `recipient`);
* `changes_need_approval_from`.

`category_unavailable` says when a requested category has no plan. `plan_unavailable` means the plan has an instruction the view cannot show, so it is withheld.

**A traveller's `plan`**, the same in `travellers[id]` and in every organiser category: `leave_by`, `arrive`, `extra_minutes` (against their own separate earliest), `companions`, `shared_minutes`, `price`, `changes`, `fragile_changes`, `if_missed`, `rides`, and `actions` in order. `leave_by_sec` and `arrive_sec` are service-day seconds, which keep their order past midnight.

**`rides`** are the vehicles, for drawing: `vehicle`, `line`, `mode`, `from`, `to`, `from_seq`, `to_seq`, `depart_sec`, `arrive_sec`, `stay_seated`, and `with`: runs of `who` is on the same vehicle, `from_seq`, `to_seq` and `moving_sec`. The moving time adds up to `shared_minutes`.

| `action` | Fields | Meaning |
|---|---|---|
| `walk_to_stop` | `to`, `leave_by`, `walk_sec` | Leave by this time |
| `board` | `vehicle`, `line`, `mode`, `at`, `time`, `joining` (companions already aboard), `boarding_with` | Board this dated vehicle |
| `already_aboard` | `vehicle`, `line`, `companions_join_here` | The person is aboard at the request |
| `stay_seated` | `vehicle`, `line`, `at`, `time`, `companions_join_here` | The vehicle continues as another service; do not get off |
| `companions_join` | `who`, `at`, `time` | Companions board while you ride |
| `stay_aboard` | `at`, `time`, `leaving` | Companions get off here; you stay |
| `get_off` | `vehicle`, `at`, `time`, `with`, `staying_aboard` | Get off; who leaves with you, who stays |
| `change` / `walk` | `from`, `to`, `walk_sec`, `minimum_sec` (planned, for slower walkers), `typical_sec`, `evidence`, `provenance` | Change on foot |
| `walk_to_destination` | `from`, `walk_sec` | Last walk |
| `arrive` | `time` | Arrival |

Companions are named only where the person meets them on a shared vehicle. Another person's origin, access walk and destination never appear.

**Price:**

- `pence` is decision-grade or null, beside `shown_pence`.
- `status` is `decision-grade`, `estimate` or `unknown`; a missing price is never zero.
- `basis` and `notes` explain it.
- `saving_pence`, or `saving_withheld_because`.

**Reliability:**

* `changes[]` and `fragile_changes[]`: `spare_sec` beyond the planned minimum, the stop, and the evidence (`published`, `assumed`, `estimated`, `uncertain`).
* `if_missed[]`, per change:
  * `at` and `departs`;
  * `next_arrival` and `delay_sec`: the earliest way on once that vehicle has gone (exact timetable scan, not a probability);
  * `company_lost`;
  * `exact`: false when the timetable ends too soon to know. Say so instead of showing `delay_sec`.

  At most 24 scans per request, stopped before its deadline. A change without a scan has no `next_arrival` and is not `exact`.

**Separate journeys:**

- `separate_journey` (per traveller) and `fallback` (organiser) have `activatable`. Under a requirement it is `false`, with `requires_agreement_from`: a proposal to drop the requirement, never an itinerary to follow.
- Without requirements it is the person's own fastest journey.

## 5. Changing an agreed plan

Switched off in the trial: `propose_change` returns `{"state": "disabled"}`. When enabled (`unison.replanning`), anyone whose dated company, actions or meeting and parting points change must approve the exact proposal (its `proposal_id`). A missing answer is never consent, and the previous plan stays on any failure.

## 6. Consumer obligations

* **Times.** Show scheduled times as times on the service date, with the snapshot's generation available on request.
* **Uncertainty.** Show every change's spare, evidence and what missing it costs. Say that change times are planned for slower walkers, and show the typical time beside them.
* **Waiting.** Show pending and expired states. Never show an expired, cancelled or refused request as a plan.
* **Separate journeys.** Never activate one under a requirement.
* **Unknowns.** Unknown prices stay unknown, and withheld savings stay withheld, with the reason.
