# Engineering review · 18 December 2026

> Status: R1–R5 were addressed in [Engineering 2](03-journey-integrity.md); this review is kept as written.

Reviewed revision `e25f31d`. [Roadmap and next assignment](../../ROADMAP.md) · [Engineering 1](01-routing-foundation.md) · [Founder requirements](../product-discovery/06-requirements-register.md) · [Review probes](../../experiments/05_engineering_review/checks.py)

**Verdict.** Keep the event graph and collective search. Unison has shown that coordinated search can recover valuable alternatives lost by individual pruning. It has yet to establish how often real groups benefit, whether they can reliably execute those alternatives, or whether the price comparison holds. A plausible split and a correct individual comparison are both necessary. Fix the chain of evidence for one complete group journey before extending search.

This review supersedes Engineering 1's proposed sequencing and qualifies its verification table. It preserves the historical results. Findings below distinguish saved observations, new reproductions, code risks and proposed decisions. No London rebuild, full scenario run, new passenger study or live probe was performed.

## What the evidence supports

| Evidence | Decision and limit |
|---|---|
| [Phase 0 probe](../../experiments/01_london_split_point_probe/README.md), [ADR 1](../adr/0001-in-memory-timetable-vs-api-stitching.md), [reanalysis](../research/09-evaluation.md) | Keep HTTP journey results for comparison. Independent queries can change departure clocks, lose stay-seated identity and imply an instant rail-to-bus change. The early Surrey Quays superiority claim fails with a three-minute allowance. This does not rule out that corridor on another date. |
| [Experiment 02](../../experiments/02_collective_checks/README.md), [solver study](../research/06-solvers.md) | Occupancy counting agreed with exhaustive selection in 100 small comparisons through six people. The twelve-person experiment used four scripted choices per person and high overlap. It tests neither real menu recall nor the current planner's strict constraints. Two-choice truncation lost the required pair on seven of ten dependent trials. |
| [Experiment 03](../../experiments/03_engine_reuse_and_london_validation/README.md) | A deliberately dominated shared train vanished from ordinary single-person outputs. MOTIS via-stop allowed a different train. OTP passThrough on a terminating train was inconclusive. Retain custom coordination and use independent engines as comparators. No general impossibility or speed ranking follows. |
| [Experiment 04 results](../../experiments/04_london_collective_validation/results/validation_summary.json), [harness](../../experiments/04_london_collective_validation/run_validation.py) | Eight selected common-origin evening groups of 2–4 on one Friday, 18 minutes slack each. No held-out estimate for London, joins, escorts, large parties or reliability. The default uses the tree alone here. The planner and tree runs largely repeat work. |

### Recount of Experiment 04

* **Arrival.** 15/19 traveller rows match the minute, 14/18 distinct origin, destination, date and time keys (S6 repeats one). Signed differences in minutes are S1 A −2, S2 A −12, S3 C +6, S7 C −10. TfL's earliest returned option is a comparator. Unison starts at resolved stops with zero access and ends in an 800 m catchment around the first resolved coordinate. TfL receives station IDs. Route choice, endpoint definitions, works, clock rounding and timetable variants remain confounders. The Brixton sensitivity supports a walking explanation there. The four causes have not been isolated. `tfl_earliest` slices HH:MM and discards dates, so crossing midnight can reverse ordering.
* **Fare.** 17/19 rows have two numeric amounts, 11 match. These are raw comparisons across possibly different journeys. The report's 11/11 comparable claim lacks a stored equivalence test for runs, payment, taps and eligibility. S8 has two absent Unison prices. S4 B arrives at 19:12 in both systems. Unison's baseline leaves 18:31, changes twice and estimates £6.60. TfL returns a direct 18:44 at £3.60. A £2.30 collective option would appear to save £4.30 or £1.30 depending on comparator. Verify that direct train and price before claiming either saving.
* **Search.** 195 returned tree plans and 195 planner frontier audit entries. The harness assigns `exact_pareto_points = len(exact.plans)`, while `lost_alternatives` deduplicates and Pareto-filters reconstructed arrival vectors and accompanied seconds. It records 178 menu misses and one reverse miss (S3). Without all vectors, 195 is not an independently verified denominator for point recall. S7 contributes 98 misses and S3 another 47. No population miss rate or utility loss follows. Store both projected frontiers, paths and category winners next time. A miss on cost or a preferred partner can be invisible in this projection.
* **Feasibility.** Zero violations reported under the then-current checks. The audit reads parsed calls, never source archives. It does not independently validate every movement. Sensitivity variants covered S1, S4, S6 and S8 only. Slow or abandoned variants are evidence of performance risk. Preserve these as censored runs.
* **Performance.** Saved planner wall times span 0.63–49.76 s, standalone tree 0.63–46.79 s. These supersede shorter summary ranges. S3 spent 45.04 s searching versus 1.73 s on bounds, with 7,334 joint scans, 34 banned splits and four iterations. Engineering 1 reports 176 M dominance checks and some variants exceeding 40 minutes. The JSON contains stage counters, not a full profile. These single runs in fixed order mix cache effects. No percentile, throughput or server-cost claim is justified.

### What one traveller should see

Reconstruction from S1, ready 19:30, using the saved independent paths. These are scheduled station-area outcomes and provisional estimates. Positive saving means baseline minus proposed fare.

| Member | Separate arrival / fare | Balanced arrival / fare | Additional time | Estimated saving |
|---|---|---|---|---|
| A | 20:15 / £5.10 | 20:17 / £3.10 | 2 min | £2.00 |
| B | 20:12 / £5.10 | 20:12 / £5.10 | 0 min | £0.00 |

Both leave 19:32. They share 12 moving minutes on Central and nine on Jubilee, 21 each, 42 person-minutes. B leaves at London Bridge. A stays seated. The 20:02 arrival and 20:05 departure at Canada Water leave **zero spare time** after the assumed three minutes. At four minutes the recommendation changes to 12 minutes together each with no delay. The saved Balanced flag says `uncertain_transfer: false`. This is exactly where the interface should explain fragility.

TfL's two individual S1 answers already describe the same shared legs as Balanced by line and minute. That is not proof of run identity, but it makes this a weak standalone demonstration of incremental value. Compare against coordinated earliest ties, plausible solo choices and a simple hub strategy before crediting the algorithm with all 21 minutes or £2.

## Reproduced defects and their consequences

Run from the repository root in PowerShell. The optional last command reads only a trusted locally generated cache and its matching GB archive. Never load a third-party pickle. The script prints observations so later fixes can change them. Convert these cases into assertions of correct behaviour during implementation.

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests
python experiments/05_engineering_review/checks.py
python experiments/05_engineering_review/checks.py --trusted-base data/processed/london-base-2026-12-18-191205b90382239b.pkl
```

36 tests ran, 35 passed and Example A was an expected failure. The following are additional checks on this revision. The base graph was `london-2026-12-18-synd:3626dc20-gb:d6b3e1ed-full-w1020-1440`. Effects on specific published plans remain unmeasured.

### R1 · Rail transfers and train identity

[GTFS linked trips](https://gtfs.org/documentation/schedule/reference/#transferstxt) describe type 4 as a stay-on-board relationship between trips. In [GTFS import](../../src/unison/ingestion/gtfs.py), the branch only consumes it when both trips survive. **1,243 rows** with retained stops and at least one absent trip fall through to ordinary transfer handling. A blank minimum gets 120 s. [Graph insertion](../../src/unison/models.py) compares provenance then shorter duration, ignoring certainty within the same provenance. Six resulting self-edges carry `feed_transfer_rule` and `uncertain`, displacing the expanded station rules.

| Platforms | Stored seconds | Parent type 2 seconds |
|---|---:|---:|
| Purley 5, 6 | 120 | 240 |
| Sutton 1, 2 | 120 | 240 |
| Woking 1, 5 | 120 | 300 |

Of **53 retained links, 27** fail both the common boundary and time ordering required by the present terminal-to-first implementation. For example a trip ends at Purley at 17:11 and its linked trip starts at Caterham at 16:54. This can represent a join within a trip. It does not establish a bad source record. [CompactTimetable](../../src/unison/routing/exact.py) drops the transfer stop and grants the entire successor from index zero. Backward profiles can consult a different movement from the one available forward. A single physical ID across branches also risks crediting sharing before coupling or after division.

Consume every linked row separately, preserve its named call and original sequence, distinguish through portions from other vehicle segments, and quarantine unsupported mappings with counts. Keep ordinary boarding possible under applicable rules. A rejected or unhandled row must never create a default edge. Model published minima as constraints independent of walk estimates. Check time windows on fixed links, trip-specific restrictions and prohibitions before synthesising edges. The sampled GB archive contained types 2 and 4 only. Ignoring type 3 and later wiring a walk is a portability risk.

### R2 · The checker can accept disconnected rides

[Audit](../../src/unison/validation.py) accepted O→X at 0–100 followed by Y→D at 101–200 without any X→Y edge. It trusts a transfer leg's own minimum and the rider's in-seat flag. A legal through continuation can also be penalised for lacking drop-off where nobody alights. Shared intervals use run ID and time containment. Missing or spurious events, wrong endpoints, deadlines and locks need a request-aware replay. [Planner](../../src/unison/routing/collective.py) records reconstruction errors in diagnostics and still admits candidates. Reject inconsistent journeys before ranking, including baselines and fallbacks. Independently sample raw calls to catch errors shared by router and checker.

### R3 · A clock during a ride is different from boarding

Already aboard O→X, departure 0, arrival 100, request at 50 with X next, the planner returned `unreachable_traveller`. The seed refers to the previous departure but the scan starts at 50. Represent the remaining movement and legal next states explicitly. Preserve fare history, never charge the original tap again, and test set-down forbidden, stay seated, delayed and passed-stop cases before rerouting.

### R4 · The cheapest route can disappear before pricing

On two identical O→D requests, a 600 s rail journey at t=0 and a 600 s bus at t=60, auto Cheapest costs **440p** combined and running both searches finds **370p**. The later bus loses on arrival with equal sharing. [Tree pruning](../../src/unison/routing/split_tree.py) and one fastest leaf suffix discard it before pricing. The projected time frontier can be correct and still lose the product winner. Preserve cost-relevant alternatives and uncertainty, test against exhaustive priced paths, and label categories as best found within stated coverage. Running both searches everywhere would add significant cost without proving completeness.

### R5 · A hard requirement can be lost before it is checked

Two direct trains at 0–600 and 360–660. A can use either, B is ready at 1, C must arrive by 600. A must ride with B. Cartesian selection returns OK. Forcing compressed selection with limit zero on the same three travellers returns `infeasible_constraints` with no explanation. This isolates the branch usually selected above 12,000 combinations. It does not measure failure frequency. The final occupancy key is empty, so one assignment per proxy objective survives before locks are checked. Retain outstanding member obligations in the state or filter during assignment. A 25,000-state beam remains approximate. Conflict diagnosis tests individual locks on truncated menus, can itself enumerate a large product, and cannot certify minimal conflicts or successful relaxation.

## Further risks from tracing the code

These are inspection findings and proposed investigations. No frequency is inferred.

| Area | Finding and engineering consequence |
|---|---|
| [Acquisition](../../src/unison/ingestion/acquire.py), [cache](../../src/unison/ingestion/snapshot.py), [London build](../../src/unison/ingestion/london.py) | Existing nonempty files are reused indefinitely. Some URLs roll and manifest validity dates are literals. Cache hashes cover more than exposed graph versions. Different restricted lists, station inputs, same-stop buffers or assumed interchange tables can share result IDs. Validate release dates and coverage, persist input hashes, parser schema, policies and exceptions as one version, invalidate stale caches and promote builds atomically with rollback. |
| [TransXChange](../../src/unison/ingestion/txc.py), [NaPTAN](../../src/unison/ingestion/naptan.py), GTFS | Narrowest-period supersession may erase distinct service (eight ambiguous bus families including 119 in Engineering 1). Short holiday list and broad bank-holiday exclusion need exception fixtures. Check pattern joins, adjacent activities, timing overrides and unrecognised tags. GTFS drops individual calls outside the bounding box or without times before connecting survivors. Retain pass-through history for zones and through runs. Log losses, duplicate IDs, stop status, name collisions, inferred coordinates and unresolved platforms by mode. |
| Access and transfers | Straight-line ×1.3 at 1.25 m/s plus 180 s per rail end cannot distinguish bridges, gates, exits or one-way paths. Any rail platform within 150 m can get zero access regardless of identity. Estimated access and egress lose evidence when reduced to seconds. Only literal uncertain legs set the warning. Model directed street, entrance and platform paths separately. A walking duration, a boarding minimum and elapsed wait have different meanings. The scans relax one transfer after alighting, so precompute valid connectors or support path traversal before adding street nodes. |
| [Reference tests](../../tests/test_exact_and_split_tree.py), [oracle](../../src/unison/routing/oracle.py) | The 40-seed generator uses positive travel, all boarding rights and no linked trips. Profiles are checked against forward scans sharing the compact model. The pair test disables backtrack filtering and asks for weak coverage in one direction, allowing incidental re-sharing. The default-policy test permits up to a quarter of points missed. No exhaustive three/four-person frontier proof. Add independent event enumeration including zero-time ties, same-stop slack, differing walk/minimum, call restrictions, midnight, onboard states and split/rejoin semantics. |
| Search coverage | Tree dispatch needs identical ordered origins and readiness, 2–4 members off vehicle. It explores partitions at origin and downstream. Its global member/split bans ignore prefix history and stop after six passes. A baseline revisit exempts other revisits. Other shapes rely on capped individual labels, 18 target runs, up to three forced results each and a nominal 24-entry menu which can exceed 24 with ties. Equal-duration run sorting over a set needs deterministic tie breaks. Bounds and tree do not enforce the menu's change cap. Separate hard request limits from search budgets. |
| Commitments and fallback | Escort checks shared arrival at the last transit hub, not delivery through final egress. Shared seconds can accumulate across fragments. Global backtracking filters can defeat deliberate escorts. A strict two-minute ride can pass its own constraint then fail the five-minute category threshold. Never substitute separate travel without clearly requesting relaxation. Validate unique members, party size, lock references and endpoints at entry. |
| [Prices](../../src/unison/fares.py) and [fare research](../research/05-fares.md) | The file identifies three quoted rail spans by scale and Hopper, not a reconciled tariff. Other entries are explicitly from memory. Rail blocks ignore intervening walks and gate/OSI validity. Subsequent boarding zones can be skipped. Boundary (2,3) followed by (3) gives 2–3 despite a common 3. Departure substitutes for touch-in. Direction, exceptions, eligibility, Railcard rounding, pink-reader routing and cap history require evidence. Generic capped state correctly returns unknown. Missing zones affected 346/1,701 rail-like stops in Engineering 1. |
| [Ranking](../../src/unison/recommendations.py), [CLI](../../src/unison/cli.py) | Numeric estimates count as known. Cheapest treats zero as missing via a truthiness check. Balanced imputes worst known during selection but the fallback score omits that imputation. With an unknown baseline it ignores fare change. Dominance aggregates changes and omits walking burden. Longest interval uses a fixed rider set, so a third rider joining can break a continuous pair. CLI shows amounts without evidence class or explicit savings. Keep one comparison calculation for ranking, fallback and explanation. |

### What to keep simple

Keep one Python process, immutable snapshots, integer connection scans and a separate independent checker. Use one canonical dated movement identity across menu intersection, constraints, instructions and pricing. Today run plus sequence and run plus timestamps are used in different places. Preserve call identity across branches. Keep individual routing as a building block. Avoid a second product engine, tariff microservice or platform commitment. Benchmark simpler coordinated ties first. Retire a heuristic only after its useful unique outcomes have a tested replacement.

[Founder examples](../product-discovery/03-optimisation-and-recommendations.md) B and C agree with the provisional ranking. A predates clarification and remains an expected failure. D calls for fairness at comparable efficiency. [Research 07](../research/07-recommendations.md) explains why fixed linear weights cannot satisfy both time examples under its assumptions. Keep the weights unchanged. Elicit individual vetoes, delays, savings, walking, reliability and willingness to accompany before choosing thresholds.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0.
