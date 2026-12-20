# Engineering 4.5 · Collective refinement

20 December 2026 · branch `engineering/collective-refinement` (from `review/engineering-4-5` at 95b7ec9 = main `a54a64e` plus the review) · [Independent review](08-independent-review-engineering-4.md) · [Plan](09-engineering-4-5-plan.md) · [Validation protocol](10-engineering-4-5-validation.md) · [Evidence (Experiment 17)](../../experiments/17_engineering_4_5/README.md) · [Roadmap](../../ROADMAP.md)

## Summary

Engineering 4.5 fixes every finding of the [independent review](08-independent-review-engineering-4.md), F1–F10, and the defects the new checks found on the way. It measures the result against the [validation protocol](10-engineering-4-5-validation.md).

* **Correctness.**
  * An independent raw-event oracle, which never imports the planner, agrees with it on all 880 registered synthetic scenarios (398 scored): no invalid or inadmissible plan, false proof, false unreachable verdict or wrong instruction.
  * Every London plan, alternative and fallback replays and passes a new final gate.
  * 96 integrity rules are mutation-checked.
* **Quality.**
  * G21's earlier shared plan is back under unchanged assumptions: Balanced and Fastest give 3,660 s together with nobody delayed, and the earlier 3,540 s witness is in the frontier.
  * No current recommendation, on the benchmark or the new blind London pool, is dominated by any earlier recommendation that still passes the final gate.
  * Eight earlier plans, mostly Maximum Time Together, are trade-offs that are no longer offered (§4).
* **Performance.**
  * With the optional native kernel, all 30 benchmark groups finish within 120 s: median 1.7 s, p90 8.1 s, slowest 23 s, against 1.5 / 23.4 / 65 s for Engineering 4 on the same machine.
  * The large-group tail is 2.75× faster.
  * Small requests are about 20% slower, and without the kernel the large-group tail is slower than Engineering 4.
* **Service.**
  * Full garbage collections pause a long-lived process for about 3 s, so a service must freeze the loaded timetable.
  * Four loops without budget polls were found and fixed.
* **Recommendation.** A **limited, controlled integration trial** after the independent review, under the conditions in §10. No public navigation.

## 1. Scope, baselines and how evidence was kept

Work started from verified main `a54a64e` plus Astra's review (`95b7ec9`). `3aab9ee` remains the corrected historical control and `a54a64e` the Engineering 4 control. Both were run again on this machine with the current runner, so every comparison below is paired under `ledger.pair`: same graph, policy, registry, runner, interpreter, OS, CPU, memory and settings, with only the code and the native setting varied on purpose. No registry request changed and no feed was acquired.

**Evidence ledger (P0).** Experiment 17 keeps one immutable line per attempt. Each line holds the source revision, a hash of any uncommitted change, a content hash of the planner, the runner hash and the machine, graph, policy, registry and settings. The ledger refuses duplicate attempts and refuses writes outside its folder, and attempts that differ in a controlled field cannot be paired. Each record keeps coverage, comparators, every category and alternative as dated actions and as outcomes, replay results, all planner counters and memory before and after.

`legacy.py` recounts Experiment 14 from its saved rows alone. It reproduces 22/30 → 30/30 completion, the eight changed groups (G09, G18, G19, G20, G21, G22, G28, G30), 42 → 73 category entries and the 9.769 median paired CPU ratio. Tracing overhead could not be separated from run-to-run noise on G02 and G22 (two interleaved warm pairs each).

**Registered pools (P0).** Synthetic training, regression and blind pools were registered by seed and hash before any heuristic was chosen. There are three families: `tiny`, `dense` (sizes 2–12) and `reach`. `reach` was added before any heuristic choice because 151 of 200 `tiny` training scenarios had an unreachable person.

A London blind pool of 16 new public-station groups was also registered: all four endpoint patterns, sizes 2–12, staggered readiness, three onboard joins and five lock or delivery requests. It was evaluated once, at the end (§9).

## 2. Independent oracle (P1)

`tests/oracle_events.py` is a standard-library raw-event reference that never imports the planner. Paths are action words:

- `start`/`onboard`, then at most one initial change;
- `board`, `ride`, `link` and `alight`, with pick-up and set-down rights applied;
- `walk`/`egress` at the end;
- `deliver` for an escort's walk to a door and back.

Each movement can be used at most once, so zero-time cycles terminate and earn nothing. The oracle keeps three sets apart:

- **physical**: the product of complete paths;
- **admissible**: the history policy plus the explicit contracts;
- **objective**: vectors with witness sets, and per-pair continuity.

It counts every elimination by reason, and an aborted enumeration is unscored.

`tests/scenario_adapter.py` builds planner inputs from the same raw facts. It decodes every returned journey into an action word and checks membership by actions. It also checks every coordination instruction against each named person's own actions, and recall. `shrink()` reduces a mismatch to a minimal scenario. On the unmodified code the oracle rediscovered F1 (a false unreachable verdict and a false proof), F2, F3, F4 and F10, and the bounded loss in the 24-service diversity fixture.

## 3. Findings and how each was closed

| Finding | What was wrong | Fix | Evidence |
|---|---|---|---|
| **F1** P0 | Zero-second connections at one clock were scanned in trip-ID order, so reachability depended on names (false unreachable, false proof). | `CompiledTimetableIndex.build` orders such blocks by dependency (same trip, named link, zero-minimum change); reverse scans read the dual order. A dependency cycle makes the index proof-ineligible. No negative verdict is issued past `graph.time_window_sec` or under a cycle. | Name permutations match the oracle (60 random cases × 3 renamings). Every oracle-usable movement is viable (200 training scenarios). London: 5,916 zero-second connections, 651 shared clocks, 0 moved, 0 cycles. |
| **F2** P0 | A through rider was told to alight with someone who finished; event identity ignored the vehicle and multiplicity. | Every movement records how each rider got on (board, aboard, through) and off (stay, through, alight), from journeys and independently from replay. New `couple` and `divide` events. Events are compared as a multiset including the vehicle (`event_key`). | Linked, through, division-without-set-down and staged-join fixtures. Corrupting vehicle, stop, time, roles or kind, duplicating or removing an event: all rejected. |
| **F3** P0 | A misspelled mode became ordinary sharing; "escort" checked only the last ride. | Requests are validated. Four explicit contracts: `shared_segment` (total or continuous), `final_ride` (the old relation, renamed), `station_handoff`, and `escort_to_destination` (finish together, or walk to the door and back and travel on, with an agreed extra allowance). Planner and replay check each contract independently. `routing/witness.py` builds escort journeys. Fares split at an escort's exit. | Oracle agreement on weak, handoff and delivery fixtures; malformed requests refused. |
| **F4** P1 | Continuity was the longest fixed-membership piece, so a third rider joining broke a continuous pair. | `pair_continuous_sec`: per pair, across joins and stay-aboard links; a change interrupts. | Third-joins, relay, link, interrupted and same-line-different-vehicle fixtures; oracle continuity agrees. |
| **F5** P1 | The accelerated Pareto filter was not a strict partial order. | A written product order; a known and an unknown price are incomparable; content never decides dominance; presentation-equivalent ties collapse afterwards; output ordered by content. | Exhaustive irreflexivity, asymmetry and transitivity on a small alphabet; incremental equals all-pairs under random orders; the review counterexample agrees in all six permutations. |
| **F6** P1 | Approximate prices changed menus, DP proxies and cheapest-each. | Decision-grade prices only, everywhere. An unknown price is imputed at the person's dearest known option; the DP reference follows the same rule. | Perturbing only approximations changes nothing (DP and whole planner). |
| **F7** P1 | Replay trusted several comparison fields. | `finalise_plan`: a separate final gate that needs a complete comparison held to immutable `ComparatorEvidence`, reprices every journey and requires a replayable fallback. | 14 single-field corruptions, a missing comparison, a substituted traveller, altered comparator membership and a valid but different comparator: all rejected. |
| **F8** P1 | Useful candidates were lost before ranking (G21). | See §4. | §4, §9. |
| **F9** P1 | Budgets were cooperative and sometimes unchecked; stops named the next stage. | Check before relabelling; injectable clock; cancellation; memory ceiling; polls in scans, comparison, lock assembly, DP, neighbourhood and final gate; a final check before returning. | An injected clock expiring in each of nine stages stops there and claims nothing. Measured overruns in §7. |
| **F10** P2 | Onboard states before the vehicle arrived; global split bans; DP winners collided by trip. | Onboard interval checked (live matches refused). Split bans apply only to histories that would double back (kept bits). Reconstruction first tries an onward leg avoiding the plan's own stations, and later legal legs become candidates. Identity is by full action. | Two-prefix fixture keeps the joint outcome; projection and memo on/off agree; future-mask recurrence checked. |

Two further defects found by the oracle sweeps were fixed. A zero-second movement leaving exactly at the ready moment was dropped from a rider's movements, which produced a wrong join instruction. And the start stop was not counted when a journey left it on foot and rode back through it.

## 4. Admission and recovery of useful candidates (P5)

All changes are general rules, measured on dev groups and then verified on G21. The old routes are evidence only and never seed the planner.

- **Admission before slots.** A journey that doubles back, for someone not exempt, never takes a menu, beam or lock slot. Exemption needs every known earliest tie to double back; previously one scan's choice decided it.
- **Exits.** `journeys_via_trip` offers the earliest tied exit too, and replaces an inadmissible latest tied exit by the next admissible one. That is G21's A at Canada Water.
- **Boardings.** It also offers boarding further along directly from an origin (GRP-07). `later_boarding_ties` boards the last vehicle at a later call by another feeder (G21's C by bus 244), using one scan without that vehicle.
- **Priced family.** Each person gets journeys through the same runs in the evidence-priced network: buses and trams, plus TfL rail between zoned stops. A fully priced shared plan, and Cheapest, therefore stay reachable. No zone is guessed.
- **Companion opportunity.** Anchor slots are reserved per companion. Chains of two runs start from being aboard the first. A second pass anchors on runs that other members' candidates actually ride (targeted shared prefixes).
- **Protected assignments.** DP lanes for "nobody delayed" and "every price decision-grade" run on restricted menus. A bounded single-substitution neighbourhood around every DP winner keeps practical trades the proxies do not price.
- **Locks (P6).** Fail-first backtracking with an admissible shared-time bound replaces the first-200,000-combinations product; running out is reported, never proven. Runs all members of a lock could ride are anchored for each of them.

**Verdicts against earlier plans** (`witness_check.py`, final configuration). Each reference plan is rebuilt from the timetable, replayed, held to the current comparator evidence and passed through the final gate. It is then compared with the current frontier under the planner's own dominance order.

| Reference | Retained | Dominated | Not offered (trade-off) | Dominates a current recommendation |
|---|---|---|---|---|
| Engineering 3 witnesses (G19, G21, G22, G30; 16 category plans) | 10 | 0 | 6 | none |
| Engineering 4 recommendations, all 30 groups (73) | 62 | 5 | 6 | none |
| Engineering 4 on the blind pool (28) | 17 | 6 | 2 (+3 B09 plans the checker could not rebuild) | none |

* **G21** (the protocol's gate).
  * A's Canada Water exit and C's tie are recovered.
  * Engineering 3's 3,540 s Balanced and Fastest witness is in the frontier and passes the final gate. The current Balanced and Fastest have 3,660 s with nobody delayed.
  * Engineering 3's Cheapest (5,676 s together) is still decision-grade but not offered. The current Cheapest has the same arrivals, 1,500 s more together and every fare known (£23.20 in all). In exchange, A, C and E set off up to two minutes earlier, with two more changes in all.
  * Engineering 3's Maximum (8,040 s) is a trade-off against the current 10,088 s, with different delays.
* **G20.** The final check found Engineering 4's Balanced and Fastest plan dominating the new one: equal in everything except the longest uninterrupted ride (1,200 s against 1,114 s). B and C ride the same two buses, and Engineering 4 had them change one call pair later. Two general rules fix it:
  * **Change-point siblings:** a kept journey's twins on the same vehicles and clocks join outside the menu cap.
  * **Coordinated change points:** everyone changing together at one call pair is also offered changing together at another.

  G20 now carries Engineering 4's plan, in 1.1 s instead of 9 s.
* **Not offered, all trade-offs with no current plan dominated:**
  * Maximum Time Together on G19 (4,860 s; B's Central-to-District chain is not generated), G20, G22, G24, G30 (4,320 against 4,200 s), B03 (7,920 s) and B15;
  * Cheapest on G21 and G24;
  * G22's Engineering 4 Balanced and Fastest (more continuity, longer journeys for C and H).
  * Engineering 3's G22 Balanced witness doubles back for three people, so the history policy does not admit it.
* **B09.** The checker cannot rebuild Engineering 4's plans, because its access step does not reproduce the request's readiness. Both versions give A the same journey.

## 5. Convergence, locks and larger parties (P6)

Different origins converge on dated movements. Menus are built per person from their own exact scans, and every candidate is a complete journey. The split tree is kept for its eligible case: a common origin, at most four people, no handoff or delivery requirement.

What was added:

- **Witnesses.** `routing/witness.py` builds an escort's journeys for each journey of the person they escort: getting off with them, walking them to the door and back, or finishing together.
- **Joining the shared vehicle.** Anchored journeys can board further along directly from an origin. Chains connect two runs, and peer runs let a person join the vehicles companions actually take.
- **Locks.** Locked components are assembled fail-first with an admissible bound on shared time.

Each case below is checked against the oracle: returned plans must be physical, keep every requirement and carry correct instructions, with outcomes matched where the product can be enumerated.

| Case | Result |
|---|---|
| All four endpoint shapes | ok, no mismatch, oracle front matched |
| Coordinated deviation: both members leave their own fastest train to share a slower one under a lock | ok, the single feasible outcome |
| Staged three-member join | ok; joins at Y (one boarder) and Z (one boarder) with the right people already aboard |
| Overlapping pairwise locks on different sections | ok; the same people as one three-way lock is impossible and is proven so (the oracle agrees) |
| Escort with delivery and a third traveller | ok |
| Lock assembly with the only satisfying pair beyond 250,000 combinations | found in under 2,000 steps; exhausting the step limit is reported, not proven |
| Registered `dense` pool, sizes 2–12 | Thin evidence. The generator, registered before tuning, leaves someone unreachable in 71 of 80 scenarios across the training, regression and blind pools. Of the other nine, the 7- and 8-person plans are valid person by person, but their joint products are too large to enumerate, so they are unscored. Large-party evidence therefore rests on London G21–G24, the London blind pool (replay and final gate) and the fixed fixtures above, not on oracle recall. |

Bounded search remains bounded. Recall on the `reach` training pool is 208/215 nondominated vectors after P5–P6, and 66/68 on `tiny`. A plan that requires arbitrary repeated splitting and rejoining is not searched for explicitly; it is found only when the menus happen to contain it.

## 6. Reliability and changing an active plan (P7)

**Margins.** Replay now records every boarding: first, change, stay-aboard or aboard. Each entry has the dated departure, the person's readiness, the end of their walk, the spare time and the evidence for the minimum. A first boarding's margin is labelled "own timing", because it depends on when the person sets off and is not a timetable fact. `reliability.margins` attributes a join to the boarding (person, step, trip and call) that makes it, so a trip calling twice at one stop cannot misattribute it.

**Stress tests.** `reliability.stress` replays a fixed plan with stated seconds added to every change, or separately to every first boarding. For each person who would miss a boarding it gives the recovery journey (the earliest onward journey from that point, exact on the timetable), its delay and whose company is lost. A margin equal to the shock survives. No probability is stated. The London results are in §9.

**Changing an active plan.** `replanning` defines an immutable `ActivePlan` (version, snapshot, requests, requirements, plan). A `StateDelta` records what happened: someone is late, aboard another vehicle, has withdrawn, has joined, changed destination or has an uncertain position. `propose_change` recomputes jointly from everyone's current state and reports each affected person with reasons: a different connection, arrival, fare or company, or a requirement that no longer applies. Every affected person who is still in the group must approve. `apply_proposal` changes nothing on a decline, a missing approval, a stale version or a different snapshot. An uncertain position asks for confirmation instead of guessing.

Tests cover a late member, a decline, a stale acceptance, a newly affected companion under a lock, an uncertain position, a withdrawal that drops a requirement (and says so), a changed destination and positions read from the plan. Recomputation is full; no partial reuse is enabled. A proposal therefore costs the same as planning from the current state, which is the reference P8 asks to compare any reuse against.

## 7. Performance, memory and concurrency (P8)

**Setup.** All runs used one machine: AMD Ryzen 5 5600 (6 cores, 12 threads), 16 GB, Windows 11, Python 3.13.15. The graph was `london-2026-12-18-…-pol:3b7a22a9` and the registry `8b24c271…`. Each run had a 120 s budget, warmed up on G01, and used the same runner (`b60eaead…`). Every line pairs under `ledger.pair` with only the code (and the native setting) varied.

Three configurations were compared:

* **Engineering 4 control:** `a54a64e`, run with the current runner.
* **Engineering 4.5 with the kernel:** `81abf13`.
* **Engineering 4.5 Python reference:** `81abf13` with `UNISON_NATIVE_DP=0`.

The final configuration (`7d298e7`) was measured again: a full sweep, three repeats of the tail with `gc.freeze`, the blind pool and the service bench. It differs from `81abf13` in four ways: the canonical traveller order, budget polls in the candidate loops, the change-point rules (§4) and explanatory text. Only G20's outcome changed (§4). Percentiles are nearest-rank, with a timed-out run counted as over budget. With 30 groups, p90 is the third-slowest group and says nothing about a population.

**Frozen benchmark, one full sweep each.**

| Run | Completed | p50 | p90 | max | total wall | process peak | statuses | category entries (all replayed) |
|---|---|---|---|---|---|---|---|---|
| Engineering 4 control | 30/30 | 1.50 s | 23.4 s | 65.1 s | 247 s | 1,566 MiB | ok 21, separate 7, no plan 2 | 73 (10 Cheapest) |
| Engineering 4.5 with the kernel | 30/30 | 1.79 s | 8.6 s | 21.1 s | 119 s | 1,475 MiB | ok 22, separate 6, no plan 2 | 79 (13 Cheapest) |
| Engineering 4.5 Python reference | 30/30 | 1.70 s | 21.2 s | 92.3 s | 267 s | 1,575 MiB | ok 22, separate 6, no plan 2 | 79 (13 Cheapest) |
| **Engineering 4.5 final (`7d298e7`), with the kernel** | 30/30 | 1.71 s | 8.1 s | 22.8 s | 113 s | 1,477 MiB | ok 22, separate 6, no plan 2 | 79 (13 Cheapest) |

The first three rows are `81abf13`; the Python reference was not swept again in full, but its tail was (below). Paired CPU, Engineering 4 against the final configuration: total 246.7 s → 113.1 s. The typical group is still slower (§ below).

**Tail with `gc.freeze`.** The same nine groups, three repeats each, one process per run with `gc.freeze` after loading. This is the cleanest comparison, because collector pauses are gone:

| Group | Engineering 4 min / median / max | Engineering 4.5 final, with the kernel | Final, Python reference (one run) |
|---|---|---|---|
| G02 | 0.3 / 0.3 / 0.4 | 0.4 / 0.4 / 0.4 | 0.4 |
| G07 | 2.6 / 2.6 / 2.7 | 2.9 / 2.9 / 2.9 | 3.1 |
| G20 | 2.6 / 2.7 / 2.8 | 1.1 / 1.1 / 1.1 | 1.5 |
| G21 | 13.0 / 13.3 / 13.7 | 4.5 / 4.5 / 4.6 | 22.4 |
| G22 | 25.8 / 25.8 / 26.7 | 5.7 / 5.7 / 5.8 | 30.4 |
| G23 | 21.5 / 21.8 / 22.5 | 7.5 / 7.9 / 8.2 | 37.6 |
| G24 | 54.1 / 57.2 / 57.5 | 18.3 / 18.7 / 19.8 | 87.5 |
| G25 | 6.5 / 6.8 / 7.4 | 7.9 / 8.1 / 8.6 | 8.6 |
| G27 | 63.6 / 63.8 / 65.2 | 2.6 / 2.7 / 2.7 | 2.7 |

Sum of medians: 194 s → 52 s (median per-group ratio 2.75).

**Tail without `gc.freeze`** (at `81abf13`):

| Group | Engineering 4 min / median / max | 4.5 with the kernel | 4.5 Python reference |
|---|---|---|---|
| G02 | 0.3 / 0.3 / 0.3 | 0.4 / 0.4 / 0.4 | 0.4 / 0.4 / 0.4 |
| G07 | 3.0 / 5.1 / 5.2 | 3.0 / 5.1 / 5.2 | 3.2 / 5.0 / 5.4 |
| G20 | 2.7 / 2.8 / 3.7 | 8.5 / 9.0 / 11.2 | 8.5 / 9.0 / 11.4 |
| G21 | 14.0 / 14.0 / 14.1 | 4.5 / 4.7 / 5.1 | 20.6 / 21.2 / 22.4 |
| G22 | 26.5 / 27.9 / 29.4 | 8.6 / 8.8 / 14.2 | 30.1 / 32.0 / 33.9 |
| G23 | 23.4 / 25.3 / 26.9 | 7.7 / 10.4 / 12.7 | 40.3 / 42.1 / 43.4 |
| G24 | 59.2 / 59.8 / 61.1 | 18.4 / 21.1 / 24.2 | 85.7 / 92.3 / 106.5 |
| G25 | 6.8 / 6.9 / 9.1 | 8.1 / 10.6 / 12.5 | 7.8 / 8.6 / 12.1 |
| G27 | 65.1 / 66.2 / 72.2 | 2.5 / 2.5 / 3.1 | 2.5 / 2.5 / 2.8 |

No group changed outcome between repeats. Repeats differ by up to about 5 s, mostly in steps of about 2.8 s; that is a full garbage collection (below).

**What the numbers say.**

* **The tail improved where the work changed.**
  * G27 (66 → 2.5 s) improved because escort requests no longer enter a split tree that never checked delivery (E45-08). This is a correctness change, not a speed-up.
  * G21–G24 improved because of the kernel (§8).
* **Without the kernel, the large-group tail is worse than Engineering 4.** G24 takes 92 s against 60 s, and G23 42 s against 25 s, because the generation in §4 gives the combination more to do. The Python reference meets the budget, but it does not protect Engineering 4's tail.
* **Small requests are slower.** Over the 23 groups Engineering 4 finished in under 5 s, the median group is 1.22× slower (+0.25 s).
  * The extra time goes to menus (exits, boardings and the priced network), replay and the final gate, and ranking larger candidate sets.
  * With `gc.freeze`, G07 takes 2.9 s against 2.6 s and G25 8.1 s against 6.8 s.
  * A run with fixed menus, to separate added function from overhead, was not made.
* **G20.** At `81abf13` it took 9 s, because its menu product (11,550) sat just under the exact Cartesian limit (12,000). The change-point siblings (§4) push it over, onto the DP path with alignment: 1.1 s, with a better Balanced plan.
* **First query of a process.** Cached graph load 7.3–7.6 s (650 MiB private), index build 11.4–12.3 s (1,195 MiB), prewarm 5.5–6.0 s (1,284 MiB): about 25 s before the first request.

**Garbage collection and gaps between polls.**

* **Collector pauses.** The ledger recorded gaps of up to 5 s between budget polls, about 2.8 s in most heavy groups, even in groups whose work was tiny. They are full (generation 2) garbage collections walking the roughly 1.3 GB object graph of the timetable. They hold every thread, and they explain the 2.8 s steps between repeats.
  * The service bench recorded collections of 2.70–2.85 s (3.2 s under concurrency), matching the gaps.
  * With `gc.freeze()` after loading, the longest collection was 58 ms serial and 396 ms with four concurrent requests. The tail's run-to-run range shrank from up to 5.6 s to under 1.5 s.
  * `gc.freeze` is a runtime setting, not an algorithmic gain, and every comparison above names it. A long-lived service must apply it after loading the snapshot (§10).
* **Loops that did not poll.** With pauses out of the way, the gaps exposed four loops with no poll: up to 1.7 s in ranking (the Pareto filter, G20), plan merging and admission, and 1.2 s in the neighbourhood's own filter (G24).
  * All four now tick the budget (`tests/test_budget_and_cancellation.py`, mutation M94).
  * The longest remaining step that cannot poll is the Python DP's beam cut, a single sort: about 0.4 s on G24, and the Python reference only.
  * Kernel calls appear as one gap in the budget's own counter, but the kernel polls the cancel flag and its deadline every 4,096 transitions. Cancelling G24 inside the combination stage returned in 44–101 ms with the kernel and 70 ms without, and `tests/test_native_dp.py` checks that the kernel stops at its deadline.

**One process, several requests** (`service_bench.py`, final configuration, kernel built, `gc.freeze`; the `81abf13` runs without `gc.freeze` are in `results/service_e45-*.json`):

* **Memory.** The read-only index is shared. Private memory stays at about 1,290 MiB through serial, concurrent and queued requests (peak working set 1,400 MiB; 1,476 MiB after G24). A request costs tens of MiB, not a second 1.3 GB worker.
* **Throughput.** Threads add none.
  * CPU over wall stays at 1.00–1.01 for one, two and four concurrent G20 requests (0.9 s for one, 3.9 s for four), because Python holds the GIL.
  * The kernel releases it, so a heavy mix reaches 1.15.
  * A light request beside a heavy one waits: G02 took 0.80 s next to G21 and 1.9 s inside a mixed four.
* **Queueing.** A bounded pool of two workers given eight requests: the last waited 8.0 s.
* **Cancellation and overrun.**
  * Cancelling G24 after 1 s returned `search_incomplete` 37 ms later.
  * A 1 ms budget stopped after 3 ms.
  * G21 finished inside a 5 s budget (4.6 s), and G24 inside 120 s (18.4 s).
* **Gaps between polls.** Longest gaps on the final code with `gc.freeze`:
  * Python reference: 420 ms (G24's beam cut).
  * With the kernel: up to 2.4 s on G24, measured across kernel calls that poll internally (cancelling inside them took 44–101 ms).
  * Without `gc.freeze`: about 3 s (collections).

A deployment should therefore run one process per core or per memory share, with a bounded queue in front of it. Threads only overlap kernel time and waiting.

## 8. Native combination kernel (P9)

**What it is.** `native/unison_dp.rs` is about 200 lines of dependency-free Rust behind a C ABI, built by `python native/build.py` with plain `rustc` (1.100.1, `-O`, static CRT). It runs only the transition loop of `_combine_layers_dp`: the Python code still prepares rows, classes and occupancy words and reconstructs the winners. `routing/native_dp.py` copies the prepared rows into owned ctypes arrays, releases the GIL for the call and passes a cancellation flag that the kernel polls every layer and every 4,096 transitions. It returns choices, the score and every counter. If the library is missing, `UNISON_NATIVE_DP=0` is set, or the kernel rejects its input (status codes), the Python loop runs instead. It is never trusted silently.

**Equivalence.** `tests/test_native_dp.py` runs identical prepared rows through both implementations and requires identical choices, truncation and counters. It covers:

* 60 seeded layer sets × the four objectives × beams 1, 3, 17 and 25,000 (heavy truncation and none; over 300 comparisons);
* movement classes across 64-bit word boundaries, locked layers and empty layers;
* invalid input (rejected, not trusted), cancellation and two concurrent calls;
* a whole planner run with and without the kernel.

On London, all 79 category entries on the 30 groups are identical with and without the kernel, in actions and outcomes (paired, 0/30 changed), and so are the nine tail groups in each repeat.

**Measured gain** (same commit, same machine, kernel on or off):

| Group (people) | Combination stage, Python → kernel | Kernel call | Copy into the kernel | End to end, median of three |
|---|---|---|---|---|
| G21 (6) | 18.1 → 1.5 s | 1.14 s | 1.8 ms | 21.2 → 4.7 s |
| G22 (8) | 25.1 → 1.9 s | 1.58 s | 2.3 ms | 32.0 → 8.8 s |
| G23 (10) | 37.6 → 3.3 s | 2.91 s | 2.6 ms | 42.1 → 10.4 s |
| G24 (12) | 79.3 → 10.8 s | 9.43 s | 3.9 ms | 92.3 → 21.1 s |

The kernel turns the DP from the dominant cost into a minor one. End to end, the large groups gain 4.4–4.6×. The rest of the time is the Python scans, menus and gates, which the kernel does not touch. Copying into the kernel costs under 4 ms. Process peak memory is lower with the kernel (1,475 against 1,575 MiB) because its DP states are flat arrays, not Python dictionaries. Native allocations were not counted separately. Groups that never reach the DP are unchanged within noise.

**Gate (validation protocol, runtime point 5).** Equivalence: met. A repeatable end-to-end tail gain beyond paired noise: met (G21–G24 medians and ranges do not overlap). Memory: within the envelope. Fallback and cancellation: tested. Source install: tested on Windows x64 only, and there are no wheels (E45-13). **Decision:** keep the kernel as an optional accelerator with the Python loop as the reference. Without it the planner is correct and slower (§7). Deferred, as planned: native scans, split tree and ranking; SIMD; routing on the phone.

## 9. Validation against the protocol (P10)

The final configuration is `9cace1e` (planner identical in behaviour to the measured `81abf13`, §7). Statuses: **passed**, **partly** (met with a stated exception), **failed**, **unsupported** (not built) and **unmeasured** (built, not measured).

**Synthetic oracle sweeps on the final planner.** A scenario is scored when the oracle enumerated it completely and everyone could reach a destination.

| Pool | Family | Scenarios | Scored | Mismatches of any class | Recall of nondominated vectors |
|---|---|---|---|---|---|
| training | tiny / reach / dense | 200 / 200 / 40 | 49 / 143 / 3 | 0 | 66/68 · 208/215 · 6/6 |
| regression | tiny / reach / dense | 100 / 100 / 20 | 29 / 71 / 2 | 0 | 40/42 · 111/115 · 1/1 |
| blind (once, then again after the order fix) | tiny / reach / dense | 100 / 100 / 20 | 23 / 77 / 1 | 0 | 19/19 · 129/137 · 1/1 |

The mismatch classes are: invalid plan, inadmissible plan, false proof, false unreachable, wrong instruction, dismissed useful sharing and planner exception. The regression pool is archived as a CI check (`tests/test_oracle_archive.py`). The scored scenarios total 398, of 880.

**London blind pool** (16 new groups, run once per version):

| Run | Completed | p50 | p90 | max | Statuses | Category entries (all replayed) |
|---|---|---|---|---|---|---|
| Engineering 4 control | 16/16 | 2.5 s | 28.1 s | 34.6 s | ok 8, no plan 4, separate 1, search_error 1, unsupported 2 | 28 (4 Cheapest) |
| Engineering 4.5 with the kernel | 16/16 | 3.8 s | 8.1 s | 13.1 s | ok 10, no plan 3, separate 1, unsupported 2 | 37 (7 Cheapest) |

* **B12.** Engineering 4's `search_error` (a baseline that "leaves" before its first step) is gone.
* **B16.** Changed from `no_plan_found` to `ok`.
* **Other changes.** Seven groups changed recommendations, mostly to more company for a stated delay. No Engineering 4 blind recommendation dominates a current one (§4).
* **B05 and B10.** Both versions refuse these as `unsupported_request`, correctly. The registered generator put the request moment 30 s before the named next call's *departure* rather than its arrival, so where the train dwells it had already reached that call. Only B15's onboard join, where the train does not dwell, is a real test. The pool stays frozen; a corrected generator would be a new version.

**Robustness on the benchmark** (`robustness.py`; deterministic what-ifs, no probabilities).

Margins, counting boardings once per category plan:

* Of 589 changes, 41% have under 60 s spare.
* Only 30 rest on a published minimum. The rest are assumed (70), estimated (215) or uncertain (274).
* Separate journeys look the same: 39% of their 120 changes have under 60 s spare.

Fixed-plan shocks: the share of people who keep every boarding.

| Shock | Balanced | Fastest | Max Together | Cheapest | Separate |
|---|---|---|---|---|---|
| +60 s at every change | 47/88 | 47/88 | 32/88 | 17/51 | 47/88 |
| +120 s at every change | 26/88 | 26/88 | 16/88 | 6/51 | 24/88 |
| +60 s at every first boarding | 44/88 | 46/88 | 33/88 | 13/51 | 49/88 |

* Whole parties rarely survive: 3 of 22 Balanced parties at +60 s (5 of 22 for separate journeys).
* Maximum Time Together loses the most company (40 people at +60 s, against 24 for Balanced).
* Cheapest, which favours buses with more changes, is the least robust.
* When a first boarding is missed, the earliest onward journey can arrive *before* the plan (by up to 8 minutes). The plan had waited for company, so the person arrives sooner but alone.

**Matrix.**

| Requirement (protocol) | Status | Evidence |
|---|---|---|
| Zero invalid plans, false proofs, silent lock changes, unsupported savings or exact-domain mismatches | passed on everything tested | 0 mismatches on 398 scored scenarios. Every London plan, alternative and fallback replays, and recommendations pass the final gate (79/79 benchmark, 37/37 blind). The 14 corruption tests (F7) are rejected. |
| G21: A's Canada Water exit, C's tie, the original witness; ≥ 3,540 s accompanied with nobody delayed (Balanced and Fastest); Cheapest; Maximum | passed; Cheapest and Maximum documented trade-offs | §4 |
| G19 and G30 chains; G18 and G28 gains; G09, G20, G22–G24 inspected; no unexplained losses; no new recommendation dominated by an available valid witness | partly | No dominated recommendation after the G20 fix. The G18 and G28 gains are kept. The G19 and G30 Maximum chains are not recovered (explained trade-offs). |
| Stable under input order, hash seed, repeated requests, trip renaming and equivalent native kernels | passed (order after a P10 fix) | `test_stability` (120 scenarios); 3 repeats; kernel vs Python identical. Renaming *travellers* can still change which of several tied or beam-cut plans is shown (E45-15). |
| Stable cached vs fresh execution | unmeasured | Snapshot load vs fresh build was not compared. |
| Regression floor: 30/30 at 120 s; warm median and p90 protected; no unexplained CPU or memory regression | partly | 30/30 in all three configurations; p90 8.6 s with the kernel. The median is 1.79 s, under the protocol's ~3 s, but small groups are 1.22× slower than the control (§7). The Python reference's max is 92 s. |
| Improvement aim: slowest workloads below about 24 s | passed with the kernel | G24 median 21.1 s (max 24.2 s of three); G27 2.5 s. Not met by the Python reference. |
| Resource envelope; concurrency 1/2/4; queue; refresh and rollback during queries | partly | Peak and idle memory and per-request cost measured; concurrency and queue measured. Snapshot refresh and rollback during queries is unmeasured (no refresh exists yet). |
| Cancellation and overrun bounded | passed with `gc.freeze` | Cancellation 37–101 ms, including inside the combination; a 1 ms budget stops at 3 ms. Gaps without a poll are ≤ 0.42 s in Python (the declared beam-cut sort), and kernel calls poll internally. Four unpolled loops were found and fixed. Without `gc.freeze` a collection can delay a stop by about 3 s (E45-06). |
| Native gate | passed | §8 |
| Reproduce Experiment 15 at original settings | unmeasured | `robustness.py` runs beside it with the current planner and settings. |
| Margins by kind and evidence; +60/+120 s shocks; recovery | passed | Above. Recovery is the earliest onward journey; joint replanning is available through `propose_change` but was not run in the stress tests. |
| Cancellations and sparse backup service simulated | unmeasured | |
| Published minima, prohibitions, unknown calendars, missing zones, fare validity | passed (Engineering 2–3 tests, unchanged) | |
| Expiry of dated snapshots and stale observations | unsupported | E45-11; consumer requirement (§10). |
| Guest plan, linked proposal, changed destination, joining, withdrawal, rejection, stale acceptance, lost location; affected people diffed including company | passed | `test_reliability_and_replanning`, `test_projection` |
| Consumer projection for organiser, linked rider, joiner, escort and fallback, with no private origins | passed | §10 |
| Every new rule mutation-checked | passed | 95/96 on a frozen copy of `7d298e7`. M91 (cancellation) survived because the test was stopped by the kernel's own cancel flag; the test now forbids the kernel and catches M91. |

## 10. Consumer integration readiness

**What a consumer calls.** `plan_collective_journey(index, travellers, constraints, budget_sec=… | budget=…, memory_mb=…)` returns a `CollectiveResult`. Its status is one of eight, each with a stated meaning (`models.CollectiveResult`). Only `constraint_conflict_proven` is a proof, and it is issued only inside the proof-eligible domain (§3, F1). `search_incomplete` claims nothing. A caller can stop a request with `Budget.cancel()` from another thread; the native kernel sees the same flag.

**What a consumer shows.** `unison.projection` gives three plain, JSON-serialisable views under schema `unison-result/1`:

* `organiser_view`: every category and traveller, coverage and limits, and the separate fallback.
* `traveller_view`: one person's own steps, in order:
  * leave by, walk to the stop, board, stay seated, get off, accompany to the door and return, arrive;
  * who is already aboard or joins, every change with its spare time and evidence;
  * the price status (`decision-grade`, `estimate` or `unknown`; a missing price stays missing, and a saving is withheld with the reason);
  * the coverage limits, whose approval a change needs, the requirements that bind the person, and their separate fallback.
* `fallback_view`: separate journeys only, labelled as not a group plan.

Companions appear only where the person meets them on a shared vehicle. Another person's origin, access walk and destination never appear (`tests/test_projection.py`). `experiments/17_engineering_4_5/schema_examples.py` writes all five required views (organiser, joiner, linked rider, escort, fallback) on synthetic fixtures to `results/schema_examples.json`. The joiner's plan, abridged:

```json
{"schema": "unison-result/1", "traveller": "1", "status": "ok", "service_date": "2026-12-18", "category": "Balanced",
 "plan": {"leave_by": "00:03", "arrive": "00:11", "extra_minutes": 0.0, "shared_minutes": 6.7, "companions": ["0"],
  "actions": [{"action": "walk_to_stop", "to": "Y", "walk_sec": 90, "leave_by": "00:03"},
              {"action": "board", "at": "Y", "vehicle": "t", "time": "00:05", "joining": ["0"]},
              {"action": "get_off", "at": "D", "vehicle": "t", "time": "00:11"}, {"action": "arrive", "time": "00:11"}],
  "price": {"status": "decision-grade", "pence": 220, "saving_pence": 0, "basis": "London Nov-2026 PAYG Tariff Rules (whole-path)"},
  "changes": [], "fragile_changes": []},
 "separate_journey": {"label": "travel separately (not the group plan)", "arrive": "00:11", "actions": ["…"]},
 "changes_need_approval_from": [], "requirements": [], "coverage_limits": ["…"]}
```

**Changing an active plan.** Use `replanning.propose_change` and `apply_proposal` (§6). Nothing changes without the approval of every affected person still in the group. A stale or declined proposal leaves the plan as it was, and an uncertain position asks for confirmation.

**Integration requirements** (outside the planner, required before a trial):

1. **Service date.** The snapshot is one dated service day, and every view carries `service_date`. The planner refuses clocks outside the snapshot window, but it has no calendar. The consumer must refuse a request for another date and must stop serving an expired snapshot. Snapshot expiry is not tested here.
2. **Runtime configuration.** Call `gc.freeze()` once the snapshot and index are loaded. Without it, a full collection pauses every request for about 3 s and can make a stop or cancellation late (§7, E45-06). Build the native kernel for the deployment platform, or plan for the Python-only tail (§7, E45-04). Run one process per core or memory share, with a bounded queue; threads in one process do not add throughput.
3. **Waiting.** Set a budget, show a pending state, and show `search_incomplete` honestly. Typical requests finish within seconds; the measured tail is in §7.
4. **Uncertainty labels.** Interchange times are mostly estimated, so changes carry their spare time and evidence. Maximum Time Together is the least robust category (§9). Mixed TfL and National Rail fares are often unknown.

**Decision: limited trial, after the independent review.** No false proof, unsafe instruction or silent relaxation was found anywhere it was tested. The required routing shapes are supported: 2–12 people, all four endpoint patterns, staggered and onboard starts, cascading splits, explicit companion contracts and consented changes. Waits are bounded and stated. The trial needs:

* the integration requirements above;
* labelled uncertainty on every change and price;
* volunteers who know it is a prototype.

It is not ready for public navigation, live repair or reliance on National Rail fares. The trial should stop if a reviewer finds a false proof, an unsafe instruction or a relaxed requirement.

## 11. Remaining limitations and open issues

| ID | Open issue | Evidence | Consequence | Next |
|---|---|---|---|---|
| E45-01 | Bounded search misses some joint outcomes. | Oracle recall: reach 208/215 (training), 111/115 (regression), 129/137 (blind); tiny 66/68, 40/42, 19/19. The missed vectors share at a cost in delay. In 2 of the 4 blind scenarios with misses the planner reported no worthwhile shared route. The oracle has no "worthwhile" policy, so whether those options would have been shown is not established. | A useful option can be absent. No false statement was found: 0 mismatches in every class. | Measure which misses would pass the worthwhile policy before widening generation. |
| E45-02 | The synthetic `dense` family is weakly scored. | 71 of 80 dense scenarios have an unreachable person; joint products for 7–8 people are unscored (§5). | Large-party recall is not measured by the oracle. | Register a new dense generator version with reachable members (the frozen pools stay as they are). |
| E45-03 | Some earlier plans are no longer offered. | Eight trade-offs, mostly Maximum Time Together (§4); none dominates a current recommendation. | An option a group liked before may be absent. | Measure on Engineering 5 whether those trades matter to people. |
| E45-04 | Without the kernel the large-group tail is slower than Engineering 4. | G24 92 s against 60 s and G23 42 s against 25 s (no `gc.freeze`, §7), because §4 gives the combination more to do. | The budget is met, but Engineering 4's tail is not protected. | Build the kernel for the deployment platform (E45-13) or budget for the Python tail. |
| E45-05 | Small requests are slower than Engineering 4. | The median small group is 1.22× slower (+0.25 s); G25 8.1 s against 6.8 s with `gc.freeze`. There was no fixed-menu control. | Typical waits are still under 2 s. | Profile menus and the final gate before Engineering 5 if waits matter. |
| E45-06 | Full garbage collections pause every thread. | 2.7–3.2 s pauses without `gc.freeze`; 58–396 ms with it (§7). | Without the setting, budget stops and cancellations can be about 3 s late. | Apply `gc.freeze()` after loading (integration requirement, §10). |
| E45-07 | Resolved: G20's slowdown and lost plan. | At `81abf13` G20 sat just under the exact limit (9 s), and its Balanced plan was dominated by Engineering 4's on continuity. The change-point rules (§4) fix both: 1.1 s and Engineering 4's plan. | A group near the exact limit can still move between the exact and DP paths as menus change; the DP path relies on the neighbourhood and alignment for trades its proxies do not price. | Watch frontier comparisons when menus change. |
| E45-08 | Escort requests skip the split tree. | The tree has no delivery contract. G27 falls from 65 s to under 3 s and stays `no_plan_found`. | Escort requests rely on bounded menus and witnesses only. | Add the delivery contract to the tree only if the oracle finds losses. |
| E45-09 | Repeated splitting and rejoining is not searched for explicitly. | §5. | Found only when the menus happen to contain it. | Engineering 5 evidence on whether groups want it. |
| E45-10 | Inputs are unchanged since Engineering 3 and 4. | Interchange times mostly estimated; no full OSM walking network; mixed TfL and National Rail fares often unknown. | Spare times and prices carry labels; Cheapest is often unavailable on mixed journeys. | Prerequisites listed in the roadmap. |
| E45-11 | No calendar check in the planner. | The snapshot is one service day; the planner checks only the clock window. | The consumer must check the date and expiry (§10). | Integration requirement. |
| E45-12 | Replanning recomputes in full and uses no live data. | §6. | A proposal costs a full plan. No live position or prediction is used. | Engineering 6. |
| E45-13 | The native kernel is built from source on one platform. | Built with rustc 1.100.1 and tested on Windows x64 only. Linux and macOS library names exist but are untested, and there are no wheels. | Elsewhere the Python reference runs, giving identical results with the slower tail. | Build and test on the deployment platform before relying on the kernel. |
| E45-14 | Recommendation weights stay provisional (OPEN-R02). | Unchanged. | Balanced remains a provisional trade-off. | Engineering 5 preference evidence. |
| E45-15 | Results depend on traveller names when plans tie or the combination beam truncates. | Input order no longer matters (canonical order by ID, P10). On an 8-person synthetic case two tied Maximum Time Together plans, incomparable on each person's changes, swapped with the order. | Renaming travellers can change which tied or truncated plan is shown. Every plan shown is still valid. | Order layers by request content if a measured case shows it matters. |

## 12. Evidence for the independent final review

**Reproduction manifest.** From the repository root, on `engineering/collective-refinement`:

```sh
python -m unison.ingestion.acquire && python -m unison.cli build   # pinned inputs (data/sources.txt); graph version in every ledger line
python native/build.py                                            # optional kernel; needs rustc; output is gitignored
PYTHONPATH="src;tests" python -m unittest discover -s tests       # offline suite, including the oracle archive and stability checks
python experiments/07_integrity_closure/mutations.py              # every integrity rule disabled in turn on a frozen copy
python experiments/17_engineering_4_5/pools.py --check            # regenerates the registered synthetic pools and compares hashes
python experiments/17_engineering_4_5/oracle_sweep.py --pool regression --family reach --label X   # also tiny, dense; --pool blind
python experiments/17_engineering_4_5/run.py --label X [--src OTHER/src] [--only G21,G24] [--repeat N] [--pool blind]
UNISON_NATIVE_DP=0 python experiments/17_engineering_4_5/run.py --label X-python ...               # Python reference
python experiments/17_engineering_4_5/summarise.py --compare A B --vary source_sha256,code_revision,native_dp
python experiments/17_engineering_4_5/witness_check.py G21 auto   # or baseline, or ledger:e4-control
python experiments/17_engineering_4_5/robustness.py
python experiments/17_engineering_4_5/service_bench.py --label X [--src DIR] [--gc-freeze]
```

The Engineering 4 control is `a54a64e` in a separate worktree (`git worktree add ../unison-e4 a54a64e`), run with `--src ../unison-e4/src` so the runner, graph, registry and machine stay the same. Every attempt is a line in `experiments/17_engineering_4_5/results/ledger.jsonl`; `summarise.py` refuses to pair lines that differ in a field the comparison does not name.

**Artefacts.**

* Ledger and summaries: `experiments/17_engineering_4_5/results/` (London runs, oracle sweeps `oracle_<pool>_<family>_<label>.json`, service measurements `service_<label>.json`).
* Archived expected oracle results for the regression pool: `tests/fixtures/oracle_regression.json`, read by `tests/test_oracle_archive.py`.
* Mutation results: `experiments/07_integrity_closure/results/mutations.json` (96 rules, each with the tests that caught it).
* Result schema: `unison.projection.SCHEMA = "unison-result/1"`; examples in §10.

**Rollback.** `UNISON_NATIVE_DP=0` (or not building the kernel) restores the Python combination with identical results. A correctness rule cannot be switched off at run time; rolling one back means withholding the affected claim (plan 09 §13). The previous planner is `a54a64e` on `main`; this branch is not merged.
