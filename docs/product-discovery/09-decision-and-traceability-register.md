# 09 — Decision and traceability register

Status date: 18 December 2026. This bank synthesises the founder's discovery answers in the conversation, not an AI-generated replacement for them. Wording is normalised and examples anonymised for this public repository. No product decision from an unanswered questionnaire item has been treated as confirmed.

## 1. Source conversation coverage

The following mapping preserves the substantive answered topics and their target sections/requirement families, including later corrections. Round numbering follows the discovery discussion, not the original 120-item questionnaire enumeration.

| Source / answered topic | Recorded decision | Trace |
|---|---|---|
| Initial idea and seed examples | Shared journeys for friends/couples with different homes, sensible shared route and separation, alternative routes, minimise unreasonable extra travel and unnecessary fares/walking. | 01, 02, 03; VIS-01–04, GRP-02, OPT-01–08 |
| Initial conversation: geographic focus | Start with London, make it work well, then Midlands; not immediate general transport clone. | 01, 05; VIS-05, VIS-09, SCP-03 |
| Initial conversation: individual routing | Group capability first; individual travel is a natural later reuse and useful for fallback. | 01, 05; SCP-03–05 |
| Initial conversation: live navigation | Live tracking, wrong stop/vehicle, delays; adapt to actual position rather than static directions. | 04; NAV-01–10 |
| Name discussion | Unison chosen for meaning of moving together; repo already public. | 01; VIS-08 |
| Discovery workflow request | Agree vision first, consolidate Markdown, undertake deep independent research, map full roadmap, then incrementally begin backend engineering. | 07, 08; SCP-06–07 |
| Round 1, Q1–6: purpose, position, priorities, novelty and success | Navigation focused on all useful group travel; later standalone individual mode; convenience/companionship/safety/cost; most sensible route, not novelty; niche utility counts, mainstream group-platform ambition; no additional explicit non-goal beyond avoiding a poor app. | 01, 03; VIS-01–04, VIS-07, OPT-01 |
| Round 1, Q7–12: audience, timing, guests, navigation, scope | Couples/friends most important, other groups included; spontaneous and planned equal; residents and tourists; one person may plan; linked participants later get their individual live directions; accessibility not primary V1 focus; urban London first. | 01, 04, 05; VIS-05–06, UX-01–06, SCP-08 |
| Round 1, Q13–18: objective, group/subgroup, shared quality, stops, backtracking | Maximise convenience/efficiency rather than companionship regardless of delay; whole-group vs smaller subgroup choice depends on journey; distinguish waiting from actual movement; uninterrupted preferred if modest time difference; sensible stations for all, not arbitrarily favouring someone's doorstep; avoid doubling back unless genuine time saving. | 02, 03; GRP-08, GRP-13, OPT-01, OPT-06–08, OPT-14 |
| Round 1, Q19–22: result choices and examples | Explain when no worthwhile shared journey; recommend alternatives with individual times/fares/trade-offs; initially preferred no-delay 25 shared minutes over a 14-minute delay for longer companionship; system chooses recommendation, user chooses route. | 02, 03; GRP-12, OPT-02–04, OPT-09–13 |
| Round 2, Q1: speed/togetherness clarification | A fully separate journey is not the desired regular answer; original hypothetical delay/total-time distinction was misunderstood, then explicitly corrected in Round 3. Want near-optimal joint end-to-end journeys leaving small solo legs. | 03; OPT-01–03, OPT-13 |
| Round 2, Q2–4: fairness, controls, cost | Favour fairness only without unnecessary aggregate time; simple presets; prefer £2.20/50 min over £3.10/45 min given comparable group usefulness, with faster option below. | 03; OPT-04–05, OPT-09–11 |
| Round 2, Q5: journey classes | All four origin/destination patterns required in V1, not just dispersal. | 02, 05; GRP-01–04, GRP-14 |
| Round 2, Q6: earlier separation, later joining | Earlier separation at a stop plus intermediate joining/staggered departure when it helps synchronize a shared route. | 02; GRP-06–07 |
| Round 2, Q7: subgroups and size | Subgroups/pairs useful; cap at 12 in V1. | 02, 05; GRP-05, GRP-08 |
| Round 2, Q8: explicit accompaniment and preferred companion | Ability to select the particular person to accompany, accepting additional time on a chosen route. | 02, 03; GRP-09–10 |
| Round 2, Q9: dynamic approval | Ask before reoptimising; use current position/time when accepted. | 04; NAV-09 |
| Round 2, Q10: accounts | No account to plan manually for friends; accounts necessary for advanced linked parties. | 04; UX-01–03 |
| Round 3, Q1: corrected preference comparison | With 40-minute independent journeys, prefer a 45-minute journey with 40 minutes together over 42-minute journey with 30 together; B may appear; don't routinely show separate A if shared option worthwhile. | 03; OPT-01–03, OPT-13 |
| Round 3, Q2: timing objective | Combine sum of group journey durations, time until last arrival and individual delays; all matter. | 03; OPT-02 |
| Round 3, Q3: recommendations | Balanced default; fastest, cheapest, maximum time together, expandable alternatives for each. | 03; OPT-09–12 |
| Round 3, Q4: timing clarification | Not generic optimisation of an unavailable friend who is ready later; sync departure at intermediate platform where their friend's train will arrive. Planning ahead remains important; detailed scheduling constraints not answered. | 02; GRP-07 |
| Round 3, Q5: companionship constraint | Explicit selected companion is a strict requirement (founder clarified after saying strong preference). | 02; GRP-09, GRP-11 |
| Round 3, Q6: group/party flow | Host invites travellers; live position available for coordination where permissioned; members may travel to shared or differing destinations; smaller selected companion groups within larger group. | 02, 04; GRP-08–09, GRP-14, UX-03–05 |
| Round 3, Q7: after separation | Can continue seeing journey progress and estimated arrival; personal directions focus on own journey. | 04; UX-06–07 |
| Round 3, Q8: reroute governance | Every affected person can accept/reject; only impacted members prompted if rest unaffected; whole group notified if proposed change has consequences for all. | 04; NAV-09–10 |
| Round 3, Q9: navigation | All eight proposed navigation capabilities desired. | 04, 05; NAV-01–08 |
| Round 3, Q10: first-release modes | Underground, Overground, Elizabeth line, National Rail, DLR, buses and walking; no need for river; trams maybe removed; mode exclusion options not answered. | 05; SCP-01–02 |
| Final clarification: no viable shared route | Explain no worthwhile shared route and then offer fastest separate journeys to each person's endpoint as a conventional planner would. | 02, 03; GRP-12, OPT-13 |
| Final clarification: conflicting requirements | Explain conflict and let people relax requirements. | 02; GRP-11 |
| User halted further questionnaire | Secondary privacy/UI/account details not worth resolving before research; preserve as deferred, don't manufacture answers. | 05; SCP-09 |
| Delivery choice | Deliver the bank into a new documentation branch, leaving main/implementation unchanged for review. | README; SCP-06 |

## 2. Decision precedence and reconciliation

| Decision | Previous interpretation / proposal | Current authority |
|---|---|---|
| Product objective | Maximise companionship/quality-weighted shared time, potentially under fixed detour limits. | Balanced, efficient collective travel. Small compromises for meaningful shared benefit and affordability are reasonable. Formal weights and limits are research. |
| Independent fastest routes | Early examples said fastest should always be prioritised; a later table confused zero delay with zero travel time. | Clarified preference examples show useful sharing can justify modest delays. Separate fastest routes are a baseline/fallback, not the automatic default when worthwhile shared options are present. |
| Display individual routes | Founder didn't want purely individual options routinely listed and noted a very short trip exception. | Latest explicit answer: explain when no worthwhile shared route exists and offer fastest separate routes. No universal minimum-duration rule is set. |
| Relevant topology | Carbon's fixed common-origin 1→k rooted split tree. | All four origin/destination patterns, joining as well as splitting, staggered synchronization and multiple subgroups. |
| Group size | Phase 0 candidate methods for small groups up to 5/6; prior report suggested clustering for larger groups. | V1 target up to 12; technical approach to reach that scope is not selected. |
| Accompaniment | Hypothetical soft safety preference or special mode. | Explicit strict companion constraints when selected, deliberate longer accompaniment, visible conflict and relaxation. |
| Mode quality | Carbon suggested fixed weights favouring particular modes and penalising social friction. | Founder values meaningful travelling over mere waiting and continuity when practical; precise weights unapproved. |
| Fare/time | Purely fastest routing or fixed fare rules. | Balance affordability against time; £0.90 cheaper for five more minutes was preferred in one example. Calibrate, do not universalise. |
| Destination precision | A specific station cluster and on-device privacy implementation proposed. | Efficient route to actual destinations with appropriate access and station choice; precise privacy, address storage and implementation decisions deferred. |
| Timing constraints | General scheduling with earliest departure/latest arrival proposed in questionnaire. | Confirm useful joining-time synchronization; planned travel matters; detailed user time-window input semantics not confirmed. |
| Routing changes | Automatic correction or host-led update. | Affected travellers approve before a change; recalc from actual current state; downstream group effects are relevant. |
| Platform and navigation | PWA first, minimal manual check-in before later live assistance proposed. | Live navigation capability target belongs in first public beta; platform decision and implementation phasing are research/deferred. |
| Transport modes | Rail-first initial implementation proposal; incomplete bus support. | Buses essential to full public London scope; rail-only experiments permitted as narrower tests. Trams tentative, river services not necessary initially. |
| Architecture and speed | Python→Rust, particular subset-DP, data conversion plan, predictive performance and costs proposed. | Research must compare approaches and reuse, correct evidence and establish realistic validation targets; not approved. |

## 3. Open decisions register

### Research-owned (before implementation roadmap)

| ID | Open decision | Research |
|---|---|---|
| OPEN-R01 | Mathematical representation of generalised collective journeys, timing and strict companions | R1 |
| OPEN-R02 | Balanced trade-off function, thresholds and explanation; no useful shared route definition | R2 |
| OPEN-R03 | Algorithm selection, exactness/approximation, scalability to 12 | R3 |
| OPEN-R04 | Data providers, actual London coverage, transfer modelling, reuse and global portability | R4 |
| OPEN-R05 | Reliable fare estimation, uncertainty and integration costs | R4 |
| OPEN-R06 | Active state, tracking/deviation detection, realtime updates, partial reoptimisation | R5 |
| OPEN-R07 | Fair evaluation baselines, benchmark suite, measurable quality and runtime gates | R6 |
| OPEN-R08 | Defensible phased architecture and engineering roadmap once research is synthesised | R1–R6 |

### Product-owned when needed (intentionally deferred)

- Native vs PWA, interaction/navigation layouts, exact fields in summary versus expanded results.
- Detailed availability windows, arrive-by controls, repeated joining after splitting, mode exclusion and specific timing/cost constraints.
- Conflicting preferred companion requests, invitation acceptance/rejection UX, group membership changes, vote/timeout resolution when affected travellers disagree.
- Exact location/address disclosure, party sharing permissions, retention/expiry and account/guest membership design; consent and security are necessary before deployment.
- Saved locations, favourites, travel history, user notifications beyond the confirmed core navigation capability.
- Accessibility details, comfort/safety preference controls, non-required mode inclusion, travel beyond London and release platform.
- Brand clearance, monetisation, rollout dates, detailed commercial objectives.

These items do not reopen the confirmed product direction or block research. Unknown/unsupported capabilities should remain transparent.

## 4. Review and changes

Before adding new instructions or changing scope, update the relevant canonical document and stable requirement ID, record why the decision changed, check examples for contradictions and identify affected research/implementation gates. Keep original experimental files and proposed architectures available as historical artifacts, labelled appropriately. Do not claim that tests, implementations, legal clearance or live-data verification were performed merely by creating this bank.

Verification passes for this bank:
1. Coverage of every substantive answered round and the final clarifications, including earlier relevant vision.
2. Cross-document consistency and precedence (especially balanced default, 2–12, four patterns, strict companionship, fallback, consent and London coverage).
3. Confirmed versus proposed/research/deferred separation; no accidental invention of unapproved algorithm, fare rule, platform, weights or threshold.
4. Structure and link integrity, stable requirement identifiers and research/evaluation traceability.
5. Public-repository hygiene and final read-through; no personal names, residential details, keys or location traces, no production code, no unverified implementation claims.

This checklist describes the review protocol; it is not evidence that a transport algorithm has been implemented or validated.
