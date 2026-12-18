# 06 — Requirements register

This register provides stable identifiers for research and later engineering. Each **C** row is a confirmed product requirement or intent; **F** is future scope; **D** is deliberately deferred. “Confirmed” is not an implementation status. The whole product remains unbuilt at this phase.

Use these identifiers in research questions, technical designs, experiment plans, tests and eventual implementation tasks. Detailed semantics live in the linked document sections. If a requirement is changed, record the decision and rationale in [09-decision-and-traceability-register.md](09-decision-and-traceability-register.md). For quantitative or algorithmic uncertainty, see [07-research-agenda.md](07-research-agenda.md).

## Vision and target

| ID | Status | Requirement | Detail |
|---|---|---|---|
| VIS-01 | C | Build a useful collective travel navigation app; group travel is the defining feature. | [01](01-product-direction.md) |
| VIS-02 | C | Plan efficient complete journeys jointly, not merely detect overlap between independently selected fastest routes. | [01](01-product-direction.md) |
| VIS-03 | C | Convenience, efficient timing, companionship, affordability and practical comfort/safety all matter. | [01](01-product-direction.md) |
| VIS-04 | C | Prefer the best workable journey irrespective of whether it is conventional or unconventional. | [01](01-product-direction.md) |
| VIS-05 | C | Focus initially on London urban travel for couples, friendship groups and other groups, residents and visitors. | [01](01-product-direction.md) |
| VIS-06 | C | Support spontaneous and planned travel, both important. | [01](01-product-direction.md) |
| VIS-07 | C | Useful niche adoption counts as success; mainstream recognition for group travel is the larger ambition. | [01](01-product-direction.md) |
| VIS-08 | C | Use Unison as the product/project name, with brand clearance still open. | [01](01-product-direction.md) |
| VIS-09 | F | Expand geographically after London is proven (Midlands is the next intended broader region). | [05](05-scope-and-release.md) |

## Collective routing

| ID | Status | Requirement | Detail |
|---|---|---|---|
| GRP-01 | C | Shared origin, shared destination. | [02](02-collective-journey-model.md) |
| GRP-02 | C | Shared origin, different destinations. | [02](02-collective-journey-model.md) |
| GRP-03 | C | Different origins, shared destination. | [02](02-collective-journey-model.md) |
| GRP-04 | C | Different origins, different destinations, including mixed shared/different endpoints. | [02](02-collective-journey-model.md) |
| GRP-05 | C | Support collective groups of 2–12 travellers in V1. | [02](02-collective-journey-model.md) |
| GRP-06 | C | Discover feasible intermediate joining points and separation points, not only a predefined hub. | [02](02-collective-journey-model.md) |
| GRP-07 | C | Accommodate synchronized/staggered departures when they let travellers join a shared vehicle/segment efficiently. | [02](02-collective-journey-model.md) |
| GRP-08 | C | Allow subgroups and cascading splits rather than requiring all group members to remain together. | [02](02-collective-journey-model.md) |
| GRP-09 | C | Treat explicitly selected preferred companion travel as a strict requirement, subject to feasibility and agreed relaxation. | [02](02-collective-journey-model.md) |
| GRP-10 | C | Permit deliberate accompaniment to another person's destination with knowingly accepted additional journey time. | [02](02-collective-journey-model.md) |
| GRP-11 | C | Explain infeasible or conflicting strict requirements; allow them to be relaxed rather than silently ignored. | [02](02-collective-journey-model.md) |
| GRP-12 | C | When no worthwhile shared route exists, explain this and offer separate fastest feasible journeys. | [02](02-collective-journey-model.md) |
| GRP-13 | C | Complete the relevant individual route after each separation; consider the destination rather than assuming a nearby major station is enough. | [02](02-collective-journey-model.md) |
| GRP-14 | C | Support groups with different members heading to the same destinations and others to different ones, without forcing one destination for the entire group. | [02](02-collective-journey-model.md) |
| GRP-15 | C | Account for physically feasible boarding, transfer, joining and continuing-on-vehicle movements; give each traveller an actionable itinerary. | [02](02-collective-journey-model.md); [07](07-research-agenda.md) |

## Optimisation and results

| ID | Status | Requirement | Detail |
|---|---|---|---|
| OPT-01 | C | Seek efficient collective journeys; do not maximise shared minutes or individual speed in isolation. | [03](03-optimisation-and-recommendations.md) |
| OPT-02 | C | Consider individual additional delay, sum of journey times and time until the last traveller arrives. | [03](03-optimisation-and-recommendations.md) |
| OPT-03 | C | Accept modest time compromises when they materially improve the shared journey. | [03](03-optimisation-and-recommendations.md) |
| OPT-04 | C | Consider individual fare savings and reasonable cost/time trade-offs; report prices transparently. | [03](03-optimisation-and-recommendations.md) |
| OPT-05 | C | Favour fair distribution of inconvenience when it does not unnecessarily increase overall journey time. | [03](03-optimisation-and-recommendations.md) |
| OPT-06 | C | Prefer practical, less fragmented travel and avoid unnecessary transfers/walking. | [03](03-optimisation-and-recommendations.md) |
| OPT-07 | C | Avoid pointless doubling back or excessive destination detours unless justified by real benefit/explicit accompaniment. | [03](03-optimisation-and-recommendations.md) |
| OPT-08 | C | Distinguish meaningful shared movement from waiting; do not artificially prolong journeys merely to maximise raw shared time. | [03](03-optimisation-and-recommendations.md) |
| OPT-09 | C | Balanced is the default recommendation, with fastest, cheapest and maximum-time-together categories. | [03](03-optimisation-and-recommendations.md) |
| OPT-10 | C | Provide simple presets and automatically recommend a reasonable compromise, with final choice left to travellers. | [03](03-optimisation-and-recommendations.md) |
| OPT-11 | C | Allow expanded alternative itineraries within each category, when useful alternatives exist. | [03](03-optimisation-and-recommendations.md) |
| OPT-12 | C | Explain why results are shown and make relevant shared travel, time, cost and split/join trade-offs transparent. | [03](03-optimisation-and-recommendations.md) |
| OPT-13 | C | Do not routinely display purely individual routes in a useful group result set; keep appropriate separate fastest fallback. | [03](03-optimisation-and-recommendations.md) |
| OPT-14 | C | Rank convenience and companionship without treating one person's nearby stop as the sole goal; consider all actual destinations. | [03](03-optimisation-and-recommendations.md) |

## Parties and navigation

| ID | Status | Requirement | Detail |
|---|---|---|---|
| UX-01 | C | Basic planning is available without an account. | [04](04-party-and-navigation.md) |
| UX-02 | C | One person may plan for the group without other people using the app. | [04](04-party-and-navigation.md) |
| UX-03 | C | Advanced linked/live parties use accounts; the host can invite travellers. | [04](04-party-and-navigation.md) |
| UX-04 | C | Use shared current traveller locations where available and permissioned, and represent different travel goals. | [04](04-party-and-navigation.md) |
| UX-05 | C | Give each linked member personalised and synchronised navigation guidance. | [04](04-party-and-navigation.md) |
| UX-06 | C | After separation, focus individual navigation on the relevant onward journey. | [04](04-party-and-navigation.md) |
| UX-07 | C | Party companions can see progress and estimated arrival after separation. | [04](04-party-and-navigation.md) |
| NAV-01 | C | Interactive map and walking instructions indicating where/how to go. | [04](04-party-and-navigation.md) |
| NAV-02 | C | Show current location and direction where available. | [04](04-party-and-navigation.md) |
| NAV-03 | C | Incorporate live vehicle arrival estimates. | [04](04-party-and-navigation.md) |
| NAV-04 | C | Provide upcoming stop information and instructions at joining/separation points. | [04](04-party-and-navigation.md) |
| NAV-05 | C | Notify before the relevant alighting/separation stop. | [04](04-party-and-navigation.md) |
| NAV-06 | C | Detect wrong vehicle or missed stop where technically reliable. | [04](04-party-and-navigation.md) |
| NAV-07 | C | Show relevant delays/disruptions and enable updated routes. | [04](04-party-and-navigation.md) |
| NAV-08 | C | Provide manual recovery when automatic tracking or location estimation is unavailable/wrong. | [04](04-party-and-navigation.md) |
| NAV-09 | C | Ask before changing a traveller's active journey; reoptimise from their current state when accepted. | [04](04-party-and-navigation.md) |
| NAV-10 | C | Notify and seek approval from affected travellers, including downstream effects on others; affected users can accept or reject. | [04](04-party-and-navigation.md) |

## Release and project approach

| ID | Status | Requirement | Detail |
|---|---|---|---|
| SCP-01 | C | First public London release covers Underground, Overground, Elizabeth line, National Rail, DLR, buses and walking. | [05](05-scope-and-release.md) |
| SCP-02 | C | River services are not necessary for the first public release. Tram coverage is lower priority and tentatively deferrable. | [05](05-scope-and-release.md) |
| SCP-03 | C | Keep group routing the first product focus; live navigation is a desired public beta capability. | [05](05-scope-and-release.md) |
| SCP-04 | C | Internal individual routing is necessary for comparisons, individual legs and honest fallback. | [05](05-scope-and-release.md) |
| SCP-05 | F | Build full standalone individual navigation after the group-routing foundation. | [05](05-scope-and-release.md) |
| SCP-06 | C | Finish product discovery, conduct deeper research, then establish a rigorous roadmap before initiating incremental backend work. | [08](08-evaluation-and-roadmap-gates.md) |
| SCP-07 | C | No exact implementation choice is approved merely because it was suggested in Phase 0. | [07](07-research-agenda.md) |
| SCP-08 | D | Accessibility is not the primary initial product focus; do not claim unknown route accessibility. Further accessibility requirements and interface details remain open. | [05](05-scope-and-release.md) |
| SCP-09 | D | Defer secondary privacy, platform, account-management, history, visual design and commercial choices until they are relevant to architectural/product decisions; adopt permission and data-protection safeguards before production. | [05](05-scope-and-release.md) |

## Interpretation

When two requirements appear to conflict, use the confirmed examples and clarification in [03](03-optimisation-and-recommendations.md) and [09](09-decision-and-traceability-register.md). Explicit companion requirements and feasibility must not be silently overridden by a ranker. A candidate being the fastest individual journey does not make it the default collective recommendation. Where no reasonable collective route exists, GRP-12 takes precedence over the normal group-focused presentation (OPT-13).

Programming language, data schema, service architecture, exact mathematical objective, weighting, search algorithm, runtime SLA and fare engineering strategy are not founder-approved requirements at this stage.
