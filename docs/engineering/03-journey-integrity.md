# Engineering 2 · Journey integrity and honest results

18 December 2026 · branch `engineering/journey-integrity` (from `main` at e25f31d, review committed as f04345d) · [Review](02-independent-review.md) · [Roadmap](../../ROADMAP.md) · [Traces](../../experiments/06_journey_integrity/README.md) · [Probes](../../experiments/05_engineering_review/checks.py)

> **Corrected after the second review (Engineering 2.1, [report](04-integrity-closure.md)).** Three claims below were overstated and are marked inline: recommendations were not all unchanged (only Balanced was), replay did not yet check walking minima, shared intervals, events or departure times, and ranking and fallback did not yet share one unknown-fare rule.

## Summary

Every defect the review reproduced (R1–R5) is fixed and pinned by a regression test. The suite grew from 36 to 67 tests (66 pass; founder Example A remains the one documented expected failure).

**Fixed and verified:**
* **Rail continuity.** Linked trips now stay aboard at the *named* call on both trips: 26 continuations, 14 divisions, 13 joins. The six platform rules corrupted by unconsumed rows now carry their station's published minimum.
* **Independent replay.** It now checks plans from the request to the destination, and every candidate and baseline must pass it before ranking. On the London sweep it caught two reconstruction defects in the split-tree code that the old audit could not see (21 bad candidates); both are fixed.
* **Travellers already aboard** are routed. Unrepresentable onboard requests are reported as unsupported, not unreachable.
* **Cheapest.** A cheaper option can no longer vanish before pricing.
* **Strict companions.** A requirement can no longer be lost inside large-group combination.
* **Results state their coverage**, and distinguish proven conflicts from plans not found.

**What changed for users.** Statuses and **Balanced** recommendations are unchanged in all eight London scenarios. Other categories did change where they were traced *(corrected in 2.1; the original text said all recommendations were unchanged)*:
* S1 **Cheapest** moved from the Balanced plan (£8.20) to a fare-class plan at £8.05 that costs B 17 more minutes for 15p.
* In the new strict-pair S1 trace, **Fastest** is the lock-satisfying plan; there is no earlier result for this case.
* The sweep compared statuses and Balanced only, so other categories in S2, S3 and S6–S8 were not compared.

What changed beyond those categories is honesty:
* S1 now flags both travellers' tight changes as fragile. A has 0 s spare at Canada Water and B has 60 s at Bond Street, both on assumed times.
* S4 now compares the Forest Hill traveller with the direct 18:44 train TfL also returns. Our zone data cannot price that train, so the £4.30 "saving" previously implied is now **withheld**.

**Readiness.** The chain of evidence for one group journey now holds end to end on scheduled data. Engineering 3 can start. Its first fixtures should be the gaps this work exposed: unpriced National Rail stations, station identity at endpoints, and interchange times behind the fragile flags.

## 1. What was wrong and what changed

| Review item | Root cause | Change | Evidence |
|---|---|---|---|
| **R1** · 1,243 linked-trip rows fell through to ordinary transfers; six platforms got a 120 s self-edge instead of 240/300 s | The type-4 branch only consumed rows when both trips survived; everything else continued as a generic transfer with a 120 s default; same-provenance ties kept the *shorter* time | Every `transfers.txt` row is dispatched by type and never falls through. Unapplied rows are counted in `graph.ingestion_exceptions`. Blank minima are never defaulted. Published minima for one pair keep the larger value; otherwise certainty decides before duration, and ties keep the slower | Purley 5/6 and Sutton 1/2 now 240 s, Woking 1/5 300 s, all `published`. 3,150 linked rows = 53 applied + 3,097 quarantined (`in_seat_link_trip_not_in_graph`) |
| **R1** · 27 of 53 retained links failed a boundary/time check; successors granted from index 0 | Links were keyed by trip only and applied at the predecessor's last call. Joins and divisions do not meet there: the Caterham train reaching Caterham at 17:27 "continued" onto the 17:14 from Purley | `InSeatLink(from_trip, from_seq, to_trip, to_seq, kind)` at named calls on both trips, checked for same station and chronology. Forward scans, profiles, split tree, menu search and the oracle all use it. Mid-to-mid links are quarantined | All 53: 26 continuation, 14 division, 13 join, every one same-station and chronological. Fixture tests route through a division and a join and match brute force |
| **R1** · one physical ID across branches risks false sharing | Portions that join or divide shared a run ID | Movement identity is `(trip_id, from_seq)` everywhere; `physical_run_id` equals the trip id | — |
| **R1** · prohibitions, trip-specific rules and time windows ignored | Type 3 skipped silently; time-of-day windows not read | Prohibitions are applied first and block every later edge, including synthesised walks. Trip-specific minima/prohibitions are counted as unsupported. A time-limited link is kept only if valid across the snapshot window | Fixture tests. The pinned GB feed has no type 3 and no trip-specific type 2. Its windows (e.g. 06:00–23:59) cover 17:00–24:00, so 0 links were dropped |
| **R2** · the checker accepted disconnected rides and trusted each leg's own minimum | The audit read leg fields, not the graph, and had no notion of where the traveller was | `validation.replay_journey`: explicit state (origin, ready at a stop, aboard at a call, riding), re-reading calls, times, pick-up/set-down rights, stay-aboard links, edges and their minima, origin access, destination egress and prohibitions. The arrival must match exactly. `replay_plan` recomputes shared movement and checks shared intervals and companion requirements | 15 mutation tests: omitted transfer, the review's disconnected rides, transfer below minimum, wrong times, wrong platform, false stay-seated flag, missing set-down, wrong destination, wrong arrival, early departure, prohibited change, wrong onboard vehicle, false shared interval. Valid change, through ride and onboard journeys pass |
| **R2** · planner admitted candidates with reconstruction errors | Errors were diagnostics only | Replay gate: every baseline must replay (otherwise `search_error` with a failing trace); candidates that fail are dropped with reason counts | London sweep: 187 candidates, 0 rejected after the two fixes below |
| **R3** · aboard O→X at t=50 returned `unreachable_traveller` | The seed pointed at the previous departure (t=0) while the scan began at 50 | `Riding(trip, next_call)` start state: alight at the next call (if set-down allowed), stay aboard, or stay seated onto a linked trip. Onboard fares are unknown (the original tap is not ours). Unknown trip/call, a first call or an already passed call → `unsupported_request` | Rider reaches X at 100 |
| **R4** · auto Cheapest 440p vs 370p | The tree's objective ignores price; the cheaper bus lost on arrival before pricing | For each traveller, exact earliest scans restricted to three London fare families (bus/tram only, Zone-1-avoiding, TfL-only), combined into group candidates. Cheapest is labelled "cheapest found" with its coverage | 370p on both paths. Coverage states fares are not a search objective |
| **R5** · a strict pair lost in compressed combination | One assignment per proxy objective survived before locks were checked | Locked travellers are combined first, keeping only combinations that satisfy their requirements (budget 200,000, reported if hit); the DP runs over these blocks | Legal assignment on both paths |
| Overstated completeness | `infeasible_constraints` and "relaxing will restore" claims without proof | New statuses: `constraint_conflict_proven` (exact: no connection is viable for all members), `no_plan_found` (not exhaustive), `unsupported_request`, `search_error`. Every result carries `coverage` with `complete` and stated limits. Separate journeys are offered only as a proposed relaxation | Opposite-direction strict pair → proven conflict |
| Comparator | The earliest-arrival path was an arbitrary, possibly expensive tie (S4) | Tied earliest journeys come from the earliest-departure path, the latest departure per origin stop, a new fewest-rides search and fare-class scans. The baseline is the cheapest when all ties are priced; otherwise the most practical tie with **savings withheld** | S4 B: direct 18:44 Southern (TfL's answer), unpriced, saving withheld. Fewest-rides checked against brute force on 80 random timetables |
| Ranking defects | Zero fare treated as missing; fallback scored without fare imputation; a short locked ride dropped by the 5-minute threshold | `is None` comparison; `pessimistic_fares` imputation in ranking and fallback *(2.1: the two still imputed from different plan sets; now one map)*; locks bypass the usefulness threshold and never fall back to separate travel | Tests |
| Versioning | Graph IDs omitted input and policy details | Graph version includes an all-inputs hash and the schema (v6); the policy tag hashes every policy field and the assumed interchange table | `london-2026-12-18-...-in:a3e3dda2-full-w1020-1440-v6` |

### Found during this work

* **Split-tree reconstruction dropped same-stop changes** (exact.py). When a traveller left the group and changed at the same stop, the rebuilt journey had no change step, though the 60 s minimum was applied. Caught by replay on S2, S3 and S7 (21 candidates).
* **Split-tree reconstruction missed stay-seated flags across splits.** A traveller staying seated onto a linked trip after a split had that leg unmarked. Caught by replay on rich random timetables.
* **S4 comparator.** The direct train was hidden in the arrival profile behind a later path arriving at the same minute, and once found it could not be priced. That led to the fewest-rides search and the withheld-saving rule.
* **The old test generators were too easy.** A `rich` variant now adds pick-up/set-down restrictions, linked trips including divisions and joins, and walk times that differ from minima. Every exactness test runs on both generators, and every split-tree plan must replay.

## 2. Validation

**Tests** (`PYTHONPATH=src python -m unittest discover -s tests`): 67 tests, 66 pass, plus the Example A expected failure. Runs offline in about 1.5 s. New files:

* `test_replay.py`: the mutation list and valid cases.
* `test_rail_links.py`: miniature GTFS archives for a linked pair with a missing trip, a valid through ride, coupling, division, conflicting minima, a prohibition, a restricted time window, a blank minimum, and routing through joins and divisions against brute force.
* `test_review_regressions.py`: R3–R5, unsupported onboard states, the comparator, the hidden direct train, withheld savings, fragility and the short locked ride.
* `test_exact_and_split_tree.py` (extended): rich timetables, fewest-rides against brute force, and replay of every split-tree plan.

**Probes** (`experiments/05_engineering_review/checks.py`) now print:
* a replay violation for the disconnected ride;
* `ok` for the t=50 rider;
* 370p on both paths for the bus case;
* `ok` on both combination paths for the lock case.

With `--trusted-base` on the v6 snapshot, the six platform rules read 240/240/240/240/300/300 published, and all 53 links are same-station and chronological.

**London traces** ([Experiment 06](../../experiments/06_journey_integrity/README.md)): one rebuild, then targeted S1, S4, S5, a strict-lock S1, and one planner sweep over all eight scenarios. Before = Experiment 04 saved results (Engineering 1 code).

| Case | Before | After |
|---|---|---|
| S1 Balanced | 42 min shared; A +2, B +0; £8.20 total | Same plan. Per person: A +2 min, **saves £2.00** against £5.10; B +0, saves £0.00. **Both fragile**: A 0 s spare at Canada Water (assumed 180 s), B 60 s at Bond Street (assumed 240 s) |
| S1 Cheapest | Same as Balanced, £8.20 | £8.05 from the fare-class candidates, but B +17 min for 15p. Cheapest is literal by design (founder decision 2 below) |
| S1 with a 20-minute strict pair | Not tested | `ok`; Fastest moves to the lock-satisfying plan; 39 candidates replayed |
| S4 baselines | A £5.90, B £6.60 via Waterloo and London Bridge (two changes) | A unchanged (ties £5.90/£6.65, cheapest used). **B: direct 18:44 Southern → Forest Hill 19:12**, the train TfL returns, fare **unknown** (stations without zone data) |
| S4 Balanced | +3 each; implied savings £3.60 / £4.30 | Same plan; A saves £3.60, **B's saving withheld** (a tied separate journey is unpriced; TfL quotes £3.60 for it) |
| S5 | No worthwhile shared route | Same. The no-doubling-back re-solve hit its 6-iteration cap (23 bans): logged as a limitation |
| Sweep, all 8 | Planner 0.6–50 s | Same statuses and Balanced plans in all 8 (other categories not compared). 187 candidates replayed, 0 rejected. Planner 0.8–51 s (S3 still slowest); S1 5.1 s warm, 11.7 s cold including one-off fare-class masks |

## 3. What is verified, what is assumed, what is open

| Claim | Status |
|---|---|
| Every recommended plan, baseline and fallback is followable on the graph | **Verified** by independent replay for every result. The replay checks the parsed graph, not raw source files (sampling raw calls is 3A). *2.1: walking legs could bypass boarding minima, and shared intervals, events and the origin departure time were not fully checked; closed in Engineering 2.1* |
| Linked trips are applied at the right calls | **Verified** on fixtures and all 53 London links; joins and divisions only where the GTFS row names a coherent station |
| Earliest arrival, profiles and fewest rides are exact for the graph | **Verified** against brute force on 40 seeds × 2 generators |
| Split tree reaches every tree-shaped Pareto point (no doubling-back rule off) | **Verified** on 80 random timetables. With the rule on it is conservative: 79/85 (plain) and 66/70 (rich) brute-force points reached |
| Cheapest is the cheapest plan | **Not claimed.** Cheapest found among searched plans plus three fare families |
| Fares | Unchanged estimates (3C). Savings are withheld whenever a tied separate journey or either side is unpriced |
| Interchange and walking times | Unchanged assumptions (3B). Now surfaced per traveller as the tightest connection with its certainty |
| Large groups and strict companions | Locks are never lost, but menus are bounded: `no_plan_found` is not a proof |
| Escorts | Shared final movement only; delivery through the final walk is not modelled |
| Travellers already aboard | Routed for one traveller or via menus in groups (the split tree requires everyone off-vehicle); fares unknown |

**Remaining limitations worth knowing:**
* **A through train split into two trip IDs** counts as two shared intervals, so "longest continuous" can understate.
* **The no-doubling-back rule** still uses global bans with an iteration cap.
* **k = 3–4 runtime** is dominated by joint label dominance (S3 51 s).
* **The fare-class masks** take about 6 s once per process.

## 4. Recommended roadmap adjustments

1. **3C should start with the S4 direct train.** National Rail-only stations without zones made a TfL-equivalent comparator unpriceable. Zone coverage, not tariff rules, is the first blocker to honest savings. Measure the withheld-saving rate on the benchmark.
2. **3A should add endpoint identity.** Station-centred catchments versus TfL station IDs were a confounder in every TfL comparison. Run comparator queries with identical endpoints before attributing differences to routing.
3. **3B should use the fragile flags as its worklist.** S1's Canada Water (0 s) and Bond Street (60 s) are the first stations to source or time.
4. **Pull the history-aware suffix (4.1) forward if 3B sensitivity is blocked.** The ban iteration cap was hit in S5, and S3 dominates runtime. Both block affordable sensitivity runs.
5. **Keep fare-class scans and replay as permanent pipeline stages.** With a deadline cutoff on the restricted scans, S1 takes 5.1 s warm (Engineering 1 recorded 7.9 s in a single cold run), and they changed what users would be told.

## 5. Readiness for Engineering 3

Ready, with the caveats above.
* **Holds:** the import–search–replay–compare chain is consistent on scheduled data. Every number a user sees comes from a replayed journey. Unknowns are shown as unknown.
* **Not yet shown:** that London's interchanges, walks and fares are right. That is Engineering 3's job.
* **Ready for it:** a stable movement identity, onboard state and versioned graphs, which Engineering 6 (live replay) also needs.
