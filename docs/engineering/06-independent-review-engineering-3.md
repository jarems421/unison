# Independent review of Engineering 3

19 December 2026 · [Unison at 9ef01b3](../../README.md) · [Engineering 3 report](05-credible-inputs.md) · [Roadmap](../../ROADMAP.md) · [Reproduction scripts](../../experiments/13_engineering_3_review/)

**Decision — conditional go.** Start instrumentation, tiny oracles and performance experiments now. Close the correctness issues below before using this revision as the reference for Engineering 4 search changes. Treat the London results as exploratory until the run records and comparison policies are reconciled. I would keep the event graph, individual profiles, split tree and replay. The most important counterexample is a pair who **can** ride together for 400 seconds but are told that no movement can carry them together.

The product test comes from [founder discovery](../product-discovery/01-product-direction.md). Can a party choose a useful journey together, understand each member's cost and still execute the joins and splits? A fast separate itinerary, an internally consistent path and a passenger-feasible recommendation answer different parts of that question.

## Scope and method

I reviewed the current product and architecture documents, research bank including [Engineering 3 sources](../research/12-engineering-3-sources.md), [first independent review](02-independent-review.md), [Engineering 2](03-journey-integrity.md), [2.1 closure](04-integrity-closure.md), earlier probes, the changes since fa37a6a and the stored experiments. The subsequent review findings were available through the closure records, fixtures and fix commit 69fca6a. I did not have separate original transcripts for all reviews. Local HEAD and main both resolved to 9ef01b3.

* The normal offline suite ran 101 tests in 7.05 s on Python 3.13.15, with the documented Example A expected failure. All seven verification tests passed separately. I inspected the 30 mutation definitions and results without repeating the full mutation run.
* I compared local v7 and v10 snapshots, independently read selected XML and converted GTFS records, inspected cached FareTo responses, recounted saved rows, sampled G25 for 20 seconds and profiled a small controlled case. No new London sweep, live API queries for routing, production changes or benchmark edits. Evidence below distinguishes scheduled service, external model agreement and observed passenger experience.
* [checks.py](../../experiments/13_engineering_3_review/checks.py) is a review instrument outside the normal suite. One positive control passes and ten assertions fail on this revision. They include policy and coverage discrepancies as well as correctness defects. A failing assertion describes an expectation to investigate, not a prescribed implementation. [recount.py](../../experiments/13_engineering_3_review/recount.py) needs only committed results. The optional snapshot probes use **trusted local** pickle files.

From the repository root in PowerShell run

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
python -m unittest discover -s tests -p test_verification_findings.py -v
$review = "experiments/13_engineering_3_review"
python "$review/checks.py"
python "$review/recount.py"
python "$review/profile_menu.py"
# Optional, with original local inputs and processed snapshots
python "$review/local_inputs.py"
python "$review/sample_g25.py"
```

The last command builds the in-memory index once and stops the standalone process after a 20 s planning sample. The inputs probe checks v10 key `e004c47f72ad7b9d`, optionally compares v7 `c0a1efe099e96d6e` and reads the I059 quote if present. Feed URLs can change. A fresh download cannot be presumed to reproduce this evening.

## 1. Correctness to close before Engineering 4

### R1 · A strict companion requirement can be falsely declared impossible

**The original onboard arithmetic is fixed.** Both travellers on the same trip at 300 with the next arrival at 350 have 50 s remaining. The 50 s requirement succeeds, 120 s gets the right upper bound, and a loose bound stays inconclusive. Summing non-negative future movements common to everyone's viable sets is a valid upper bound **if those sets contain every permitted journey**. Infeasible combinations can inflate it harmlessly. Omissions can invalidate the proof.

**New witness** in `test_onboard_join_has_witness`, all times in seconds.

| Person | Request at 50 | Feasible plan |
|---|---|---|
| A | At O. Solo O–D arrives 500 | Walk O–Y for 100 s. Board at 150 and reach D at 550 |
| B | Aboard P–Y–D, approaching Y | Continue through Y to D at 550 |

A and B need 300 s together. Unrestricted `find_individual_journeys` generates A's access walk and ride. With B's baseline, `replay_plan` accepts both deadlines, the lock and 800 accompanied person-seconds. The planner returns `constraint_conflict_proven`. Its exhaustive oracle returns only arrival 500 for A.

[Menu seeding](../../src/unison/routing/individual.py#L388) expands an outgoing change at an origin. [Exact seeding](../../src/unison/routing/exact.py#L319) and the [oracle](../../src/unison/routing/oracle.py) start from the listed ready stops. [Bounds](../../src/unison/routing/exact.py#L671) remove the joining ride before menu expansion and [the proof](../../src/unison/routing/collective.py#L207) trusts the same incomplete set. This also affects off-vehicle pairs. The post-request clipping fix itself did not cause the mismatch.

**Exit test.** Specify the admissible access, intermediate walking and egress sequences once. The product could expand legal access explicitly, or require a complete origin set and reject out-of-contract access consistently. Keep station controls distinct from street paths. Until completeness holds, return an inconclusive search outcome for affected shapes. Test that every independent witness's movements survive viability and that no proven conflict has a feasible witness. Include the same case with B waiting at Y, a prohibition, an access penalty and a one-second miss.

### R2 · Replay can still lose a published minimum

**The original walk overlap is fixed.** The 600–820 leg can no longer board at 790. An end at 780 gives ten seconds spare. A 200 s walk with a 60 s rule also delays boarding in the search. The common [boarding threshold](../../src/unison/models.py#L108) is a sound improvement.

**Adjacent failure.** In `test_minimum_cannot_be_reset`, alight X at 600, walk to Y by 660, published X–Y minimum 180. Boarding Y at 690 is rejected. Insert an estimated Y–Y transfer from 660 to 680 and the same boarding passes with “10 s spare”, 90 seconds early. [Replay](../../src/unison/validation.py#L200) overwrites readiness with the last edge and uses the preceding physical end as the next start constraint. This is an accepted malformed journey. I found no evidence that a London winner emitted it.

Either reject unsupported chains, or track physical arrival separately and enforce the original alight-to-board rule at the actual next boarding. A walk to a final destination need not consume a boarding buffer. Cover self edges, two-hop bypasses, prohibitions and valid final walks. The [GTFS schedule reference](https://gtfs.org/documentation/schedule/reference/#transferstxt) defines the minimum between arrival and departure and allows a buffer beyond walking time.

### R3 · A fragile change can disappear from an otherwise valid comparison

`test_fragility_is_replayed` clears only `fragile` and `fragile_connections` on a real planner result with zero spare seconds. [replay_plan](../../src/unison/validation.py#L325) still accepts it. It checks raw connections but never re-derives the warning from them, contrary to the 2.1 report. It also loops over supplied comparison entries, so a missing person can escape checking. Walking, waiting, changes, tightest margin, tie evidence and cheaper alternatives receive less scrutiny than the report implies. Ride atoms are checked for stops and clocks, while displayed line and mode are not independently reconciled with the trip.

Keep the first feasibility pass capable of accepting an unannotated plan. Require complete, independently checked member summaries at the final display gate, or generate the warnings directly from immutable replay facts. Add removal, wrong-margin and wrong-person mutations. Keep prices and preference judgements explicitly outside the timetable proof. This issue concerns assurance, not evidence of an actual suppressed London warning.

### R4 · Generated inputs can silently change or invent service

| Finding | Evidence | Acceptance criterion |
|---|---|---|
| Unknown school calendar runs anyway | [txc.py](../../src/unison/ingestion/txc.py#L142) counts an unresolved reference and continues to the weekday check. The existing test explicitly expects minute 30 on both dates. The independent fixture retains trip `bad`. | Quarantine unresolved applicability or expose an unsupported slice. Test both operation polarities, mixed references and all-rejected files. Keep counts even when a document contributes no trips. No unknown school reference was reported on this snapshot. |
| A refresh can erase all previously added zones | [zones.py](../../src/unison/ingestion/zones.py#L99) loads a graph that already applied its output, asks only for remaining gaps and overwrites the table. On v10 the 153 next targets intersect **zero** of the 128 populated codes. I computed the targets without performing the overwrite. | Derive the refresh universe independently of the previous enrichment, distinguish failed batches from genuine exclusions, validate coverage and publish atomically. Repeating a refresh against identical responses should preserve effective content. |
| An inferred bound creates a connection | [london.py](../../src/unison/ingestion/london.py#L352) accepts `cur is None`. The probe creates a 119 s X–Y path without coordinates, hub, connecting edge or stated walk. This violates the documented shorten-only policy. | Require independently established connectivity. Retain unmatched evidence for investigation. Confirm published minima and prohibitions still win. Count effective changes alongside observations. |

For fresh builds, [data/sources.txt](../../data/sources.txt) mentions the zone generator and omits the interchange generator. Both inputs are optional at build time. A successful build alone cannot certify Engineering 3 coverage. Date-check the survey, expose degraded source status and test two consecutive builds. Cache identities should include query semantics and source vintage. Separate timestamps of generation from content identity.

### R5 · Price evidence leaks into decisions beyond its support

[fares.py](../../src/unison/fares.py#L110) retains a 510/590p mixed zones 1–2 cell based on one corridor. The detailed report mentions the exception. The summary and experiment's general assurance that mixed fares stay unknown do not hold. **I037** predicts 510p against a 310p default. This is the only priced held-out mixed case. The actual G02 B and G24 J Balanced signatures both contain National Rail and Underground and report 510p and a zero delta. Those are examples of exposure, not evidence either passenger would pay a different amount.

**I059 is a missed error with direct evidence.** Colindale to Marylebone, Friday request 17:23, reported first departure 17:26. Unison prices 480p. In the local adult FareTo default, the peak key is `"Peak "` with a trailing space and the description limits it to 06:30–09:30. Off-peak is 360p. The [stored planner result](../../experiments/09_tfl_comparator/results/comparison_calibrated.json) gives 360p on the same line sequence. [Experiment 10](../../experiments/10_fare_evidence/run.py#L79) discards the spaced key and shares the engine's weekday classifier, so the row is `no_reference`. Trimming alone would wrongly confirm 480p. TfL documents the [evening inbound exception and special cases](https://foi.tfl.gov.uk/FOI-1000-2526/Book%201%20Fares%20and%20Tickets%20-%20FOI%20Request%20-%20March%202025__Redacted.pdf#page=6) and [route and direction dependence](https://tfl.gov.uk/fares/find-fares/single-fare-finder).

**Boundary zones.** The synthetic (2 or 3) → 3 trip spans only zone 3 under the engine's stated minimum-span objective. [The implementation](../../src/unison/fares.py#L240) chooses 2–3 and 230p instead of its own zone-3 value of 220p. This is an internal model counterexample. It does not establish a real pair's fare. I007 through Stratford is 70p high and merits a route and boundary audit.

**Containment before using fare regret or ranking as a reference.** Withhold unsupported point estimates and savings, or represent them as conditional and prevent them deciding a definite price winner. A numeric `rule_estimated` amount currently enters dominance, Cheapest and Balanced. A 200p error can move the provisional score by 30 points. [Balanced](../../src/unison/recommendations.py#L226) can still reward a saving against a priced practical baseline when a tied unpriced alternative makes the displayed saving unavailable. A missing baseline eliminates that person's price term. The largest known candidate price is no guaranteed upper bound. Align the price evidence admitted to ranking with the evidence shown. Keep weights unchanged. Pin I037, I059, boundary pairs, unpriced ties and alternative tap histories before expanding tariff coverage.

## 2. What the London evidence establishes

### Supply and endpoint identity

The calendar change is substantive. Comparing trusted v7 and v10 snapshots found 39,472 → 37,818 buses, no additions and **all 1,654 removed IDs carrying the holiday-only tag** in 20 source documents. The graph's 9,247 exclusion counter runs before weekday and time-window filtering and serves a different purpose. For H12 trip `VJ_61-H12-_-y05-60557-130-MFSc`, I independently summed all 41 XML timing links and checked each downstream stop and clock. The school holiday starts 21 December. The 18 December trip reaches call 19 at 21:35:57. All 287 platforms lacking a populated parent's hub acquired one. All 53 retained rail links matched the named stop pairs in the converted GB archive. These are good reasons to retain the changes.

* [09b](../../experiments/09_tfl_comparator/verify_legs.py) matches departure minute ±1 at a line and stop, pooling schedules by name. It supports 114/126 bus boardings, leaving 12 unmatched. It does not prove direction, downstream calls, pickup, actual running or a feasible onward connection. The JSON also records nine Underground and three DLR matches despite the broader exclusion in the prose. I123 supports an earlier scheduled H12. It cannot attribute most earlier journeys to TfL skipping service.
* Route 119 is still ambiguous. The log rejects file 61833 with 75 trips, only four identical to the narrower retained schedule. This is not proof the other 71 should run. Examine validity, directions and timetable notices before changing supersession. [TXC end-of-trip construction](../../src/unison/ingestion/txc.py#L417) also forces final set-down and silently skips unresolved patterns earlier in the parser. Test an explicitly restricted final call, referenced patterns, overrides and dated special service using [DfT examples](https://naptan.dft.gov.uk/transxchange/schema/2.4/examples/linear/index.htm). The snapshot contains 5,866 zero-duration bus, 34 DLR and 16 Underground movements. Check timing precision and equal-clock ordering before relying on strict positive duration or changing scan order.
* The GB conversion is the checked source. It cannot establish completeness of the underlying rail timetable. The v10 exceptions include 3,097 links with absent trips and 4,475 transfer stops outside the graph. Audit the in-scope subset before interpreting these as losses. The [GTFS exporter](../../src/unison/ingestion/gtfs.py#L489) still substitutes London coordinates, keeps only the first boundary zone, omits prohibitions and emits `min_seconds` even when walking takes longer. Preserve the separate walk, boarding and named-link semantics in a loss report. Reject incompatible comparisons. A same-input MOTIS check on a matched slice would test implementation agreement while raw checks test ingestion. The roadmap's independent-engine gate remains open.
* The [comparator](../../experiments/09_tfl_comparator/run.py#L145) grants free access to all stops within 200 m under “complex”, including unrelated stops. Point queries use 800 m around the first coordinate. Actual CLI origins use resolved stops at zero and destinations use a catchment. [CLI line 198](../../src/unison/cli.py#L198) selects the old walk formula, policy `cd53facf` at defaults. Experiment 12 uses `3b7a22a9`. A 200 m street walk costs 208 vs 216 s. Reconcile or name these policies explicitly before taking new reference timings. Require identical request semantics, input hashes, policy and tariff versions on reruns. The public graph version also collapses distinct line selections to “restricted” and window bounds to minutes, even though the snapshot key is more specific.

Among 102 held-out point requests one TfL 404 leaves 101 paired. Agreement goes 51 → 49 → 46 → 42. From baseline to final, nine agreements are lost and only **three** are +1 → +2 minutes. I077 and I082 move from zero to −8 and −9 at the hub/calendar step. I049 moves +1 → +6 with walking. The report's narrower observation about small shifts during the walking step should not explain the whole decline. Preserve route, first divergence, endpoint and transfer witnesses before assigning causes.

### Walking and interchange evidence

[Experiment 11](../../experiments/11_walking_interchange/README.md) provides useful local geometry. A fitted straight-line formula is still a prediction. The underlying graph treats ways as symmetric, snaps to nodes and lacks explicit internal paths, barrier handling and crossing delays. Thirty of 960 pairs lack an in-window path. Clipping, snapping and mapping gaps are alternatives to a physical barrier. The shortest-path routine checks destination before cutoff, so even the cutoff needs a boundary test.

| Matched pairs | Old below 75% of OSM length | New below 75% | Old above 125% | New above 125% |
|---|---:|---:|---:|---:|
| Random tiles, 697 | 118 | 74 | 21 | 75 |
| River tiles, 233 | 27 | 20 | 3 | 14 |

These counts use the **stored rounded distances** and strict inequalities. The report gives 75 instead of 74 in one cell. The river result trades seven fewer severe underestimates for eleven more severe overestimates. A missed last train can matter more than a conservative wait, so choose the loss criterion in advance. Evaluate misses, excluded useful splits and worst-member delay by distance, rail ends and tile. Resample whole tiles for uncertainty. The random centres come from benchmark endpoints across splits. That is independent of planner outcomes but weak geographic separation. A 150 m zero-access radius for any rail stop also creates a sharp boundary. At 151 m a single rail end costs 349 s under the calibrated rule. Test entrances and off-station points on both sides.

**Interchanges.** The 12 stated walks and 129 upper bounds are input keys. I found 109 effective platform edges carrying 10 distinct walk notes and 14 bound notes. A non-binding bound need not change an edge. Of those 109, 36 touch a platform serving multiple lines. At Barking the c2c → District bound of 239 s on 9100BARKING5 → 9400ZZLUBKG3 applies to Hammersmith & City too. The [survey](../../src/unison/ingestion/interchange_survey.py) takes the first route option, then wiring expands across matching platforms and stores only a stop pair. Different directions or lines can therefore inherit a gap they never demonstrated. Keep the direction and line evidence attached, or explicitly validate the wider physical equivalence. Reject reversed times instead of wrapping a negative gap via `.seconds`.

Of 622 benchmark changes, 293 are unmapped. The reported consistency improvement is **272 → 284 of 329**. [The scorer](../../experiments/11_walking_interchange/interchanges.py) uses the least time across resolved pairs, even a 60 s self change. For 27 of the 284 “consistent” changes the maximum exceeds the accepted gap plus rounding allowance. I004 has 60–180 s against 179 s. These are ambiguous, not necessarily wrong. Report verified platform matches, all-plausible, some-plausible and unmapped separately. The survey is separate from the requests but both use TfL's model. Agreement cannot calibrate passengers' walking speed.

### Fare validation

| Held-out rows from [Experiment 10](../../experiments/10_fare_evidence/README.md) | Matches | Mismatches | Engine unknown | No usable comparator |
|---|---:|---:|---:|---:|
| Before | 11 | 9 | 28 | 2 |
| After | 21 | 6 | 21 | 2 |

The missing two are I030 and I059. Both have numeric engine prices. I062 has the same reporting gap on dev. The after run's 21/27 matching comparable numeric estimates are encouraging, yet 4/6 comparable National Rail estimates differ and mixed is 0/1. These are conditional matches to heuristically selected quotes. The route matcher accepts any substring of any named via point, even for conjunctive descriptions. I075 chooses 540p where default and engine are 330p. The comparison selects rail-only baselines with station endpoints, excluding most bus, Hopper and group decisions. The after graph is `in:7ee545c3 ... pol:9cf5fe6c`, distinct from the group graph. Do not transfer its error rate to party savings.

Keep post-pricing for now. Resolve the actual touched stations, ordered via points, date, direction, payment eligibility, gate exits and relevant tap interval for a shortlist **and all competing solo ties before ranking**. Reprice each continuing rider independently of subgroup boundaries. Compare price-error signs and reversals of savings, including S1 and S4. Validate exceptions, caps, pink readers, Railcards, Hopper boundaries and out-of-station changes with dated evidence. Neither two agreeing quotes nor a missing response establish an entire tariff cell. If shortlist price regret remains material, [Euler, Lindner and Borndörfer](https://arxiv.org/abs/2204.01326) give a fare-state approach with relaxed dominance. Its state growth and evidence requirements make it a later option.

## 3. Engineering 4 work and evidence gates

### A. Preserve useful, executable alternatives

**Every one of the 18 Balanced winners has a fragile change.** Of 77 member rows, 54 are fragile under the existing threshold, 26 have an unknown price and 31 withhold a saving (40.3%, including cases where a delta is inapplicable). These are group-member rows, not independent passengers or missed-connection probabilities. The alert has little power to distinguish the options at party level.

`test_transfer_margin_stable_under_trip_renaming` uses a locked pair sharing a 400 s trunk. B alights. A has two equal-arrival, equal-fare continuations after identical 180 s estimated changes. One has no spare time, the other 180 s. Swapping the two opaque trip IDs alone flips Balanced between them. [Dominance and tie handling](../../src/unison/recommendations.py#L131) can discard one by iteration order. The generic uncertain bit omits estimated changes. Preserve meaningful differences in per-person margin, partner, continuity, walking and transfer burden through suffix generation and pruning. Where other burdens are equal, prefer a robust connection or expose the choice. A longer wait may itself have value or cost. Test identifier and member permutations before changing weights.

Recounting [Experiment 12](../../experiments/12_group_benchmark/README.md) by comparable category signatures gives

| Shift | Balanced | Fastest | Maximum time together | Cheapest | Other outcomes |
|---|---:|---:|---:|---:|---|
| +60 s | 8/15 | 7/15 | 9/15 | 4/12 | Two existing timeouts |
| −60 s | 5/11 | 5/11 | 7/11 | 2/7 | G01, G17, G18 become worthwhile. Four additional timeouts |

[compare.py](../../experiments/12_group_benchmark/compare.py) includes added and removed categories in the numerator but only common categories in the denominator, yielding “12 of 11” in JSON. The human Balanced count is correct. The runner **replans and replays each variant's own winners**. It does not demonstrate survival of the original choices. Trip signatures also omit walking and margins. Same-platform buffers and ordinary street walks stay fixed. Three slow groups were omitted.

Record both outcomes on each perturbation. First keep the chosen rides fixed, reconstruct the perturbed walks and buffers, then replay against the new independent baselines, deadlines and locks. Next reoptimise and measure lost shared intervals, changed instructions, worst-member delay, price changes and fallback. Separate infeasible plans, feasible alternatives, cosmetic ties, missing tests and timeouts. Perturb competing paths one station at a time and correlate slow walking across a party. Prioritise transfers that strand a locked subgroup or leave a long wait. [Eltved, Petersen and Lemaitre](https://journals.aau.dk/index.php/td/article/view/6933) show how transfer observations support distributions. Start with scenarios until local passenger observations justify probabilities.

### B. Make performance measurements comparable

* The calibrated file contains 28 completions with median 45.87 s and two timeouts. **Six successful rows exceed the advertised 180 s cap**, including G10 at 1,201.53 s. Three plus and one minus rows also exceed it. [The resume path](../../experiments/12_group_benchmark/run.py#L125) loads by filename and skips completed IDs without matching graph, revision, policy, registry or budget, then rewrites global metadata. This permits mixed runs. It does not prove the history of an individual row. The saved timings show serious latency risk but cannot estimate a common-budget percentile or an SLA.
* Use immutable per-attempt records, content-checked resumes and explicit cold/warm phases. Include graph loading, index creation, lazy compilation, search, replay, ranking, wall time, CPU, peak memory and termination stage. Report completion by budget alongside conditional percentiles and censored attempts. Enforce cancellation within the planner as well as at the worker boundary. Never present a timed-out search as “nothing worthwhile”.
* On the local Ryzen 5 5600, [sample_g25.py](../../experiments/13_engineering_3_review/sample_g25.py) found 46 origin stops each and 58/46/49 destination stops. Of 374 Python stack observations over the first 20 s after index construction, 161 were in menu search, 138 in traveller bounds including lazy setup, 24 in earliest ties, 22 in direct forward scans, 13 in fewest rides, 12 in fare masks and four in the outer planner. This is a scheduler-dependent prefix, **not** a profile of the entire timeout. No conclusion about later tree dominance follows.
* In [profile_menu.py](../../experiments/13_engineering_3_review/profile_menu.py), 24 trips and a strict pair yield 576 combinations and 24 replay candidates at each destination width. For 1/10/50 equivalent terminal walks, single unprofiled calls took about 12/21/65 ms. At width 50 the profiled run made 4,900 ready pushes and 9,604 walking-total calls. Four menu calls consumed 0.111 of 0.141 cumulative seconds. This isolates materialisation before deduplication. It does not explain every slow group. The additional 25-tied-trip probe produces **625** combinations despite coverage saying at most 24 journeys each. [The union](../../src/unison/routing/collective.py#L592) retains all earliest ties. Report the actual bound and preserve unpriced ties even if display diversity is capped.

**Experiments in priority order.** Instrument counts of joins attempted, surviving labels, transfer relaxations, complete paths built, forced-run rescans, tree bans, dominance comparisons and replay rejections. Try factoring equivalent terminal walks with witness back-pointers, shared scans for common access, caching full-feasibility bounds under exact keys and indexing viable runs directly. A forced run is currently checked at completion after prefix pruning. Test an explicit “required run reached” state or join feasible prefixes to suffixes indexed by dated call. For trees compare compact visited sets and history-aware suffixes against the current conservative bans. Profile the quadratic final frontier separately. Preserve replay after every optimisation. Native arrays or kernels are reasonable if measured residual work justifies them.

[Connection Scan](https://arxiv.org/abs/1703.05997) supports the individual earliest and profile design and offers a later model for uncertain arrivals. [ULTRA](https://arxiv.org/abs/1906.04832) offers precomputed pedestrian shortcuts for arrival and trip-count objectives. Compare local directed street searches with precomputation on dense corridors. Neither individual guarantee by itself preserves an individually dominated trunk essential to companions. Keep the collective search and its own proof obligations.

### C. Strengthen independent validation before adding shapes

The repository's mutation checks, deterministic fixtures and replay are valuable. The 30 targeted kills show sensitivity to those edits. Their runner counts any suite failure, including an exception, so inspect the failing assertion. [Exact tests](../../tests/test_exact_and_split_tree.py) exercise individual scans and pair frontiers with additional constructed groups. They share representations, transfer enumeration and some ride construction. R1 demonstrates how an oracle and a solver can agree while both omit a valid action. Zero replay rejections among 18,887 merged candidates tests consistency only on survivors. G17, G19 and G20 alone contribute 16,229. All 68 baseline category entries report replay success, including repeated winners. None of G25–27 produced a strict winner.

1. Enumerate tiny time-expanded action graphs independently from calls, clocks and written rules. Include onboard, initial access, zero-duration ties, through links, prohibitions, final walks and different readiness. For 2–4 members compare both directions of the declared frontier, proofs and partner-specific witnesses. Hard locks survive every combination path. Include explicit negative controls, cascades and staggered boarding.
2. For 5–12, measure useful-plan recall, missed feasible locks, per-person regret, subgroup quality, worst delay and price uncertainty against exact subcases. Report discarded candidates by stage. The current escort check covers the final vehicle movement and cumulative shared time. A claim of continuous accompaniment or arrival at the person's endpoint requires a different condition and an explicit handoff.
3. Keep registry v1 intact. Commit 894b1cb precedes the results. I checked the later diff restoring G25–27 from key lists to values. The correction is disclosed and narrowly scoped. Freeze executable inputs, comparator code, tariffs and scoring for the next version. Reserve whole corridors and service dates. The present split by ID shares one Friday evening. Add weekends, last service, works, rollover, sparse districts, different origins and destinations, large locks and difficult ties. Report raw failure counts and stratified results even when a comparator fails.

## 4. Later work and acceptable boundaries

**Acceptable for a research snapshot.** One dated London evening, an explicitly identified converted rail source, bounded menus, conservative backtrack exclusions, partial tariff coverage, provisional Balanced weights and a documented expected preference disagreement are reasonable while limitations are visible. No live reliability, exhaustive group optimality, accessible path or guaranteed saving follows. TfL is useful for discovering discrepancies. Retiring the separate matched-engine check, treating unmeasured changes as safe or extrapolating a single evening to demand would exceed the evidence.

**Before group trials and mobile deployment.** Give each person a clear action, named companions, meeting point, expected split, viable fallback, uncertainty and incremental burden versus their own route. For a fragile join, show who waits and what happens if they miss it. Offer the robust alternative. A fallback breaking a lock needs explicit consent. Distinguish plans still computing, expired service, missing inputs and infeasibility. A later result must not silently switch a travelling party. Test guest sharing, screen-off guidance, lost connectivity and manual recovery. Measure successful joins and splits, acceptance by the most burdened member, recovered disruptions and repeat group use with consent. These are more informative commercial signals than raw minutes together.

Keep a modular service and versioned regional snapshots until measurements warrant separation. Budget memory for overlapping refreshes and concurrent parties. Cache public transport evidence independently of private party state. Measure cost per completed group decision and latency to the first replayed feasible option under realistic concurrency. Avoid logging personal endpoints. Check distribution, attribution, caching rights and quota exposure against [TfL terms](https://tfl.gov.uk/corporate/terms-and-conditions/transport-data-service), [OpenStreetMap guidance](https://www.openstreetmap.org/copyright) and the actual rail licence before commercial use. No pricing model, platform or runtime target is assumed.

## Final assessment

Engineering 3 is a meaningful improvement in input quality and in the team's ability to find its own errors. The school correction, hub inheritance, named rail links and original regression fixes have concrete support. The main weakness is the distance between what the checks exercise and what the resulting labels promise. **Close R1–R5 first, including conservative containment where full evidence will take longer.** Reconcile the benchmark policy and run records before comparing speed or recommendation quality. Then prioritise joint access, strict groups and stable split choices over a broader feature surface. The next persuasive milestone is a reproducible group decision that stays feasible under stated assumptions, visibly changes when those assumptions fail and accounts for every member's trade-off.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights. Map data © OpenStreetMap contributors, ODbL. Contains public sector information licensed under the Open Government Licence v3.0.
