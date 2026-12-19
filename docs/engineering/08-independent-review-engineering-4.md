# Independent Engineering 4 review

19 December 2026 · [Handoff](11-engineering-4-5-handoff.md) · [Reproduction kit](../../experiments/16_engineering_4_review/README.md) · [Implementation](09-engineering-4-5-plan.md)

**Proceed with Engineering 4.5. Hold consumer integration of recommendations and navigation.** Engineering 4 made the London problem tractable on this benchmark and made failures much easier to inspect. Two facts are decisive for readiness. A valid strict request can still receive a proof of impossibility, and a replayed plan can tell a traveller to get off a through service. A good result hidden behind a bad candidate is also a product failure, even with perfect replay of everything that reached the gate.

## Scope and evidence

At inspection, local main and remote main and engineering/collective-scale resolved to `a54a64ebc8e68ee50078c33ad354af0d8b7f6c2e`. The [previous review](06-independent-review-engineering-3.md) is preserved at `2d4822c`. Compare with corrected `3aab9ee`. The recorded optimised revision `8f594aa` has identical src and tests to completion. Review experiments live on `review/engineering-4-5`. No production changes, registry changes, weight fitting or new feed acquisition.

I used the [confirmed requirements](../product-discovery/06-requirements-register.md), [decision precedence](../product-discovery/09-decision-and-traceability-register.md), [roadmap](../../ROADMAP.md), reports 01–07, the associated research series and the code as separate kinds of evidence. The journey model takes priority over provisional thresholds and report wording. I reran offline tests and mutations, inspected ingestion through recommendation, recounted the saved Experiment 14 data, probed selected London groups and ran a separate event enumerator. The [validation protocol](10-engineering-4-5-validation.md) defines the next evidentiary standard. This review samples a dated evening network. It does not certify today's service, physical walking paths, live vehicles or tariffs.

### What reproduces

| Claim | Check and interpretation |
|---|---|
| Tests and mutations | 136 in 12.632 s, one documented founder A expected failure. All 51 curated mutations killed on a temporary copy. These check selected invariants. They miss the counterexamples below. |
| Completion | 22/30 to 30/30 under Experiment 14's 120 s cooperative limit. Final statuses are 21 ok, seven no worthwhile shared route, two no plan found. Completion counts all three. Eight baseline stops are censored. |
| Median | The report's rounded order index `round(.5 * 29)` selects item 15, 33.355 → 2.934 s. The midpoint of items 15 and 16 is 33.971 → 2.993 s. Optimised nearest-rank p90 24.384 s, max 67.016 s. Large groups 14.906–64.405 s. |
| CPU and repeat | Median per-pair CPU ratio 9.769 on 22 completed pairs. First optimised total wall 270.318 s, repeat 258.491 s, freeze 239.815 s. Repeat statuses and recorded category ride signatures match. Hardware, scheduling and GC limit generalisation. |
| Replay | Saved flags 42/42 and 73/73. The 73 category entries collapse to 51 distinct group ride signatures. Fresh checks on traced category outputs also passed. Replay shares graph rules and some metric code and cannot prove useful-plan recall. |
| Memory | Optimised process high-water 1,561.3 MiB. [Component and concurrency measurements](../research/15-rust-and-performance.md) explain why charging this amount to each query would be misleading. |

**Correction to “same answers elsewhere”.** Comparing the union of categories per completed pair shows changes on G09, 18, 19, 20, 21, 22, 28 and 30. G09 Maximum has different rides at equal recorded shared minutes and total delay. G18 and G28 gain recommendations. G20 Cheapest changes from 10.9 to 32 accompanied minutes and Maximum from 70.9 to 78, despite Balanced's similar outcome. G21 loses Cheapest. G19 and G30 lose Maximum time. The label-menu ablation also shows G23 differences where the corrected baseline timed out. Avoid treating a timeout as zero quality.

## Findings

P0 blocks reliance on the result. P1 requires closure for a credible integration candidate. P2 needs explicit containment or qualification. Paths below are under `src/unison`. All synthetic inputs and tested interventions are in [Experiment 16](../../experiments/16_engineering_4_review/README.md).

### F1 · P0 confirmed · unsafe negative proof at equal clocks

`routing/individual.py CompiledTimetableIndex.build` sorts by departure, arrival and opaque ID. `routing/exact.py forward_earliest`, reverse profiles, `routing/split_tree.py _Future` and `routing/collective.py _conflict_proof` depend on an order that respects reachability.

Run `compare.py`, cases zero and proof. At 100, z goes O–X, a goes X–Y, both in zero seconds. Published changes at X and Y take zero. u goes Y 100–D 600. Give O a direct alternative 200–700, the other member starts at Y, both want D and require 120 s. They can share 500 s. The planner says `constraint_conflict_proven`. Without the direct alternative and with both at O it reports unreachable. Swap a and z and both cases work. Even feeding *all* positions to _Future, D disappears from O's reachable set in the bad order.

The single sweep consumes a before z makes X reachable. A missing viable position invalidates the proof upper bound. On the pinned London graph `snapshot.py` counted 5,916 zero-duration connections among 1,636,535 and **zero** reverse dependencies in its same-trip, named-link and zero-minimum change check. This is a demonstrated contract error, with no measured London incidence. Require a validated ordering or same-time closure in all scans and history, with a fail-closed unsupported result for unresolved cycles. Test ID permutations, links, dwell, pickup restrictions and strict proofs against raw events. Simply disabling projection leaves the forward error.

### F2 · P0 confirmed · through passengers told to alight

`recommendations.extract_shared_intervals_and_events` and `validation.derive_sharing/replay_plan` infer changes of rider sets within a trip. They cannot distinguish a continuation onto another trip from getting off. In `contracts.py linked` both ride t O 100–X 500, b finishes, a stays via a named link to u X 510–D 900. The accepted handover tells **both** to alight. It should tell b to leave and a to remain aboard. Replacing the event vehicle by `fake` still passes. Set comparison also discards multiplicity. The [GTFS specification](https://gtfs.org/documentation/schedule/reference/#transferstxt) distinguishes an in-seat transfer from a normal change.

Derive each person's actions from actual predecessor and successor calls, including division, joining portions and a rider already aboard. Generate prose from checked structured actions. Independently check event identities, roles and multiplicity. Test same-stop repeated calls, stay versus reboard, no-drop, and both linked riders continuing. Keep movement identity unchanged. Wrong instructions undermine alerts, fares and perceived safety even if every movement is physically legal.

### F3 · P0 product gap and confirmed validation defect · strict companion scope

`routing/collective._validate_request/_satisfies_constraint` and `validation.replay_plan` implement a total shared-seconds threshold plus the escorted member's final movement. In `contracts.py escort`, b leaves at X and walks 600 s while a stays on to D. The result is ok. The last-movement predicate is satisfied, delivery is not. `compare.py` counts one weakly feasible assignment and zero under its explicit delivery rule. In `unknown mode` a misspelled mode silently becomes ordinary sharing at runtime. A Literal annotation does not validate a request.

Reject unknown modes, invalid times, duplicate members and ill-defined thresholds. Preserve the existing weaker relation under an explicit name. Represent the agreed delivery point and onward permission, require the escort's actual presence through it, or return unsupported. Check the same contract in replay, including the last walk. Test overlapping locks, staggered readiness, disjoint fragments, through riders and returning escorts. The existing global revisit filter can also reject a justified return. Neither that filter nor a small detour default constitutes proof of conflict. GRP-09–13 and OPT-07 require an executable accepted journey for each member.

### F4 · P1 confirmed · useful continuous sharing disappears when somebody joins

`models.CollectivePlan.longest_continuous_shared_sec` takes the largest fixed-membership interval. `recommendations.is_useful_shared_plan` and the no-result explanation use that as a continuity test. In `third joins`, a and b ride O 100–X 300–D 500. c joins at X. Replay accepts 1,000 accompanied person-seconds, but longest returns 200 and the planner claims no five-minute ride. The same pair actually rides 400 s without interruption.

Retain the intervals for presentation. Derive uninterrupted co-riding per pair across membership changes and eligible stay-aboard links for the usefulness test. Test a continuous pair, a relay with no continuous pair, gaps, repeated stops and through links. Recompute category eligibility, dominance and fallback text together. This says nothing about whether five minutes is the right threshold.

### F5 · P1 confirmed · accelerated Pareto filter disagrees with its reference

`recommendations._plan_dominates/_non_dominated` assumes a strict partial order. For equal remaining metrics use A, B, C with changes 0, 1, 1, fares 100, 200, unknown and signatures z, a, b. A beats B on fare. B beats C by signature. A fails to beat C because strict improvement omits changes, full-party time and known versus unknown. Pairwise gives A, incremental gives A and C under all six input permutations in `contracts.py`. This is an isolated metric counterexample. No benchmark winner loss is attributed to it.

Make each component's partial order explicit, including missingness, and reserve tie breaking for equal vectors. Decide separately which equal-vector itineraries are useful. Exhaust small metric alphabets for transitivity and permutation invariance, then compare against direct all-pairs and real plans. A changed frontier affects pessimistic fare imputation and fallback as well as category choice.

### F6 · P1 confirmed · approximate prices still decide which options are available

`models.decision_fare` correctly protects final pricing decisions. `routing/collective._plan_collective_journey` sorts and reserves cheap menu entries and selects cheapest_each by raw amount. `_combine_layers_dp` uses raw amounts with a 100,000p sentinel. In `contracts.py proxy` two otherwise unshared options arrive at 100 and 120. Swap rule estimates 1p and 999p. Both decision fares remain unknown yet Balanced's proxy switches from 100 to 120. No consumer price accuracy follows from this kernel test.

Propagate eligibility through admission, grouping, DP and fallback. Keep unpriced feasibility candidates in their own comparison class and prevent unknowns winning Cheapest. Replay tests must vary approximations while holding routes fixed. `exact.earliest_tie_alternatives` samples latest starts plus the other searches' ties. “Cheapest tied earliest found” remains a qualified comparison. A tied unpriced witness anywhere in the eligible comparator pool must block claimed savings. Test that widening candidate discovery cannot manufacture a saving by dropping a tie.

### F7 · P1 confirmed · replay coverage is narrower than the comparison contract

`validation.check_comparison` checks clocks, shared time, connections and key amounts but trusts several fields. `contracts.py` changes alone_moving_sec to 999999, the tie list to (999999,) and fare_basis to invented on a returned plan. Replay still succeeds. Fare amounts are compared to attached objects rather than independently priced. The first gate intentionally permits a plan awaiting its comparison.

Give the final gate explicit access to immutable comparator evidence, require a complete comparison there and independently derive all presented values or mark them unavailable. Mutate fields singly, remove the whole comparison, substitute a different traveller and vary baseline membership. Preserve the inexpensive first pass and request-local replay cache. This affects explanation trust and any subsequent mobile serialisation.

### F8 · P1 measured · candidate loss before ranking

See the [causal analysis below](#g21-and-the-missing-alternatives). `exact.journeys_via_trip` compresses tied exits, `collective._plan_collective_journey` rejects revisits after four scalar DP winners have consumed their slots. The old journey should remain attainable. The current output is slower with less sharing. Move admissibility before lossy steps, retain complementary exits and recover alternatives per category. Regression must cover all traced frontiers, strict variants and new networks. Changing only final weights cannot retrieve a missing plan.

### F9 · P1 confirmed · budgets are cooperative and sometimes unchecked

`routing/budget.Budget.stage/finish`, `collective._plan_collective_journey` and exact scans. The warm `service.py` 1 ms probes on G02, G17 and G20 stopped at 263, 164 and 283 ms. A member bounds/ties/classes pass can run between checks. A lock product may inspect 200,000 combinations per component without a tick. Second-pass comparison and ranking lack a final deadline check. stage changes the label before checking, so the recorded stop may name the next stage. No specific late successful request is inferred from those timeout probes.

Define allowable cooperative overrun, poll inside expensive loops and before publishing, time lock expansion separately and test with an injected monotonic clock and cancellation in every stage. Preserve `search_incomplete` and never turn cancellation into a negative proof. The service also needs a queue deadline and memory guard.

### F10 · P2 bounded search and identity risks

* `collective._plan_collective_journey` deduplicates DP winners by trip and boarding sequence alone. Two solutions boarding t at 1 and leaving at 2 versus 3 with different terminal walks collide. The later result is skipped before full deduplication. This is a code-level collision, with frequency unmeasured. Compare end calls, transfers, access, egress, link semantics and arrival before merging. Exercise equal clocks but unequal walking, fares or reliability throughout `_unique`, menu merge and `_merge_identical_plans`. Avoid exploding duplicates by tracking outcome and action equivalence separately.
* `split_tree.SplitTreeSolver.solve` reconstructs a first solo suffix and can ban a member and split position across histories, retrying up to six iterations. Two prefixes reaching X via Y or Z with an earliest suffix via Y make the risk concrete. Only the first conflicts, and a second suffix may also work. G27 measured nine bans and four iterations. A specific missed G27 plan is unproven. Include the conflicting history in the rejection or try a legal replacement. Qualify exactness even when search returns ok. Differential tests need multiple prefixes, alternate solo exits and cache invalidation.
* `collective._start_states` checks the next arrival upper bound alone. `contracts.py future` names call 3 at time 0 before the trip even starts and gets search_error. An inconsistent schedule-only onboard claim should be rejected before search. Define the allowable dwell/segment interval, test its endpoints, and reserve live overrides for a versioned observation. The runs branch also bypasses the label search's `max_changes` parameter. Document it as a search knob or enforce any promised hard cap in all paths. Verify with a two-ride-only route and zero cap.

## G21 and the missing alternatives

The reported 59 and 45 are **accompanied person-minutes**. They are not elapsed time spent by all six together. Compare rides by traveller, trip and both sequences, with timings as specified in Experiment 16. `auto` here means the final code's label-menu control. I also ran G21 directly against an isolated src export of `3aab9ee`. Raw records, menus, combined, valid, frontier and category projections all matched `auto` exactly. Recorded winners matched the corrected baseline for all categories on G19, 21, 22 and 30.

| Stage, old label menus → runs | G19 | G21 | G22 | G30 |
|---|---|---|---|---|
| Raw distinct journeys | 689 / 16 / 57 | 15960 / 26 / 150 | 7938 / 46 / 141 | 5118 / 8 / 58 |
| Retained menus | 45 / 10 / 51 | 127 / 12 / 113 | 145 / 21 / 170 | 28 / 4 / 27 |
| Combined before revisit check | 6136 / 21 / 8358 | 4 / 3 / 3 | 4 / 3 / 4 | 249 / 4 / 235 |
| Valid | 6136 / 20 / 2164 | 4 / 3 / 1 | 4 / 3 / 2 | 249 / 4 / 57 |
| Returned frontier | 173 / 3 / 56 | 4 / 3 / 1 | 4 / 3 / 2 | 1 / 3 / 6 |

Cells give old only / intersection / new only. These are full observed sets at each stage, including non-winners. They are not the Cartesian product frontier of every physically possible journey. `evidence.py` writes the actual differences locally. Projection to ride signatures can hide distinct walks.

1. **Generation.** The old Balanced A and F share DLR 560-T0 calls 6–9 then Jubilee 153-T6 from call 3. A leaves at 6 for W40274 9–11. F stays to 8. All three A anchors rank inside 18. The profile correctly predicts arrival 71880 from Jubilee exits 4, 5, 6 and 7. `journeys_via_trip` keeps the latest tied exit 7 and longest 11. Exit 7 goes to Bermondsey and doubles back on Jubilee 899-T6 to Canada Water. The DLR's latest tied exit is Shadwell 15. W40274 can be boarded as early as 5. None reconstruct A's useful intermediate exit. A's old journey is absent **before** cap, pricing and combination. The runs branch does no label dominance here.
2. **Other members.** B, D, E and F's old choices survive. C's old W21024 → 244 → 161 is missing but W21024 → 291 → 161 still reaches 72120. Both A and C had unpriced old journeys. Earliest arrival was preserved. The displayed C delay is a separate effect.
3. **Combination.** 19 × 18 × 25 × 26 × 19 × 18 gives 76,026,600 assignments before compression. Every proxy truncates. Fastest emits 3,900 accompanied seconds at zero delay with A's revisit. Maximum emits 9,864 with D and F revisiting. Both are thrown away. Balanced and Cheapest proxies coincide on 6,840 with several delays. Of the six distinct pre-filter plans, four survive. Final Balanced and Fastest choose the 2,700-second fare-class alternative, C on 473/129/132 at 72300, 185p. The same alternative was available under label menus. Fare-class scoring can bias supply, but the observed +180 comes from which whole plans remain. There is no evidence that beam truncation alone caused it.
4. **Controlled interventions.** Append A, C or both old journeys before combination. All six pre-filter signatures and all four frontier signatures stay unchanged. A same-origin peer-prefix splice through intermediate calls with a replayed equal-arrival suffix adds 27 options including A and also fails alone. Supply the complete old plan before the normal gate instead and it passes, enters a five-plan frontier and wins at 59/+0. This isolates downstream ranking.
5. **General recovery.** Apply precisely the existing baseline-conditioned revisit test to menus first. Removing 18 options yields six frontier points including all four previous ones, 60/+0 via 304 and W20552. Also splice peer prefixes and get 61/+0, including A's original exit and C joining 304. Neither experiment recovers Cheapest. The old Cheapest menu members have decision-grade amounts 405, 495, 185, 405, 515 and 405 pence in A to F order. Only A's exact ride sequence is in the runs menu. The other five are absent even before the cap. Do not substitute an improved scalar for preserving an individually attractive alternative. An explicit witness lane and decision-grade fare diversity are still needed.

**Independent checks elsewhere.** In G19 the old Maximum B's Central 167-T6 7–11 → District 918-T0 27–37 is absent even in raw anchored candidates despite both anchors. Maximum falls from 81 to 76 minutes while summed delay rises from 28 to 40. G30 loses both old Northern 1564-T6 → 1423-T6 continuations despite selecting both anchors. Maximum falls 72 → 60 with less delay. Both use small products, so DP is unnecessary for this loss. G19 drops 6,195 and G30 drops 178 whole plans for revisits.

Early filtering on G22, G23 and G24 removes 32, 69 and 135 menu options and adds 2, 2 and 1 frontier points respectively without losing previous points in these runs. G23 Maximum rises 13,808 → 18,106 seconds and G24 13,928 → 18,282 with higher delay. Adding peer prefixes on G24 lifts Balanced 188 → 190 minutes at zero delay. Its previous 188-minute witness leaves the frontier, so even this expansion is not monotone in returned plans. On G22 it adds 158 options for no Balanced gain. Use targeted exposure and measure the extra cost. G21, G27, G28 and G30 remain held-out registry entries. After diagnosis these particular observations are regression evidence only.

## What to retain

The earlier access-walk repair, single-transfer restrictions, fragile comparison checks and generated-input safeguards have meaningful regression coverage. The two older Engineering 2.1 cases remain covered in `test_verification_findings.py`. The equal-clock failure is a different cause. The pinned v11 snapshot and policy hashes support repeatability. `ingestion/txc.py`, `gtfs.py`, `zones.py` and `interchange_survey.py` distinguish calendar and source problems from valid service. A skipped observation or an estimated walk still needs an exposed coverage consequence.

On this graph I counted 178,392 uncertain street estimates, 59,516 uncertain rail/street estimates, 6,312 published transfer edges and just 109 estimated planner-model edges. Recorded exceptions include 3,097 out-of-graph linked-trip references, 4,475 transfer endpoints outside the graph and 28 date exclusions. These are audit counts, not counts of broken passenger journeys. Preserve source precedence, date filtering and the distinction between a model allowance and an observation. Continue to report bounded timetable windows, unknown prices and missing live evidence explicitly.

The packed occupancy DP, reachable-only profiles and projected station history all have defensible restricted invariants. Keep the reference solvers. The decisive next step is to validate the whole pipeline against action-level witnesses, including the plans it loses. [Research and proof conditions](../research/14-collective-refinement.md) and the [work packages](09-engineering-4-5-plan.md) explain how.
