# Closure checklist · Independent Engineering 4.5 review

21 December 2026 · branch `engineering/integration-readiness` · [review](13-independent-review-engineering-4-5.md) · [report](14-engineering-4-6-report.md)

Status: **closed** (fixed, with a regression test and a mutation where it is a rule), **restricted** (the review's first-release fix: refused server-side, with a test), **partly** (what remains is stated) or **deferred** (reason, impact and the condition for revisiting it).

## Critical

| Finding | Status | Root cause | Fix | Evidence |
|---|---|---|---|---|
| **C1** One escort promised to two places at once | restricted; oracle closed | Delivery was checked by walk duration alone in the planner, replay and oracle, so one out-and-back served any number of recipients | Delivery (`escort_to_destination`) is refused unless the experimental `allow_delivery` is set, which the trial service never does. When set, one escort may serve one door. The oracle binds each delivery action to its door independently | `tests/test_trial_boundary.py` (default refusal, two doors with equal walks refused, oracle 0 admissible on the two-door fixture, valid single and shared-door deliveries); mutations M97–M99 |
| **C2** A reachable person declared unreachable | closed | Destinations were kept in a dict, so the last walk for a repeated stop overwrote the first | A stop listed twice on either side is refused. The boundary also refuses unknown or empty stop ids, empty traveller ids, booleans, and negative or out-of-range times, walks, allowances and minimums. Window endpoints are tested. Search knobs are server-owned in the trial service | `tests/test_trial_boundary.py`, `tests/test_service.py`; mutation M97 |
| **C3** Consent missed a changed split | closed; changes off in the trial | Company was compared as a set of names, and the future as the rider's own vehicles | Affected people are anyone whose dated actions, dated shared movements with each companion, or joins and splits change. An approval must name the exact proposal (content id) on the same plan version and timetable generation; silence is never consent. A refusal keeps the plan, with manual recovery. The trial service returns `disabled` for changes | `tests/test_consent.py` (earlier split needs A and B; bare yes, other proposal and silence refused; stale generation; competing proposal; refusal); mutations M103–M104 |
| **C4** Lost coordination instructions and lock context | closed | Strict interior time checks dropped boundary events; requirements were passed separately with an empty default | Events are matched to rides by vehicle, stop and clock at first and last calls. Any unshown event suppresses the plan. Results carry their requests and requirements. Views add date, snapshot, search scope and proof eligibility, measure, category notes and status meanings. A separate journey under a requirement is never activatable | `tests/test_views_bound_to_request.py` (through boundary, every event shown across the regression pool, bound requirements, distinct responses); mutations M100–M102 |
| **C5** Dated graph and cooperative worker | partly | One undated graph; native cancellation read a plain byte without synchronisation; no service boundary | `unison.service.TrialService`: dated local requests against a pinned generation; other and past dates refused; immediate pending or refused; bounded queue and memory admission before work; one deadline including queue time; cancellation; nothing published late; `gc.freeze` and kernel parity check at startup; generation swap. Native: an atomic token the library owns, set under the budget's lock; bounded inputs and explicit lengths. **Remaining:** a fresh snapshot for the trial date (an operational step: acquire, then `cli build --date`); Linux build and soak on the target host; refresh rollback with real traffic | `tests/test_service.py`, `tests/test_native_boundary.py` (cancel from another thread mid-call; malformed, foreign and missing libraries); mutations M105–M108 |

## Important

| Finding | Status | Notes |
|---|---|---|
| **I1** Quality and presentation | partly | Weights are unchanged. `witness_check.py --json=PATH` now saves a verdict per reference plan (retained, equal outcome by other actions, dominated, missing, gate rejected, unevaluable) with an action-key digest; the counts are in the report. Engineering 4.5's "eight trade-offs" mixed sources: six Engineering 4 registry entries plus two blind entries, apart from six Engineering 3 entries (corrected in the 4.6 report). Which lost trade-offs people prefer is an Engineering 5 question (field-trial plan) |
| **I2** Oracle coverage | closed for the stated scope | A new registered pool (`large`, 120 parties of 5–12, registered before evaluation): all scored, 34 with a feasible joint plan, 77 proven impossible (the oracle agrees), no mismatch, recall 145/149. The adapter passes the continuous measure, and the oracle checks continuous requirements independently. The C1 oracle fix was tested before the search changed. Multiple access points per person in the adapter are not added (the planner refuses duplicates; distinct access points remain a gap) |
| **I3** Deployment | partly | Loader hardening, bounds and explicit lengths, startup parity check, deterministic cancellation, and current rather than peak memory on Linux are all done. **Not done:** a Linux build, an ABI test on Linux and a mixed-load soak. No Linux host was available. The service runs the parity check there and falls back to Python |

## Minor and deferred

| Finding | Status | Notes |
|---|---|---|
| **M1** Medians, binary digest, attempts against outcomes | closed | The report gives nearest-rank and conventional medians. The service's startup report records the kernel's SHA-256. Ledger attempts and unique outcomes are counted separately in the report |
| **D1** More Rust, repeated rejoins, preference tuning; public navigation | deferred | Needs measured bottlenecks or user evidence (Engineering 5). Public navigation needs validated walking paths, live state, disruption recovery and observed transfer and fare accuracy |

## Earlier findings F1–F10

The review's dispositions stand. Engineering 4.6 adds the following:

| Finding | What changed |
|---|---|
| F1 | C2 closes the pre-scan negative claim |
| F2 | C4 closes the view-level loss |
| F3 | Delivery is restricted (C1) and consent is closed (C3) |
| F4 | Replanning compares dated company (C3) |
| F9 | Native cancellation is synchronised, and loops without polls were fixed in 4.5 |

F5–F8 and F10 are unchanged. Repeated splits and rejoins remain heuristic (D1).
