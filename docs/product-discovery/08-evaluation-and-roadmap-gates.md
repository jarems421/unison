# 08 — Evaluation and roadmap gates

Status: **Proposed evaluation framework** for review and refinement by the independent research phase. The user confirmed research first and an evidence-informed roadmap before backend engineering. This document specifies candidate measures and tests, not an approved algorithm, release schedule, arbitrary accuracy/latency target or final architecture.

## 1. Development sequence

| Stage | Work | Gate / output |
|---|---|---|
| A — Product discovery | Consolidate founder-confirmed direction and identify technical uncertainties. | This bank reviewed as source of truth; open issues distinguish research from deferred UX decisions. |
| B — Deep research | Conduct R1–R6 in [07](07-research-agenda.md), including correction of Phase 0 evidence, existing research and infrastructure comparison. | Evidence-backed recommendations, rejected alternatives, reference datasets, explicit remaining unknowns and evaluation plan. |
| C — Technical roadmap | Synthesise research, choose how to model, ingest and search journeys, specify interfaces, scope and acceptance tests; agree a staged implementation plan. | Founder reviews the full roadmap and unresolved choices before backend development. |
| D — Incremental backend engineering | Validate small deterministic fixtures, implement/assemble an appropriate data and individual routing foundation, validate group cases, expand coverage and scale. | Each approved increment passes its own correctness and empirical gates. |
| E — Navigation and product integration | Real-time state and reoptimisation, party coordination and user-facing navigation. | Demonstrate practical end-to-end operation, permissioned data handling and fallback/recovery. |
| F — London beta and refinement | Evaluate the confirmed group-first London product including required transit modes and intended navigation functionality. | Evidence that recommendations are accurate, useful and responsive; realistic limitations documented. |
| G — Further expansion | Standalone navigation and other UK regions (Midlands intended) once London group value and reliability are established. | Decide using observed needs and data portability. |

The ordering after stage C is a planning outline, not a committed work package schedule. Individual baselines are foundational, while fully polished standalone navigation is not the primary first product goal. A narrower rail-only or 1→2 prototype can be an intermediate validation step; it cannot be misrepresented as support for the complete V1 target.

## 2. Proposed evaluation dimensions

### Feasibility and correctness (hard gate)

- Every traveller reaches the specified endpoint by a temporally and physically valid sequence of walk, wait, board, continue, transfer and alight operations.
- Shared vehicle segments refer to compatible vehicle trips and timestamps, not merely a route/line match.
- Transfer time and last-mile movement are not deleted at artificial split points.
- Explicit companion conditions are respected, or inability to satisfy them is reported; no forced false feasibility.
- Calendar/overnight service transitions are handled according to the data and supported modes.
- No unjustified double-counting of fares or transfer penalties when a traveller stays on a service.
- No fake or unsupported guarantees about accessibility, live position, fares or arrival time.
- A stale or unaccepted reroute cannot silently change an active plan; no traveller is stranded by a recomputation that loses their current service state.

### Comparative timing

For comparable requests and time conditions, measure and report:

- Each person's end-to-end elapsed time and arrival time; distinguish initial waiting, in-vehicle duration, access and onward legs.
- Additional arrival time vs an independently computed individual baseline.
- Combined traveller durations and latest arrival.
- Maximum individual delay, distribution of delays, and fairness trade-offs.
- Shared movement duration, solo portions, per-person shared proportions and actual subgroup co-travel where appropriate.
- Changes, walking and waiting; distinguish uninterrupted travel from fragmentation.

When different departure times are allowed, report both relevant time references and why a planned later departure is useful rather than counting an artificial delay or benefit. Research exact metric definitions before committing to aggregate scores.

### Affordability

- Individual and collective fare estimates and uncertainty.
- Compare like-for-like fare conditions and complete routes; avoid comparing inconsistent price categories.
- Coverage of fare reporting and accuracy where authoritative reference values are available.
- Clearly mark missing fare data, uncertainty and conditional savings instead of fabricating values.

### Recommendation usefulness

- Does the balanced result actually improve useful coordinated travel, not simply inflate co-travel minutes?
- Does it represent reasonable compromise under the founder's example comparisons and additional diverse cases?
- Do fastest, cheapest and maximum-companionship alternatives communicate distinct trade-offs?
- Are there avoidable loops, needless double-backs, artificial waits, unnecessary transfers or dramatically unfair detours?
- Does it explain no-worthwhile-shared-route results and return independent fallback efficiently?
- Are relaxed/unsatisfied strict requirements explained rather than hidden?
- Does selecting a longer accompaniment option knowingly trade time for shared travel rather than silently imposing it?
- Are near-identical alternatives handled sensibly without hiding genuinely faster or cheaper choices?

### Algorithmic and system performance

Measure varied group sizes (including exactly twelve), travel classes, search windows, network sizes, and difficult/infeasible/low-overlap groups. Record:

- Computation and user-perceived latency distribution (including high-percentile cases); cold/warm behaviour.
- Memory and resource cost including group state, labels, real-time overlays and concurrency.
- Candidate/search coverage and quality trade-offs, exact guarantees where mathematically justified or empirical regret vs small exact oracles.
- Accuracy of reconstructed routes, completeness of branches and service identity.
- Scalability from synthetic micro-timetables to pinned London datasets with buses and required rail modes.

No latency number, throughput claim, test count or minimum percentage is fixed until the research has defined a realistic test and acceptance target. The previous Phase 0 figures are not binding release gates.

### Dynamic navigation and recovery

- Trigger scenarios: missed stop, wrong vehicle, missed connection, disruption, changed destination or party membership, loss of location confidence.
- Time-to-detection/alert, false positives and undetected events against controlled traces.
- Recovery from current actual/estimated state; expected vs observed progression.
- Affected-person/subgroup/whole-group determination, consent and no unauthorised route change.
- Recompute after acceptance using the latest location/time and dataset; test stale offers and concurrent change.
- Manual recovery works with unavailable or unreliable tracking.
- Navigation remains clear before meeting, together, and after separation.

Detailed UI tests and policies must follow later product specification, not be guessed here.

## 3. Baselines

Compare against several baselines rather than only the weakest one.

1. **Earliest feasible individual journeys:** Same inputs, comparable readiness/departure and service conditions. This is a timing reference and fallback, not normally the primary consumer option when sharing is useful.
2. **Passive overlap/compatible alternatives:** Assess overlaps among independently obtained useful alternatives, including synchronized vehicle identity, not just one shortest duration route. This is a stronger and fairer collective comparison.
3. **Familiar manual strategy:** Plausible interchange/split/join choices people might use unaided, using the same transfer and fare assumptions.
4. **Small exact oracle:** For micro-timetables, compare the selected algorithm with an exhaustive or independently verified optimisation result under equivalent objectives and constraints.
5. **External planner references:** Use trusted planners for sanity checks of individual itineraries, timings and fare estimates where possible. Their selected alternatives are not mathematical ground truth without equivalent inputs and complete solution evidence.

Keep all comparisons date/time, endpoint and source consistent. Do not declare a group route “faster than the individual optimum” unless it actually demonstrates a mistake in the reference or a difference in constraints. A group route can be preferable without being shorter, and can beat a particular external planner or manually chosen alternative.

## 4. Proposed benchmark coverage

Use public stations or synthetic endpoints, not private residences. Draw cases from multiple corridors, transport modes, times of day, journey lengths and service conditions; include negative/edge scenarios rather than only cherry-picked success stories.

| Family | Example coverage | Requirement |
|---|---|---|
| Origin/destination classes | All four combinations; mixed origins and repeated destinations within a group | GRP-01–04, GRP-14 |
| Scale | 2, 3, 4, 6, 8 and 12 participants; geographically divergent and clustered cases | GRP-05, GRP-08 |
| Joining | Different starting points, same-service boarding downstream, synchronized travel, uncertain/no feasible join | GRP-06–07 |
| Separation | Different alight points on same physical vehicle, cascading splits, pair subgroups | GRP-06, GRP-08, GRP-15 |
| Companion constraints | Optional longer accompaniment, strict pair requirements, incompatible pairs, relaxation required | GRP-09–11 |
| Fallback | No meaningful overlap, opposite directions, trivial short journey, search budget exceeded | GRP-12, OPT-13 |
| Ranking | Founder examples for time, shared travel, fare, fairness; meaningful and near-duplicate alternatives | OPT-01–14 |
| Transfers / modes | Rail→bus and bus→rail buffers, underground/rail interchange, same-vehicle continuation, walk access, corridor substitution | GRP-13, GRP-15, SCP-01 |
| Data | Actual destination vs nearby stops, missing fares, service exceptions, overlapping feeds, overnight or changed services | OPT-04, SCP-01 |
| Live cases | Delay impacts one or many, missed connection, wrong service, uncertain location, consent rejection, stale reroute, party separation | NAV-01–10 |

A representative scenario suite must include held-out/unfavourable examples and distinguish deterministic unit fixtures, pinned empirical datasets and live integration runs. A finite benchmark cannot prove universal optimality; state that limitation and investigate failure distributions.

## 5. Reproducibility and evidence

Before integrating a candidate approach, document the evaluated problem, dataset/source identifiers and versions, time zone/date/service assumptions, parameters, code revision, seeds where randomness is used, environment, exact metric definitions and known limitations. Record both successful and failed examples and avoid selecting favourite scenarios after seeing results. Preserve raw evidence when lawful/permitted and practical, otherwise document processing and retain adequate traceable snapshots. Store bulk feeds and secrets outside Git as repository policy requires.

Use unit tests for timing, feasibility, group membership, fallback and ranking rules on deterministic micro-timetables. Later run comparative tests and error audits on real transport snapshots. Real-world dogfooding should confirm that selected routes are usable, understandable and reliable for actual passengers.

## 6. Product acceptance vs engineering choices

No chosen stack, repo scaffolding, service topology, data model, search method, latency SLA, monetary trade-off coefficient or commercial feature list is approved by this document. Deep research should produce a roadmap with justified acceptance criteria, explicit dependencies, implementation increments, exit tests and opportunities for reuse. A failed evidence gate should prompt revision of the implementation plan or an explicit product discussion rather than quietly narrowing scope.
