# Engineering direction for review

The immediate assignment is a **replayable London corridor test**. Prove that two people can actually follow the recommended plan before optimising response time. No public-release scope change is proposed.

## Proposed boundaries

Use a single research process with replaceable modules initially. Store authorised source files and manifests separately from versioned, read-only timetable indexes. Keep durable product records and temporary location evidence separate. Record graph, live overlay, tariff and preference versions with each result. Cache public network and tariff facts independently of personal journeys. Avoid shared caches keyed by exact home coordinates.

| Interface | Minimum evidence flowing across it |
|---|---|
| Import and reconcile | Feed manifest, licences, validity, source IDs, service-day calls, walking connectors, transfer evidence, run aliases and unresolved conflicts |
| Find journeys | Traveller, readiness, endpoints, constraints, optional required movement, graph version → event paths, alternatives, rejected reasons, limits and provenance |
| Coordinate | Member paths, companion intervals, proposed handovers → compatible plans, coverage, proof or search status and per-person comparison |
| Price and explain | Whole paths and payment assumptions → amounts or ranges, tap requirements, conditions, alternatives and recommendation reasons |
| Observe and repair | Versioned run or traveller event → changed forecasts, affected members, proposal, approvals and validated successor version |

A fully hosted planner is the cheapest integration test for independent comparisons, but its exposed choices can hide the run required by a group. A general local engine plus a collective layer offers reuse if its internal search supports forced movements. A custom integrated solver offers more control and the highest correctness burden. Compare these approaches on the same inputs. Consider a separate routing worker only if native dependencies, memory isolation or measured concurrency justify it.

## Work in dependency order

| Assignment | What to deliver | Evidence required before relying on it |
|---|---|---|
| 1. Reconstruct the corridor | White City to Peckham Rye, Deptford Rail and Deptford Bridge. Include walking and buses at Canada Water and Surrey Quays, stay-seated continuation, an alternative avoiding Zone 1 and a missed connection. Preserve clock, boarding and fare evidence. | Show each person's ordered calls, minimum feasible transfers, same-run proof and downstream arrival against the same readiness. Reject instant rail-to-street transfers. Mark unknown walks for measurement. Changing a companion's split must never charge a continuing rider twice. |
| 2. Test reuse | Run the [engine comparison](02-code-and-reuse.md) on a common dated extract. Include a deliberately later forced run, a short turn, midnight, cancellation and a rider already onboard. | Compare with independent tiny event enumeration. Identify the exact API or internal extension preserving each required choice. Fix mismatches or document unsupported cases before choosing a library. |
| 3. Establish collective quality | Grow from ties and single splits to scheduled joins, mixed origins, subgroup changes and strict escorts. Add synthetic groups through 12 and realistic London cases with sparse and dense opportunity sets. | Reproduce exact tiny-case feasibility and costs. Report missed useful plans against larger bounded searches and separate incompleteness from conflicts. No hidden relaxation. If missing cases concentrate on a shape, target that shape. |
| 4. Test value and cost | Validate tariff events and candidate diversity, compare Balanced and alternative presets in realistic paired choices. | Reconcile every supported price class on reference cases. Display unknowns. Resolve preference trade-offs with actual participants. Show why each proposed compromise helps and whom it costs. |
| 5. Replay real changes | Collect permitted multi-period feeds. Reconcile delayed, missing and conflicting events. Compare partial and full replanning. | Demonstrate stable or explicitly uncertain identity, coherent version handling and recovery after outages. A closed, cancelled or missed leg cannot be silently presented as viable. |
| 6. Validate active journeys | Test independent guest planning, linked accounts and personal guidance, offline recovery, battery, approval races and status sharing with volunteers. | Each affected person receives a timely, correct instruction or an actionable fallback. Replay rejected and stale proposals. Test real devices before making a platform choice. |
| 7. Qualify London coverage | Evaluate bus, Underground, Overground, Elizabeth line, DLR, National Rail and walking across held-out districts, weekends, late nights and disruptions. Trial service operation under representative load. | Document coverage holes, source rights and quotas, measured user tolerance, latency percentiles, memory during refresh, outage behaviour, cost and rollback. Resolve high-impact gaps before claiming coverage. |

Keep public river support deferred and tram scope open. Reuse individual searches for baselines, onward legs and fallbacks. Standalone solo navigation remains later product work. After London, repeat the supply, fare and transfer audit in a Midlands corridor. Common UK formats reduce some import work without establishing local coverage.

## First handoff

Give the next engineer [the split sensitivity table](09-evaluation.md), [source register](03-london-data.md), [fare tests](05-fares.md) and [the experiment directory](../../experiments/02_collective_checks/README.md). Request a small test fixture with timed event traces, a comparison against separately planned journeys, and a report of which conclusions survive changing the walking assumptions. Stop the assignment at evidence for the engine decision. Leave production UI, account infrastructure, a complete tariff engine and language migration for later decisions.
