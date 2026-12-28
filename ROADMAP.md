# Unison development roadmap

20 December 2026 · Current engineering sequence after Engineering 1. [Independent review and reproductions](docs/engineering/02-independent-review.md) · [Founder requirements](docs/product-discovery/06-requirements-register.md) · [Decision register](docs/product-discovery/09-decision-and-traceability-register.md) · [Evaluation gates](docs/product-discovery/08-evaluation-and-roadmap-gates.md)

**Next:** **Engineering 5, validate value with groups**: a supervised London trial. The [trial web app](docs/engineering/19-trial-web-app.md) is built, with [one link for the whole group](docs/engineering/20-group-link.md); what remains is in the [readiness checklist](docs/engineering/17-engineering-5-field-trial-plan.md#trial-readiness-checklist). Engineering 4.6 ([report](docs/engineering/14-engineering-4-6-report.md)) has had a [targeted review](docs/engineering/18-review-engineering-4-6.md). Engineering 4 is complete: see [its report](docs/engineering/07-collective-scale.md). Engineering 3: [its report](docs/engineering/05-credible-inputs.md). Earlier stages: [Engineering 2](docs/engineering/03-journey-integrity.md) and [2.1](docs/engineering/04-integrity-closure.md). A group result succeeds when each person can see a worthwhile, feasible trade-off and choose it knowingly.

## Authority and status

* Founder discovery governs product scope. V1 targets 2–12 people, all four endpoint patterns, intermediate joins and cascading splits, strict companions, intentional escorts, guest planning, linked parties and consented navigation. London first. These remain requirements even where the prototype is incomplete.
* Discovery, the [research bank](docs/research/README.md) and [Engineering 1](docs/engineering/01-routing-foundation.md) are historical milestones. The CLI builds a dated London evening snapshot, computes individual bounds and explores common-origin trees plus bounded menus. [Experiment 04](experiments/04_london_collective_validation/README.md) shows useful candidates on eight cases. Reliability, general optimality, savings and public coverage remain open.
* This sequence replaces the immediate brief in Engineering 1 §§6–7 and the ordering in [research 11](docs/research/11-roadmap.md). Their transfer work, join solver, independent comparison and benchmark move to separate gates below. Keep [research corrections](docs/research/10-synthesis.md) over Phase 0 claims. Keep [local event search](docs/adr/0001-in-memory-timetable-vs-api-stitching.md) and [GTFS interchange](docs/adr/0002-gtfs-canonical-ingestion-for-expansion.md) where loss checks pass. No runtime SLA, weights, default detour, account stack or frontend platform is approved.
* The numbered stages are proposed work packages. Close each with revision, fixture IDs, coverage, failures, timings and remaining unsupported cases in `docs/engineering/`. Update this file and link the report. Preserve earlier results and put changed product decisions in the decision register.

## Engineering 2 · Journey integrity and honest results — completed

**Status (18 December 2026).** Delivered on `engineering/journey-integrity`. R1–R5 are fixed and pinned by tests (36 → 67). Every baseline, candidate and fallback passes an independent request-to-destination replay before ranking. Linked trips are applied at named calls (26 continuations, 14 divisions, 13 joins). Results state their coverage, and proven conflicts are distinguished from plans not found. All London Balanced recommendations are unchanged (S1 Cheapest changed; other categories were not compared in the sweep); savings are now withheld where a tied separate journey is unpriced (S4), and assumed tight changes are flagged (S1). Report: [docs/engineering/03-journey-integrity.md](docs/engineering/03-journey-integrity.md). Evidence: [Experiment 06](experiments/06_journey_integrity/README.md).

**Bounded handoff (as assigned).** Start with [review R1–R5](docs/engineering/02-independent-review.md) and [offline probes](experiments/05_engineering_review/checks.py). Work in the existing Python modules. Deliver the following in order. Replay work can start against synthetic journeys while import is repaired.

1. **Lock down the evidence.** Turn the probes into deterministic regression tests. Add miniature GTFS cases for a missing trip in a linked pair, a valid through ride, intermediate coupling, division, conflicting minima, a prohibition and a restricted time window. Pin synthetic journey mutations for omitted transfers, impossible clocks, wrong platforms, false stay-seated flags, missing set-down rights, invalid shared intervals and incorrect destinations.
2. **Fix rail semantics** (R1, GRP-15). Dispatch linked rows independently of ordinary changes. Carry original call sequences and validate directed, chronological transitions. Support proven boundary links. Quarantine unresolved joins/divisions explicitly until segment-level continuity is implemented. Protect published minima from defaults, guessed walks and missing fields. Include source and policy versions, bump snapshot schema and report rejected rows. Rebuild once after fixture success. Compare the six platform rules and account for all 53 retained links on the pinned inputs or document source drift.
3. **Replay from request to destination** (R2–R3, GRP-13/15). Independently track location, readiness and aboard state. Re-read edge minima, walking times, calls, board/alight rights, continuations, final egress, deadlines, shared movement and locks. Require exact reconstructed arrival. Fix the mid-ride seed and distinguish unsupported onboard state from unreachable. Block invalid baselines, proposals and fallbacks before ranking. Keep a reason and a minimal failing trace.
4. **Separate feasibility, coverage and preference** (R4–R5, GRP-09–12, OPT-04/09/12). Preserve strict obligations during combination or use a complete check on small menus. Return search incomplete when pruning, unsupported topology or a budget prevents proof. Distinguish missing data, proven conflict, no useful sharing under stated policy and valid plans found with limited coverage. No automatic relaxation. Label Cheapest as best priced option found with assumptions and coverage. Expose the per-person comparison below even before tariff work. Surface assumed tight changes including S1.
5. **Exit evidence.** Run `PYTHONPATH=src python -m unittest discover -s tests` (PowerShell users can set `$env:PYTHONPATH="src"` first). Require rejection of every invalid mutation and acceptance of valid through, change and stay cases. The t=50 rider reaches X at 100. The constrained A/B/C case must return the legal assignment on both paths. The bus example must expose the cheaper alternative or clearly qualify limited price coverage. Check any new pruning against exhaustive tiny cases. Run targeted Purley/Sutton/Woking, S1, S4 and fallback traces after rebuilding. Explain baseline, recommendation and coverage changes with a before/after table. Keep raw inputs outside Git.

**Stop here for the next assignment.** Defer citywide walking import, broad sensitivity runs, new search shapes, tariff expansion, accounts, UI and live services. A blocked feed should limit coverage explicitly while offline fixtures and replay continue.

## Engineering 2.1 · Journey integrity and correctness closure — completed

**Status (18 December 2026).** Delivered on `engineering/integrity-closure`. All 12 findings of the second review were reproduced on 456c169 and are fixed, with the five additional concerns and four defects found along the way.
* **Search and replay agree.** Both read changes from one `transfer_options` source.
* **Replay checks more.** Walking minima, origin departure, listed movements, leg certainty, and shared intervals and events (an exact match against an independent derivation) are all checked, plus each person's comparison.
* **Onboard travellers.** Only riding after the request counts, and they are never priced.
* **Comparisons.** Every change is checked for fragility. Group-found ties join the comparator before savings are stated, and ranking and fallback share one unknown-fare rule.
* **Combination.** The compressed DP credits sharing inside locks, and fare-class searches cannot ride through excluded sections.

Tests went from 67 to 88. A mutation check disabling each of 23 rules catches all 23. London plans are unchanged, because those scenarios do not exercise these defects; warnings now name every fragile change (30 of 41 fragile person-rows in the sweep have more than one). Report: [docs/engineering/04-integrity-closure.md](docs/engineering/04-integrity-closure.md). Evidence: [Experiment 07](experiments/07_integrity_closure/README.md).

## The comparison every later stage consumes

For each traveller use identical readiness, feasible endpoints, mobility constraints, payment assumptions, graph and live version in solo and group searches. Preserve the fastest independent arrival. Among equivalent earliest paths show a practical comparator with supported price, changes, walk and departure time. If tied paths materially differ, expose the range or alternatives and identify the chosen path. Also retain a cheaper practical solo alternative when useful. Never inflate savings by selecting an expensive tie.

| Per-person output | Rule |
|---|---|
| Ready, leave, arrive, elapsed and time after leaving | Include service date and day rollover. Later departure never resets readiness. Show final walking and wait separately. |
| Extra time and savings | Arrival minus independent earliest in seconds. Independent fare minus proposed fare in pence. Show negative savings as extra cost. Use consistent assumptions, distinguish estimates and conditional ranges, withhold unsupported deltas. |
| Sharing and burden | Name companions and continuous shared segments, join/split actions, time alone, walking, changes and tightest connection margin. Separate riding from waiting and group person-minutes from minutes together. |
| Evidence and choice | Show source versions, price basis, required taps, fragile transfers, search limits and the closest alternative. A missing price is never zero. Never hide one member's extra cost behind group savings. |

Apply physical and explicit consent constraints before ranking. Compare aggregate elapsed time, last arrival, worst individual delay and distribution without counting the same delay twice. Keep Balanced default, Fastest, Cheapest and Maximum Time Together with distinct expandable choices. Explain repeated winners. Show separate feasible journeys when sharing offers little value. If separation would violate a lock, present it only as a proposed relaxation. The current 15-minute request default, 18-minute experiment and five-minute shared threshold are provisional.

## Engineering 3 · Establish credible inputs and comparisons — completed

**Status (19 December 2026).** Delivered on `engineering/credible-inputs`. Report: [docs/engineering/05-credible-inputs.md](docs/engineering/05-credible-inputs.md). Sources: [research 12](docs/research/12-engineering-3-sources.md). Evidence: [Experiments 08–12](experiments/08_benchmark/README.md).
* **3D.** A frozen, stratified benchmark: 148 individual requests and 30 groups, with dev and held-out splits.
* **3A.** TfL's Journey Planner is the independent comparator, with endpoint identity handled explicitly.
  * **Two supply defects fixed.** 1,654 holiday-only evening buses had been running on a school day, and 287 rail platforms lacked their station complex.
  * **Bus legs check out.** They match TfL's published timetables.
  * **TfL's planner is a heuristic.** It skips departures its own timetable lists, so agreement with it measures consistency, not correctness.
* **3C.** Zones for 128 more stations, and fare tables verified cell by cell against FareTo. Held-out exact fares rose from 11 to 21 of 50 and wrong ones fell from 9 to 6. Mixed fares stay unknown.
* **3B.**
  * **Street walks** follow measured OSM path lengths (1.2 × straight line + 30 m).
  * **Station changes** use TfL planner evidence: 12 stated walks and 129 upper bounds, from a survey separate from the benchmark. Consistency with TfL on benchmark changes rose from 83% to 86%.
  * **±60 s sensitivity** on the group benchmark changed the Balanced recommendation in about half the groups (8 of 15 at +60 s, 5 of 11 at −60 s), so measured interchange times decide recommendations.
  * **What it doesn't show.** Agreement with TfL's planner cannot validate walking or interchange times; measured observations are still needed.
* **Verification findings.** Both findings from the Engineering 2.1 verification are fixed: walks overlapping a departure, and onboard conflict proofs.

The original assignment text follows for the record.

After Engineering 2, run these tracks in parallel. Freeze evaluation splits before tuning. Feed and fare evidence gathering can start earlier.

**Adjustments from Engineering 2** (see its report §4):
* 3C starts with zone coverage. The S4 direct train (TfL's own answer) cannot be priced because National Rail-only stations lack zones. Report the withheld-saving rate.
* 3A adds endpoint identity: match TfL comparator endpoints to Unison catchments before attributing differences to routing.
* 3B uses the replay's fragile-change flags as its worklist, starting with Canada Water (0 s spare in S1) and Bond Street (60 s).
* If 3B sensitivity runs stay unaffordable (S3 51 s; the doubling-back re-solve hit its iteration cap in S5), pull Engineering 4.1's history-aware suffix and 4.2's dominance work forward.

**Adjustments from Engineering 2.1** (see its report §7):
* 3D adds the integrity cases London did not exercise: travellers already aboard, a prohibited change, a Zone-1-sensitive fare comparison, a group-found tie and a large locked group.
* 3A samples raw feed calls into replay. Replay checks the parsed graph, so only raw sampling catches an ingestion defect that search and replay share.
* 3B brings every new transfer or walking source in through `TimetableGraph.transfer_options` and the provenance rules, so search and replay cannot diverge.
* 3C reports the withheld-saving rate with the wider tie pool.

| Track | Work and dependencies | Exit test |
|---|---|---|
| 3A · Dated supply and comparator (SCP-01, GRP-15) | Validate freshness, hashes, validity, stop joins and exceptions. Inspect route 119, supersession, holidays, overnight service days, time changes, planned works, boundary clipping and repeated trips. Preserve through portions or mark unsupported. Sample raw files independently. Check GTFS export for invented coordinates, lost zones, permissions, links and walk vs minimum. | Reproduce graph IDs and quality counts. Compare 100+ stratified individual requests against MOTIS on a semantically matched extract. Record exclusions, unmatched cases and root causes. Require zero unexplained differences in supported cases. Compare TfL separately with matched endpoints, timestamps and route signatures. Same-input agreement cannot validate ingestion. |
| 3B · Walking and interchanges (GRP-13/15, OPT-06) | Pilot directed OSM paths with entrances, barriers and crossings plus separate internal station links. Start at Canada Water, Bond Street, London Bridge, Victoria, Notting Hill Gate, Green Park, Brixton and Surrey Quays. Prefer published rules, record timed observations with direction and conditions, retain assumed estimates explicitly. Include synthetic off-station points and direct walking. | Compare against observed paths and missed connections. Reject impossible crossings and instant platform changes. Perturb each assumption on competing baselines and recommendations by ±60 s and test correlated slow walking. Flag every changed or untested choice. Complete S1–S8 sensitivity after stage 4 performance work. |
| 3C · Fare evidence (OPT-04/12) | Build dated tap histories from whole journeys. Reconcile against [fare research](docs/research/05-fares.md) and permitted FareTo or Single Fare Finder quotes. Cover gate exits, out-of-station interchange, boundary zones, peak direction and tap time, bus/tram Hopper, mixed rail, pink readers, discount eligibility and caps. Start with adult PAYG. | Publish supported counts, unknown rate, error in pence and reversed savings by class. Reconcile all supported golden fixtures including S4 ties and S1. Changing a companion's split never reprices a continuing rider. Unsupported cases stay unknown or conditional. |
| 3D · Benchmark design (OPEN-R07) | Register 30–50 public or synthetic scenarios across endpoint patterns, dense and sparse branches, party sizes through 12, districts, weekends, late departures, planned and spontaneous trips, negative controls and difficult locks. Reserve whole dates and corridors. | Version requests, independent comparators, route signatures, failure codes and evaluation scripts before looking at held-out rankings. Expand only as needed to cover gaps. |

## Engineering 4 · Collective quality and scale — completed (4.2 delivered; 4.1 and 4.3 partly)

**Status (19 December 2026).** Delivered on `engineering/collective-scale`. Report: [docs/engineering/07-collective-scale.md](docs/engineering/07-collective-scale.md). Sources: [research 13](docs/research/13-engineering-4-sources.md). Evidence: [Experiment 14](experiments/14_performance/README.md) (performance and quality, immutable records) and [Experiment 15](experiments/15_robustness/README.md) (fixed-ride robustness).
* **Prerequisites.** The review's R1–R5 and stable-choice findings are fixed with regression tests. All optimisations were measured against the corrected planner.
* **4.2 · Performance.**
  * All 30 benchmark groups now finish within a 120 s budget, against 22. The median falls from 33.4 s to 2.9 s and the slowest from over 120 s to 67 s.
  * On the 22 groups both versions finish, CPU time falls by a median 9.8×.
  * The gains are algorithmic and exact:
    * split-tree bound pruning;
    * visited sets restricted to reachable station groups (up to 100× fewer labels);
    * reachable-restricted profiles and viable-only deadline scans;
    * frontier Pareto filtering and replay memoisation;
    * a large-group DP without per-state recomputation.
  * `gc.freeze` is a separate runtime gain (11%). Run-to-run noise is ±10%.
  * The planner enforces its own budget.
* **4.1 · Alternatives.**
  * Exact run-anchored menus replace bounded label searches as the default.
  * They found better plans in four groups and a worse one in G21.
  * Robust siblings keep spare-time alternatives available.
  * The independent event oracle is not built.
* **4.3 · Extensions.** Not started. There are no converging-origin scenarios; joins are rare in the benchmark.
* **4.4 · Gate.**
  * Each exact speed-up is checked against its reference by randomised tests and frontier comparisons on all split-tree groups.
  * Bounded methods are compared on the frozen benchmark.
  * Mutation check covers 51 rules.

The original assignment text follows for the record.

**Adjustments from Engineering 3** (see its report §9):
* **Performance is on the critical path.** Group planning took a median of 46 s and up to about 20 minutes on the benchmark. Two strict-requirement groups with point catchments exceeded a 180 s cap; the bounded menu search ran over 40 minutes uncapped. Do 4.2's profiling and dominance work first, measured on the registered groups.
* **Evaluate on the frozen benchmark.** Use its splits, and rerun the TfL comparator whenever feeds change: it found both supply defects.
* **Endpoint identity.** A user choosing a station means its whole complex. Add station-complex endpoints alongside point catchments.
* **Prerequisites for Engineering 5's claims, outside this stage:**
  * measured interchange and walking times (TfL's data or a field study);
  * a station-pair fare source for mixed and National Rail journeys, cached and applied after search;
  * a full OSM walking network.

Retain the common-origin split tree as the reference for its stated objectives. Start tiny-case work once replay exists. Depend on 3A–D for London claims.

1. **Protect useful alternatives.** Compare independent fastest paths, coordinated earliest ties, fixed hub splits, menus, run-conditioned expansion and trees. Add an independent event oracle for small groups including 3–4, multiple split levels, forbidden revisits and explicit escorts. Preserve price, partner identity, continuity, transfers and meaningful walk differences when pruning. Compare a bounded diverse suffix set with history-aware exact suffixes. Replace blanket split bans only with evidence.
2. **Make sensitivity affordable.** Profile per-stage CPU, wall, memory, labels, dominance, repeated scans and ban iterations. Try compact visited sets and indexed dominance, reuse unchanged bounds and avoid building menu-only structures on tree requests. Require equivalence on the oracle before adoption. Measure on named hardware, cold/warm, including timeouts. Treat the old ten-second scenario target as an experiment. Reconsider native code only after identifying residual costs and measuring user tolerance.
3. **Extend in order** (GRP-01–14). Preserve shared-origin and same-destination regressions. Add different origins converging on a specified dated run with staggered boarding, then mixed destinations, crossings, splits and rejoins. Explicitly represent escort completion, agreed detours and companion intervals. For 5–12 use bounded search with visible limits, test permutations and constraint combinations, and retain useful partial subgroups. Implement exact subproblems where measured losses justify them.
4. **Gate.** Verify feasibility and two-way frontier agreement for each declared exact domain against tiny brute force. For bounded methods report useful-plan recall, individual regret, missed locks, worst delay and fare increase, continuity, diversity, timeout and unknown rates by stratum. Report both per-case and pooled results. Compare on a common audited candidate universe where possible. Require no invalid recommendations, false proofs or silent relaxation. Publish omissions and conditional results before promoting a new default.

## Engineering 4.6 · Final correctness, interchange reliability and integration readiness — completed, reviewed

**Status (21 December 2026).** Delivered on `engineering/integration-readiness`; merged into `main` on 28 December after a [targeted review](docs/engineering/18-review-engineering-4-6.md) by the development agent (not independent; eight findings, closed). Report: [docs/engineering/14-engineering-4-6-report.md](docs/engineering/14-engineering-4-6-report.md). Review: [13](docs/engineering/13-independent-review-engineering-4-5.md), closed in the [checklist](docs/engineering/15-review-closure-checklist.md). Research: [16 · interchange reliability](docs/research/16-interchange-reliability.md). Contract: [16](docs/engineering/16-frontend-integration-contract.md). Next: [field-trial plan](docs/engineering/17-engineering-5-field-trial-plan.md).

* **Critical findings.**
  * C1: delivery to the door is refused in the trial, and the oracle binds deliveries to doors.
  * C2: a strict request boundary.
  * C3: consent covers dated company, and approvals name the exact proposal; changes are off in the trial.
  * C4: views show every join and split and carry the request.
  * C5: a bounded trial service and race-free native cancellation.
* **Interchange reliability.** Change times are planned for slower walkers; published rules are unchanged.
  * Balanced travellers keeping every change at +60 s: 47 → 67 of 88; groups 3 → 14 of 22.
  * Cost: a mean +87 s per person (median 0).
  * Every change shows its typical time, its evidence and what missing it costs. No London observations exist yet.
* **Validation.** A registered pool of 120 parties of 5–12 is fully scored with no mismatch; 34 have a feasible joint plan.
* **Performance.** No regression against Engineering 4.5: 29/30 identical, the 30th refused by C1.
* **Readiness.** A controlled, supervised trial of scheduled group choices. The app meets the contract's consumer obligations; the date, TfL key, host and consent are open.

## Engineering 4.5 · Collective refinement — completed, independently reviewed

**Status (20 December 2026).** Delivered on `engineering/collective-refinement`; merged into `main` with Engineering 4.6 on 28 December. Report: [docs/engineering/12-engineering-4-5-report.md](docs/engineering/12-engineering-4-5-report.md). Input: [independent review](docs/engineering/08-independent-review-engineering-4.md), [plan](docs/engineering/09-engineering-4-5-plan.md), [validation protocol](docs/engineering/10-engineering-4-5-validation.md), [handoff](docs/engineering/11-engineering-4-5-handoff.md). Evidence: [Experiment 17](experiments/17_engineering_4_5/README.md).

* **Correctness first.** The review's findings are fixed with regression tests and checked by a new independent raw-event oracle (`tests/oracle_events.py`):
  * F1: names could change reachability and produce false proofs;
  * F2: through riders were given alighting instructions;
  * F3: escort and requirement modes were vague;
  * F4: continuity broke across joins;
  * F5: the Pareto filter was not a partial order;
  * F6: approximate prices made decisions;
  * F7: comparison fields were trusted;
  * F8: useful candidates were lost;
  * F9: budget stops were late or misattributed;
  * F10: onboard timing, global split bans and plan identity were wrong.
  
  The oracle agrees on all 880 registered synthetic scenarios (398 scored). The mutation check covers 96 rules.
* **Useful alternatives.** Each person's journeys now include:
  * admissible tied exits;
  * later boardings;
  * runs other members ride;
  * chains of two runs;
  * a priced network;
  * protected assignments.
  
  G21's earlier shared witness is recovered under unchanged assumptions (3,660 s together, nobody delayed). No current recommendation is dominated by an earlier one. Eight earlier trade-offs, mostly Maximum Time Together, are no longer offered.
* **Convergence and requirements.** Different origins converge on dated vehicles. The four companion contracts are explicit: shared segment, final ride, station handoff and escort to the door. Locks are assembled fail-first with an admissible bound.
* **Reliability and changes.** Every boarding has a margin with evidence. Fixed-plan stress tests name lost company. Consented changes to an active plan need every affected person's approval.
* **Performance.** With the optional native kernel: 30/30 within 120 s, median 1.7 s, p90 8.1 s, slowest 23 s (Engineering 4: 1.5 / 23.4 / 65 s on the same machine). Small requests are about 20% slower. Without the kernel the large-group tail is slower than Engineering 4. A long-lived service must use `gc.freeze`, because full collections pause about 3 s.
* **Consumer readiness.** Consumer views use schema `unison-result/1`. The recommendation is a limited, controlled integration trial after independent review, with the integration requirements in the report's §10: a service-date check, `gc.freeze`, the kernel or a Python budget, and uncertainty labels. Not public navigation.

## Engineering 5 · Validate value with groups

**Adjustments from Engineering 4** (see its report §11):
* **Budget every request and show progress.** Most groups plan in seconds, but large and strict groups take 15–67 s. A study session should show the incomplete status rather than wait silently.
* **Show spare time per change, not a fragile flag.** Experiment 15 found nearly every option fragile on estimated interchange times, together or alone. Maximum Time Together is the least robust category, and its explanation should say so.
* **Use hybrid menus for large-group studies, or label G21-like cases.** Run-anchored menus lost a better plan in G21.
* **Still outside this stage:** measured interchange times, the independent event oracle, and converging-origin scenarios (Engineering 4 report §11).

Use audited, priced options from stages 3–4. Prototype guest planning for one organiser without accounts. Compare a group timeline and branching map with individual cards, alternate splits, personal arrival and cost, uncertainty, onward steps and “stay on board” cues. Distinguish illustrative transit geometry from navigable walking directions. Test comprehension before investing in production screens.

Run randomised paired choices with residents and visitors, planned and spontaneous groups. Include founder A–D, separate travel, short versus long solo tails, fragile joins, asymmetric costs and deliberate accompaniment. Collect private choices, vetoes, joint decisions and post-trip regret. Hold out groups and corridors. Compare acceptance by every member and explanation accuracy against simpler policies. Change weights only with preference evidence and founder tests. Resolve sharing, detour and maximum-together semantics with the founder. No assumed universal value of a minute or pound.

## Engineering 6–8 · From a plan to a London journey

| Stage | Build on | Deliver and demonstrate |
|---|---|---|
| 6 · Live replay and repair (NAV-03/06–10) | Stable call identity and onboard state. Begin permitted data sampling in parallel with 3A. | Time-stamped overlays with source, receipt, expiry and match confidence. [Research 04](docs/research/04-live-data.md) found no direct sampled bus trip-code match and 42/936 predictions already past arrival. Validate run matching against observations. Separate stale, missing, closed and cancelled. Use uncertain predictions for information only. Replay wrong trains, missed stops, outages, last services and delayed joins. Compare partial repair to full replanning from actual positions, retained rides and paid taps. Invalidate impossible advice immediately. |
| 7 · Linked parties and guidance (UX-01–07, NAV-01–10) | Guest prototype, tested instructions, versioned plans and replay. | Account-backed host invites, membership and permissioned progress. Maintain per-member state and dependencies on shared legs. Compute affected members transitively. Propose a versioned change, show each impact and require applicable acceptance before switching. Replay rejection, concurrent edits, stale approvals, disconnect and manual exit. No assumed host override or timeout consent. Offer manual correction and a safe independent recovery choice. |
| 7 · Device gate | Same journey state and guidance | Personal map, heading, walking turns, next stops, arrival predictions and advance alight/join/split alerts. After separation focus on the member's suffix and share only authorised progress/ETA. Field-test screen-off notification timing, battery, poor signal, offline restart and accessible alternatives with volunteers. Choose platform from evidence. Avoid unsupported accessibility claims. |
| 8 · London qualification (SCP-01–09) | All prior gates | Held-out Underground, Overground, Elizabeth line, DLR, National Rail, bus and walking journeys across districts, service days and disruptions. Document completion, successful joins, missed connections, price coverage, group acceptance, cold/warm percentiles, refresh memory, concurrency, outages, rollback and operating cost. Review source rights, quotas, attribution, retention and incident handling before release. Agree thresholds before qualification. Publish gaps and return failures to the owning stage. |

Before collecting personal evidence, define consent, purpose, retention, deletion, revocation and least-privilege views. Separate private endpoints and transient location evidence from party summaries. Use public network caches, synthetic traces and redacted diagnostics. Decide offline approvals and sharing precision explicitly. Keep one modular process until load, isolation or deployment evidence warrants separation.

River services remain deferred and tram release scope open. Standalone solo navigation follows the group foundation. After London passes, audit a Midlands corridor afresh for supply, identity, fares and transfers before wider rollout.
