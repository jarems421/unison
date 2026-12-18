# Experiment 03 · Can existing routing engines keep a shared journey alive?

18 December 2026 · [Script](run_engine_comparison.py) · [Results](results/engine_comparison.json) · Engineering assignment, step 2 of the [research roadmap](../../docs/research/11-roadmap.md)

## Question

Unison needs journeys that no single traveller would pick: a shared trunk that is individually dominated on time and changes but keeps two people together. Do established engines return such a journey, and can a query force them to?

## Fixture

A six-stop synthetic GTFS feed exported from Unison's own model (so every engine sees identical data):

* `T_FAST_A`, `T_FAST_B`: direct 08:00 → 08:40 for each traveller (the individual optimum).
* `T_SHARED` 08:00 → `S_HUB` 08:32, then `T_ONWARD_A/B` 08:35 → 08:43: one change, three minutes slower, 32 minutes together.
* `T_SOLO_A_EXPRESS`: sets down at `S_HUB`, so a stop-only "via S_HUB" request can be satisfied without the shared train.
* `T_TIGHT_BUS`: departs 30 s after arrival from a street stop that needs a 240 s walk (must be rejected).
* An in-seat continuation (`transfer_type=4`) and a service crossing midnight (`24:12`).

## Results (run on Windows, engines from `data/cache/tools`, not committed)

| Engine | Unconstrained query keeps `T_SHARED`? | Forcing attempt | Other checks |
|---|---|---|---|
| Scalar RAPTOR (transnetlab logic, pinned commit) | No: pruned because 08:43 ≥ best arrival 08:40 | n/a | n/a |
| MOTIS 2.11.4 (MIT) | No | Stop `via=S_HUB`: yes for B, **no for A** (the express satisfies the via) | Rejects the 30 s bus; supports `transfer_type=4` and 24:xx; the stay-seated itinerary reports only the first trip id |
| OpenTripPlanner 2.7.0 (LGPL-3.0) | No | `passThrough S_HUB`: no, but see caveat | Supports `transfer_type=4` (both trip ids kept) and 24:xx |
| Unison prototype | Yes (deliberately searches beyond individual optima) | n/a | Agrees with exhaustive enumeration on this fixture |

## What this does and does not show

**Shown.** Every individual engine drops the shared trunk when asked a normal question. That is correct individual routing, and it means the shared option cannot be recovered after the fact (the counterexample in [02-code-and-reuse](../../docs/research/02-code-and-reuse.md)). A stop-level via is not a run constraint: MOTIS satisfied "via S_HUB" for traveller A with a different train.

**Caveats found on review (engineering assignment 1).**

* The OTP `passThrough` request asks to stay *aboard* through `S_HUB`, but `T_SHARED` terminates there, so "no" is the correct answer and says nothing about OTP's ability to force a run. The `visit` check only confirmed that some itinerary came back, not which one. OTP's forcing ability is **untested**.
* The OTP `query_ms` (1.7 s) is the first query after JVM start, not steady-state latency. MOTIS `query_ms` is a single warm-ish query. Neither is a benchmark.
* One synthetic fixture. Nothing here measures engine behaviour on the London network.

## Decision this supports

Do not adopt an external engine as the collective search core at this stage: none exposes a run-anchored query that was shown to work, and the Python event scans in `src/unison/routing/exact.py` already run full-London exact searches in about a second per traveller ([Experiment 04](../04_london_collective_validation/README.md)). Keep MOTIS (MIT, fast GTFS import) as the preferred *independent comparator* for individual journeys on the exported snapshot; revisit embedding it only if a profiled Rust/C++ core becomes necessary.

## Reproduce

Requires `data/cache/tools/motis/motis.exe` (MOTIS 2.11.4 Windows release) and `data/cache/tools/otp-shaded-2.7.0.jar` with Java 21. Missing engines are reported as unavailable.

```sh
python experiments/03_engine_reuse_and_london_validation/run_engine_comparison.py
```
