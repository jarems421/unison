# Unison — founder-confirmed product discovery bank

**Status:** Product-direction baseline for review, 18 December 2026. The discovery questionnaire is complete for the purpose of commencing research. Engineering has not been authorised by this document.  
**Project:** Unison, London-first collective travel navigation.  
**Purpose:** A durable, navigable source of truth for the next research phase and a basis for subsequently constructing the technical roadmap.

## Read this first

Unison plans efficient journeys for groups, including people with different origins, destinations and departure circumstances. It actively discovers where people can join, travel together, form subgroups and separate, without imposing disproportionate time, cost or inconvenience. It presents a balanced recommendation and useful alternatives, follows journeys as they happen, and proposes revised routes when plans change.

The primary objective is **efficient coordinated travel**, not maximum shared minutes regardless of consequences. A modest increase in travel time or cost can be worthwhile when it materially improves the shared journey; substantial inconvenience should not be introduced merely to increase nominal companionship.

## Authority and use

1. Explicit founder decisions in this bank define product direction. Later explicit decisions supersede earlier provisional preferences.
2. A confirmed product requirement is not evidence that it has been implemented, proven feasible, legally cleared, or benchmarked.
3. Research must resolve technical uncertainties and compare approaches before an implementation roadmap is agreed.
4. Earlier Phase 0 documents, architecture proposals, experiments and ADRs remain useful historical evidence. Their scope and technical conclusions must be reconciled with this bank, not treated as current founder approval.
5. Do not infer implementation decisions from examples. Numerical examples are illustrative preference evidence, not global thresholds or tariff rules.
6. Record any new decision with its rationale, date, status and affected requirements. Where a choice remains open, carry it forward as open rather than silently filling it in.

| Document | Contents |
|---|---|
| [01-product-direction.md](01-product-direction.md) | Vision, audience, value proposition, priorities, success and non-goals |
| [02-collective-journey-model.md](02-collective-journey-model.md) | All origin/destination cases, joining, separation, timing, subgroups, accompaniment and infeasibility |
| [03-optimisation-and-recommendations.md](03-optimisation-and-recommendations.md) | Objectives, ranking preferences, example comparisons, trade-offs, route categories and safeguards |
| [04-party-and-navigation.md](04-party-and-navigation.md) | Guest planning, authenticated parties, live navigation, tracking, disruption recovery and affected-member decisions |
| [05-scope-and-release.md](05-scope-and-release.md) | V1 scope, London transport modes, individual travel, expansion, sequencing constraints and deferred product choices |
| [06-requirements-register.md](06-requirements-register.md) | Traceable, atomic product requirements with status and cross-references |
| [07-research-agenda.md](07-research-agenda.md) | Research assignments, questions, evidence standards and Phase 0 corrections |
| [08-evaluation-and-roadmap-gates.md](08-evaluation-and-roadmap-gates.md) | Proposed validation methodology, release gates and staged decision process |
| [09-decision-and-traceability-register.md](09-decision-and-traceability-register.md) | Founder-answer coverage, decisions that changed, open questions and verification checklist |

## Status vocabulary

- **Confirmed:** Explicitly stated or unambiguously accepted by the founder.
- **Research:** An unresolved technical or quantitative decision; source evidence and/or experiments are required.
- **Proposed:** A suggested method, test, safeguard or development sequence, not yet an approved product or architecture decision.
- **Deferred:** An additional product decision intentionally left for later; it is not a blocker to the present backend research.
- **Future:** A stated longer-term ambition outside the initial core focus.

No user identities, home addresses, private locations or raw location traces are included. Worked examples use fictional travellers, hypothetical numbers or public transport stations used as generic locations.
