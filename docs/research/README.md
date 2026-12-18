# Unison research bank

18 December 2026 · [Product decisions](../product-discovery/09-decision-and-traceability-register.md) · [Reproduce the experiments](../../experiments/02_collective_checks/README.md) · [Start the first engineering assignment](11-roadmap.md)

**Start with the journey, then choose the engine.** In the White City example, travelling another stop together can work for the person staying on the train. The other person's outcome depends on the walk to the bus and the exact destination. The first prototype should be able to show both outcomes and admit when it cannot verify a change.

## Reading guide and research register

All twelve stages have a written investigation. The evidence column describes what was actually checked. Each chapter links to its primary sources, code or measurements. This bank supplements [product discovery](../product-discovery/06-requirements-register.md) at [7774e54](https://github.com/jarems421/unison/tree/7774e540a8993350d02156baeec8ad4e784ad32f). Technical proposals remain open for review.

| Stage and question | Evidence | Remaining uncertainty |
|---|---|---|
| [00 · What did Carbon prove?](00-audit.md) | Repeated 53 requests and recomputed 45 traveller outcomes | Actual journeys and platform movements |
| [01 · How do individual paths relate?](01-literature-and-model.md) | Literature, formulation and counterexamples | OPEN-R01, interval for strict companionship and repeated reunions |
| [02 · What can we reuse?](02-code-and-reuse.md) | [Pinned implementation files](code-pins.md) | OPEN-R03/04, runnable engine comparison |
| [03 · What data exists?](03-london-data.md) | Downloads, schema inspection, border stop reconciliation | OPEN-R04, rights, active service and transfer validation |
| [04 · What is genuinely live?](04-live-data.md) | Three overnight sweeps, ETA revisions and service ID checks | OPEN-R06, daytime match accuracy and rail access |
| [05 · What can we quote?](05-fares.md) | Official rules and selected route-specific quotes | OPEN-R05, complete tariff coverage and traveller state |
| [06 · Which searches are defensible?](06-solvers.md) | Algorithm comparison and restricted exact recurrence | OPEN-R03, large movement sets and joint search |
| [07 · What makes a useful recommendation?](07-recommendations.md) | Derived preference contradiction and validation design | OPEN-R02, user choices and acceptable compromises |
| [08 · How should navigation react?](08-navigation.md) | Platform evidence and proposed recovery rules | OPEN-R06, device and consent tests |
| [09 · What did trials show?](09-evaluation.md) | 1,170 dated rail requests, eight settings, synthetic groups 2–12 | OPEN-R07, multimodal and live field validation |
| [10 · Which claims survive?](10-synthesis.md) | Cross-checks, competing explanations and reversal conditions | Check findings on independent services and days |
| [11 · What should we build first?](11-roadmap.md) | Conditional architecture and engineering gates | OPEN-R08, approve choices only as tests justify them |

## How to use the evidence

* A measured count describes the linked snapshot, sample or program. An official specification describes a provider or platform contract. Neither establishes full London performance.
* A derivation is conditional on its stated model. A proposed decision is an experiment to run until evidence supports adoption. The founder-confirmed scope takes precedence over earlier technical assumptions.
* Preserve negative results and update this register when a new study changes a conclusion. Record the dated input, comparator, excluded cases, decision affected and what remains unresolved. Keep provider payloads, credentials and personal traces outside the public repository.

For a quick read, start with [the two London examples](09-evaluation.md), then [the corrections](10-synthesis.md) and [roadmap](11-roadmap.md).
