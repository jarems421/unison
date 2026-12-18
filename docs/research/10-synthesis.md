# Decisions after challenging the evidence

18 December 2026 · Technical recommendations for review. The [product register](../product-discovery/06-requirements-register.md) remains authoritative.

**The core opportunity is coordination under real travel constraints.** One phone can identify the same train, tell a second traveller when to leave, preserve an onward ride and explain whether staying another stop is worth the walk. The biggest threat is a plausible plan which cannot be followed. The second is adding complexity without helping more people than good individual tools plus a little coordination.

## Review of Phase 0

| Earlier proposition | Judgement and consequence |
|---|---|
| Shared corridors, escort and later splits can help | Retain as hypotheses. [London results](09-evaluation.md) show opportunities hidden by independent truncation. Most shared cases in the tested 5/5 setting already have an earliest-arrival solution. Start by recovering ties. Measure incremental value beyond that. |
| Surrey Quays dominates Canada Water and some stitched journeys beat the fastest possible baseline | Withdraw generalisation. A different buffer changes the result. A negative delay against returned options indicates a weaker baseline or incompatible legs. [Audit](00-audit.md). |
| Combine independent planner calls at every stop | Reject as primary search. Transfer, timing and through-service state are lost. Keep the API as external evidence and for focused comparisons. A short request series cannot bound all provider architectures. |
| Generalise a directed tree to every journey | Retain a specialised split solver. [Crossing companions](01-literature-and-model.md) violate nested branches. Test a path model with common events for mixed origins, even if repeated reunion is never offered. |
| A small number of scans implies under 100 ms, 150–350 MB and a £15–£30 server handling 40–100 group requests per second | Unsupported. [Combination work](06-solvers.md) depends on retained labels, temporal states and constraints. Even 100 ms of CPU per query, if true, implies four to ten fully occupied core equivalents at those rates before overhead. Wall time and CPU must be measured separately. Include indexing, update copies, walking, logging and availability. |
| A canonical GTFS conversion and station files solve London ingestion | Use exchange formats where loss tests pass. [Actual files](03-london-data.md) exposed dated releases, missing stops, station-only exports and incomplete transfer timing. Keep source keys and directed pathways. |
| Fare totals and accepted live predictions can be filled in later | Design their state now. [Prices](05-fares.md) depend on route and history. [Live trips](04-live-data.md) failed a simple identity join. Defer unsupported precision. |
| Use a fixed shared-time score, choose Rust and start with a PWA | [Founder cases](07-recommendations.md) constrain simple scores. Profile engines before a rewrite. Test screen-off [navigation](08-navigation.md) separately from link sharing. |

## What could overturn the plan?

* If coordinated fastest ties cover virtually all user-preferred outcomes in a broader study, keep the simpler search for those cases. If escort and late-join cases repeatedly fail despite diverse menus, invest in integrated search for those cases.
* If licensed feeds cannot preserve stable run identity, compare a supplier with through-run support against custom matching. Limit uncertain advice to stop predictions while the evidence gap remains.
* If groups repeatedly reject the best numeric option, inspect unmodelled transfer effort, perceived reliability and who bears the cost before changing weights. A missed last connection can outweigh a small gain in shared minutes.
* If independent engine validation finds timetable defects, fix ingestion before using optimisation comparisons to choose a solver. Two systems built on the same feed can agree on the same error.

Established techniques cover single-person timetable searches, transfer graphs, event replay and constrained selection. Adaptation is required for London service identities, tariff eligibility and uncertain live evidence. The strongest opportunity for original work is in preserving socially valuable alternatives during pruning, explaining why groups should split and repairing only the affected plans. No claim of scientific novelty or absence of competing products follows from this review.
