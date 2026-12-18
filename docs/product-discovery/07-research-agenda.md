# 07 — Independent research agenda

Status: **Research**. This is an explicit research handoff, not a completed literature review, a chosen algorithm, or a permission to start building production infrastructure. Product decisions in 01–06 constrain the research.

For each assignment, distinguish verified findings, sourced but untested claims, estimates, assumptions and proposed solutions. Record source URLs, versions/dates, applicability, limitations, contradictory findings and testability. The objective is to identify the best credible foundations for Unison, not simply justify Carbon's earlier architecture.

## R1 — Mathematical problem formulation

Relevant requirements: GRP-01–15, OPT-01–14, NAV-09–10.

Investigate:

- How to model a group of up to twelve with arbitrary origins/destinations (including repeated origins and destinations), different joining and departure times, subgroup formation, and separation; whether repeated rejoin patterns should be supported and how they affect complexity.
- Distinguish passengers' individual completion paths, common vehicle segments, transfer validity, walk/access edges, actual service identity and event time. A transition on the same service is distinct from a boarding/transfer.
- Represent strict companion requests, deliberately asymmetric accompaniment, mixed destinations, a person already on board, and conflicting requirements that cannot reasonably be satisfied.
- How the model reduces to conventional individual routing and the simpler two-person shared-origin case.
- How to define group efficiency consistently for different readiness times and destinations: combined end-to-end durations, individual earliest-arrival or comparable baselines, absolute latest arrival, useful shared movement, subgroup shared time and solitary legs.
- Whether a time-expanded graph, solution of linked individual trajectories, event graph, temporal forest/network or other structure is most suitable. A common-origin directed branching tree alone is insufficient for general joining unless extended and justified.
- Establish hard feasibility constraints, soft objectives, user-declared hard companionship, handling of missing data, and a clear sense of what “no worthwhile shared route” means. Recognise that not finding a route under limited search is not proof of nonexistence.

Deliver: alternative formal definitions; worked small counterexamples for each journey pattern; explicit assumptions; comparison of expressivity and tractability. No chosen formulation until independently justified.

## R2 — Objective design, trade-offs and recommendation calibration

Relevant requirements: OPT-01–14, GRP-09–12.

- Use the founder preference examples in [03](03-optimisation-and-recommendations.md) as ordinal evidence, not a set of fixed weights. The rule must distinguish shared-vs-separate, modest useful detour versus gratuitous delay, fare/time trade-off, fairness without worsening overall efficiency, and explicit accompaniment.
- Compare multi-objective/Pareto approaches, constrained objectives, preference-based ranking, lexicographic or hybrid choices, and methods for calibrating the Balanced default. Do not decide solely on arbitrary mode weights or pre-assigned universal detour caps.
- Work out an appropriate shared-utility metric that does not reward pointless waiting, walking loops, overcarriage, repeated shared segments, excessive transfers, or forcing a group to stay together when subgroups work better.
- Assess when individual arrival regret, total group time, last-arrival time, walking, transfers, continuity, fare and subgroup/companion utility compete or become redundant. Address robustness and practical transfer slack.
- Define viable fastest, cheapest and maximum-time-together alternatives within a useful collective search, including incomparable candidates, meaningful differentiation, option deduplication and fallback.
- Consider comfort/safety through measurable travel features and explicit accompaniment preferences rather than unvalidated risk ratings.
- Explore how much/what kind of user input is necessary versus automatic judgement. Presets should remain simple.

Deliver: candidate ranking strategies tested on hand-built examples and counterexamples, transparent explanation rules and a proposed calibration/evaluation plan.

## R3 — Algorithms and scalability

Relevant requirements: GRP-01–15, OPT-01–14, SCP-04.

- Review relevant transit-routing and coordinated-journey literature, including existing methods that genuinely optimise shared travel on scheduled services (not just carpool matching or holiday planning).
- Compare ways to build/search complete candidate journeys: composing alternative individual routes and synchronizing them, focused group candidate search, extending timetable/profile routing primitives, event-graph search, subset methods, mixed-integer programming or other suitable exact/approximate approaches.
- Investigate CSA, RAPTOR/McRAPTOR, trip-based methods and other established transit primitives where relevant; do not assume any one is best for a multi-origin multi-destination group.
- Assess extensions to temporal Steiner/forest and subset-DP approaches, including non-additive objectives, joins, actual vehicle state, transfers, fare state, subgroup constraints and label dominance. A claimed k+1 scan count for a restricted case is not a complexity bound for arbitrary multi-objective group routing.
- Compare exact algorithms with heuristics, hybrid or candidate-limited search. Establish correctness under clearly stated assumptions, bound or measure suboptimality, and test scaling from 2 to 12, including difficult and infeasible examples.
- Consider small exact or exhaustive solvers as offline truth oracles. Benchmark alternative approaches on equivalent input data and objectives; don't conflate comparisons with weaker/stronger formulations.
- Investigate potential reuse/embedding of existing routing cores instead of building an unnecessary from-scratch transport engine. External point-to-point HTTP stitching has demonstrated concerns, but failure of one naive wrapper does not establish that all reuse approaches are inappropriate.

Deliver: literature and implementation inventory, algorithm comparison matrix, candidate decision criteria, design of reproducible experiments and evidence-based proposal. Avoid untested runtime guarantees, language choices, memory estimates or code-size forecasts.

## R4 — London transport data and reusable infrastructure

Relevant requirements: SCP-01–02, GRP-15, OPT-04, NAV-01–07.

- Investigate currently obtainable static and real-time data for required London modes and coverage gaps: Underground, Overground, Elizabeth line, National Rail, DLR, buses, pedestrian access/egress and interchange movement. Determine priority for trams and defer river services for the initial public target.
- Identify stable IDs, duplicate services, station hierarchy, platform/pathway/transfer times, calendar exceptions, overnight services and timetable versions. Examine destination precision and nearby stops; distinguish the exact intended destination from a neighbourhood label.
- Evaluate official feeds, existing converted datasets and converters, open-source graph builders and timetable engines. Actual data download, metadata inspection and coverage audits matter more than assuming a data source includes London.
- Verify access, terms, licensing and attribution obligations, feed currency, validation quality, quotas, schemas, costs, missing information and maintainability. Respect applicable licenses and never commit credentials or bulk feeds against repository policy.
- Assess GTFS and other data models for portability and how later Midlands expansion could reuse regional adapters. A canonical abstraction is a candidate direction, not an approved schema.
- Examine London fare identification, actual full-path fare versus stitched segment quotes, rail/TfL interoperability, fares varying by time/path or payment products, cap state and uncertainty. Verify authoritative current rules rather than hard-coding historical numbers. Do not claim fare accuracy if the underlying data is incomplete.
- Verify accessibility metadata and avoid falsely representing a route as accessible. Detailed accessibility UX is not a core V1 feature but data limitations must remain transparent.
- Investigate realistic costs and operational dependencies. Prior estimates about RAM, per-query costs and service throughput are hypotheses until measured.

Deliver: verified source inventory, representative pinned data snapshots or reproducible acquisition instructions, coverage and quality report, candidate reuse decision matrix and explicit fare/data uncertainty register.

### Starting external resources (leads, not validated integration commitments)

- [TfL Open Data](https://tfl.gov.uk/info-for/open-data-users/)
- [DfT Bus Open Data Service guidance](https://www.gov.uk/guidance/find-and-use-bus-open-data)
- [Transitland converted London GTFS feed](https://www.transit.land/data/feeds/f-transport~for~london)
- [GB Transit feeds](https://planarnetwork.github.io/gb-transit/feeds/)
- [MOTIS](https://github.com/motis-project/motis)
- [Transitous](https://transitous.org/)
- [OpenTripPlanner](https://www.opentripplanner.org/)

These candidate links were identified during the earlier conversation/review; suitability has not been established. A converted feed can omit required modes, have calendar or licence gaps, or need reconciliation. Reuse is an investigation objective, not a requirement to adopt the first available feed.

## R5 — Dynamic navigation and partial reoptimisation

Relevant requirements: UX-03–07, NAV-01–10.

- Investigate available real-time transit data, typical update latency/coverage, delay and cancellation handling, service identities and mapping scheduled to live events.
- Identify feasible location estimation/navigation mechanisms, GPS limitations (including underground), permission and OS/background behaviour, sensor uncertainty, wrong-vehicle/missed-stop recognition, manual fallback and graceful recovery. Do not promise perfect inference or tracking.
- Model an active group state: people not yet joined, currently together, on different vehicles, separated or arrived; ongoing trip identity, active companion constraints and current location/time uncertainty.
- Determine how a proposed change affects downstream route dependencies. Detect whether only a traveller, a subgroup or a full group needs notice/approval.
- Evaluate alternative/rerouting computation from the accepted current state (including changed data while the user considers a proposal), and what happens when the previous itinerary becomes infeasible while awaiting a response.
- Research whether web vs native platforms can meet the intended navigation capabilities; do not choose a platform solely for convenience without checking tracking feasibility.
- Keep permission/privacy and live data retention decisions for appropriate design stage. Use test/synthetic traces, not private user locations.

Deliver: state and event model candidates, capabilities/limitations matrix, detection/recovery scenarios, proposed consent/affected-member interaction requirements for later product review.

## R6 — Empirical methods and independent validation

Relevant requirements: all, especially OPT-01–14, GRP-12, SCP-06–07.

Investigate evaluation against hard feasibility, meaningful shared improvements, actual individual arrivals, costs and transfer/walk implications. Use synthetic micro-timetables, reproducible data snapshots, external route planners as imperfect references and later pilot journeys. See [08-evaluation-and-roadmap-gates.md](08-evaluation-and-roadmap-gates.md) for proposed evaluation coverage. Research how to calibrate acceptance of detours and grouping from representative decisions, rather than overfitting one commute.

Deliver: proposed benchmark and metric design before implementing a production solver; identify test oracles, realistic scenarios, no-good-shared-route negative cases, robustness checks and performance methodology.

## Starting literature leads

These were surfaced in the previous discovery and independent review; reassess their assumptions, algorithms and applicability to expanded product scope:

- Hrnčíř, Rovatsos and Jakob (2015), [Ridesharing on Timetabled Transport Services: A Multiagent Planning Approach](https://doi.org/10.1080/15472450.2014.941759) ([author manuscript](https://www.pure.ed.ac.uk/ws/files/19995448/jits2012_hrncir.pdf)). A directly relevant prior attempt at jointly planning scheduled public transport travel, with distinct utility/incentive assumptions. Not proof that it solves all Unison requirements.
- Delling, Pajor and Werneck, [Round-Based Public Transit Routing](https://www.microsoft.com/en-us/research/publication/round-based-public-transit-routing/).
- Dibbelt, Pajor, Strasser and Wagner, [Connection Scan Algorithm](https://arxiv.org/abs/1703.05997).

Find other relevant research, including later work, competing approaches, multi-criteria/price-aware methods, time-dependent group or multi-agent routing and coordinated journey optimisation. Do not stop at these seed papers.

## Phase 0 correction register — inspect before treating results as validation

The earlier report and its repository files remain historical evidence, not a product requirement authority. The independent read-only review examined the script and saved summaries; no live TfL query was rerun by the reviewer. Reproduce or correct these before citing Phase 0 as proof.

| Finding from review | Required correction / experiment |
|---|---|
| Script chooses min(journey["duration"]) for the individual baseline, which can exclude initial waiting before a later departure. | Compare absolute arrival from the same query/readiness condition. In the saved trio example the 19:30→19:58 route is earlier than a 19:39→20:04 route despite the latter's shorter reported duration. The three-person shared route was already in individual alternatives; do not present it as an improvement over the true earliest baseline. |
| Orbital option in the saved example reportedly adds four minutes when comparing selected durations, but arrival 20:30 vs 20:17 is 13 minutes later. | Recompute all timing claims using comparable clocks; separate journey duration, waiting and actual arrival. |
| Surrey Quays rail-to-bus stitched candidate has arrival 20:07 and bus departure 20:07, with no verified platform-to-stop buffer. | Treat it as a promising candidate, not a verified improvement or proof of dominance. Add physical interchange validation, route evidence and realistic buffers. |
| Shared prefix logic matches line/boarding names and, in some cases, stop paths; it does not establish exact trip identity or common actual departure. | Match compatible services, timestamps and verified shared segments, supporting differing alight points and true continuous vehicle rides. |
| The script enumerates preselected single split hubs and limited route variants; narrative hierarchical split is not a general hierarchical solver. | Do not claim arbitrary split tree or M→N solver capability. Implement and benchmark separately only after research/roadmap approval. |
| Weak comparison against passive overlap of individually shortest-duration options can overstate gains. | Add a fair baseline that compares existing individual alternatives for compatible vehicle/segments, plus reasonable manual/familiar hub strategies. |
| Processed JSON summaries are not complete original API responses; missing fare data and split-segment fare double-counting are known concerns. | Retain reproducible permitted evidence with timestamps, input snapshots and relevant trip/transfer details; distinguish validated, uncertain and unavailable fare results. |
| Proposals describe exact k=2, restricted subset-DP for smaller groups, k+1 passes, sub-100 ms results and cheap infrastructure as if predictable. | Treat those as candidates/estimates only. Prove assumptions, test actual label/partition/time state complexity, and measure memory/latency and quality up to twelve across the expanded problem. |
| Phase 0 initially frames 1→k and root-to-branch travel, ranks quality-weighted shared time as a major objective and targets smaller groups. | Reframe around this bank's confirmed M→N scope, joining/splitting and balanced efficient coordination; do not canonise unsupported pricing, weights, user toggles, algorithms or platform choices. |

Repository provenance for those findings: [Phase 0 mathematical formulation](../03-mathematical-formulation.md), [technical landscape](../02-feasibility-and-landscape.md), [proposed architecture](../04-proposed-architecture-and-direction.md), [experiment script](../../experiments/01_london_split_point_probe/probe_split_points.py), [saved summary](../../experiments/01_london_split_point_probe/results/latest_summary.json), and [experiment report](../../experiments/01_london_split_point_probe/README.md). These are links relative to the intended repository folder.

## Research synthesis deliverable

Combine R1–R6 into a coherent decision document with recommendation, evidence, unresolved uncertainties, measurable validation gates, alternative paths rejected with reasons and a proposed staged technical roadmap. Identify which questions genuinely require founder choice. Do not begin the entire backend, commit a production architecture or invent empirical evidence as part of a research report.
