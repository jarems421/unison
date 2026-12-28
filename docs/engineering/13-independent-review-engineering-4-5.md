# Independent Engineering 4.5 review

20 December 2026 · engineering/collective-refinement at 865f1fb · [validation and reproduction](../../experiments/18_independent_review/README.md)

**Proceed after specific targeted fixes. Hold passenger use of the current build.** The first trial should compare scheduled group choices, with staff oversight, consenting adults, public stations and no reliance on the app for safe delivery or live navigation. Integration work on that boundary can start now. Keep the collective search and the Python reference. A new solver phase would miss the defects that matter most.

I used the [roadmap](../../ROADMAP.md), engineering reports and reviews 01–08, [plan](09-engineering-4-5-plan.md), [protocol](10-engineering-4-5-validation.md), [report](12-engineering-4-5-report.md), research 12–15 and Experiments 14–17 as context. The release criterion is a truthful, feasible proposal with explicit uncertainty and consent. A missed trade-off is tolerable in bounded search. A false promise or impossibility claim fails that criterion.

## Critical findings and closure plan for Claude

Close C1–C5 in order before enrolling passengers. Each restriction below is an acceptable first release fix if enforced server-side and tested end to end. Do not silently downgrade a request. The [audit](../../experiments/18_independent_review/audit.py) prints each counterexample against the reviewed revision.

### C1 · One escort can be promised to two places at once

The two-delivery fixture has A, B and C alight at Y at 300. B and C must reach distinct stops Z and V at 420. A gets one 240-second out-and-back action, then boards U at 600. Both strict locks pass, the planner returns ok, and the independent oracle reports one admissible outcome. Even walking back from the first stop leaves no time for the second appointment.

In routing/collective.py (_satisfies_constraint), validation.py (contract_problems) and tests/oracle_events.py (admissible), duration stands in for the destination. Each lock independently consumes the same action. Equal egress times can also conceal different doors. A forward walk alone supplies no evidence of a reverse walk.

**First release** reject delivery requests explicitly. For restoration, bind the escort action to a recipient, destination and timed outward and return paths. Check compatibility across all locks independently in replay and the oracle. Test the two-stop collision, identical durations at different doors, one-way return, a valid shared destination and a later onward boarding. Require the projected action to identify whom to accompany and where. Keep final ride and station handoff distinct.

### C2 · A reachable person can be declared unreachable

The linked fixture reaches W at 900. Supply W twice with egress times 0 and 7,000. Last value 0 gives ok. Last value 7,000 gives unreachable_traveller inside the 7,200-second horizon. Both inputs include the direct arrival. The destination dict in routing/collective.py overwrites the first option and _validate_request accepts both orders. The oracle adapter only constructs one destination.

Reject duplicate stop IDs on each side of each request before computing bounds, or consistently canonicalise equivalent access points across search, replay and comparisons. Require both permutations to give the same answer or unsupported_request, never a proof. Test duplicated origins, unknown stops, invalid IDs, booleans, negative and out-of-range times, stale onboard calls and window endpoints at the API boundary. Restrict planner knobs to server-owned values.

### C3 · Consent misses a changed split

In the earlier-split probe A stays on T, B changes destination from Z to Y and their split moves from 1,200 to 600. Only B is pending. B's approval applies the change. In replanning.py, _companions compares sets of names and _future compares only the rider's own vehicle legs. A loses ten minutes and receives a different coordination instruction. Version and snapshot checks alone cannot identify the consenting group.

Disable active-plan mutation for the trial. Before enabling it, compare dated shared intervals, joins, splits, duties and walking actions. Bind approvals to an authenticated group, exact proposal, base revision and actual index generation. Require both A and B here. Test simultaneous proposals, refusal, withdrawal, stale approval, changed snapshot and lost position. Preserve the previous plan on failure and offer manual recovery. Never infer consent from a missing response.

### C4 · The consumer can lose coordination instructions and lock context

In the through fixture the event list correctly splits B at Y on T at 300 and joins C on U at 320. A's traveller view only says stay seated between boarding and alighting. In projection._actions the strict interior time checks exclude both boundary events. The stay-seated branch ignores ev_join. The vehicle instruction is correct but the person cannot see the handover of company. The adapter checks events upstream of this loss.

Both views accept constraints separately with an empty default. The delivery probe's default traveller view therefore omits the requirements. Separate options carry a generic label without a required relaxation decision. Organiser requirements omit measure, and organiser_view omits service date and category notes.

Bind views to the original request, include the date, snapshot, exact action order, lock measure, recipient, scope of search, fare basis and limitations. Derive companion actions from call identity and role, including equal-clock and linked boundaries. Test both views against the two events above, repeated stops, division/join, simultaneous board/alight and onboard starts. Suppress affected plans until representable. Never activate a separate fallback under a lock. Test missing category, stopped search and proof-ineligible results as distinct responses.

### C5 · A dated graph and cooperative worker need a trial boundary

The local graph is for 18 December, 17:00–24:00. It cannot support today's travel. The clock check in collective.py cannot establish the service date. Use a fresh graph with pinned inputs, validity and fare dates, local service-day conversion, a covered request horizon and a defined expiry. Pin one version through response and approval. Exercise midnight, partial refresh, expired data and rollback with in-flight work. Refuse stale requests. Show scheduled times, walk and interchange provenance, spare seconds and explicit warnings. Experiment 17 reports only 3/22 Balanced groups survived a fixed +60 s change shock. This measures sensitivity, not observed failure probability.

Run a bounded queue with an immediate pending response, expiry including queue time, explicit incomplete status and no late publication. Measure actual resident memory, queue delay, service latency, stopped stage, cancellation lag, replay failures, generation age and unknown fare share without location traces. Stress saturation, disconnects and failed refresh on the target host. Reserve room for old and new graphs plus measured job peaks and OS overhead. Reject overload before starting work.

If using native cancellation, fix the race first. Budget.cancel writes a ctypes byte while native/unison_dp.rs reads *cancel without synchronization. [CDLL releases the GIL](https://docs.python.org/3.13/library/ctypes.html#ctypes.CDLL) and [Rust defines data races as undefined behaviour](https://doc.rust-lang.org/reference/behavior-considered-undefined.html). This is a code finding, with no observed crash. Use an owned native atomic token with synchronized setter and lifetime management, or disable native execution for the trial. Stress cancellation during registration, copying, expansion and sorting. Require bounded overrun and no partial result. Test on Linux before relying on native latency.

## Disposition of F1–F10

| Prior finding | Independent assessment |
|---|---|
| F1 | Equal-clock dependency ordering, cycle refusal and window guards address the original defect. The 27-case convergence check agrees. C2 defeats a broader negative claim before the scan. |
| F2 | Ride roles and vehicle-specific events repair the underlying false alight. C4 remains after replay. |
| F3 | Distinct lock modes, validation and alight checks improve the original contract. C1 and C3 prevent a general guarantee. |
| F4 | Pair continuity survives membership changes and through links. The tests distinguish relay from continuity. A set of companions still loses timing in replanning. |
| F5 | Product dominance separates unknown prices and content ties. Algebra and order tests address the relation itself. An omitted option cannot be recovered by Pareto filtering. |
| F6 | decision_fare and per-person pessimistic imputation are exercised by approximation perturbations. A missing fare still limits the meaning of Cheapest. |
| F7 | Comparator evidence, repricing, replay and field corruption tests protect internal comparisons. They cannot validate caller-supplied requirements or generated UI actions. |
| F8 | G21 and G20 recover material options. Bounded candidate generation still loses useful alternatives below. |
| F9 | Injected stage clocks and final checks improve reporting. Native cancellation, unpolled copying, beam sorting and process memory sampling preclude a hard deadline guarantee. |
| F10 | Onboard interval checks, history-specific exclusions and full action keys address the reported cases. Fixed two-prefix and projection tests are useful evidence within the tested continuation rules. Repeated splits and rejoins remain heuristic. |

## Important · Before public beta

**I1 · Quality and presentation.** Keep provisional weights unchanged. In recommendations.py Fastest minimises total extra arrival time before worst delay and completion. Maximum maximises accompanied person-seconds before full-party time and continuity. Two people riding for ten minutes contribute twenty person-minutes. Cheapest minimises the known group total among eligible found options. Balanced trades sharing against individual costs, with a documented expected preference disagreement. Show each rider's leave and arrival times versus separate travel, changes, walking, fragile margins, company intervals and decision-grade price differences. Preserve unknowns and withheld savings. Explain estimates and avoid cheapest-on-network claims. Ask which lost trade-offs people actually prefer.

The eight in the summary are **six Engineering 4 registry category entries plus two blind entries** in the report's witness table. The report separately counts six Engineering 3 entries. Badges can share one plan. B09 has three unreconstructed entries. The narrative list mixes controls and cannot identify eight distinct discarded journeys. Save a per-source action-key verdict in witness_check.py, including gate rejection, dominated, retained, missing and unevaluable. Recheck equal outcomes separately from identical actions.

| Case | Evidence and practical consequence |
|---|---|
| G21 | Rerun retains the 3,540 witness. Both Balanced and Fastest improve from 2,700 with 180 total delay to 3,660 with zero delay. A takes the Jubilee connection and C changes chain. Earlier Cheapest passes but loses its slot. Current 7,176 versus 5,676 at equal arrivals costs two extra changes and up to 116 s earlier departure. Earlier Maximum 8,040 is also valid. Current 10,088 has 4,875 total delay. |
| G20 | Siblings outside the cap and coordinated call changes recover 1,200 continuous seconds for Balanced and Fastest at 41 total delay. Maximum gains 180 accompanied seconds but loses 806 continuous seconds and adds 761 total delay. That is a real lost choice. |
| G19, G30 | The older 4,860 and 4,320 chains exceed current 4,560 and 4,200. These are objective losses against Engineering 3 even though G30 improves over Engineering 4. The report attributes G19 to B's missing chain. |
| G22 | Maximum gains 1,344 at 1,080 extra total delay. Balanced/Fastest gain 192, while recorded continuity falls from 2,287 to 1,718. Both controls have identical arrivals and first boarding for C and H. The report's longer-journey explanation needs a specific comparator. Continuity definitions changed. |
| G24 | Maximum gains 5,749 at 6,311 additional total delay. Cheapest saves 85p across the group with 671 more seconds of delay. |
| B03, B15 | Maximum gains 1,440 and 4,680 respectively for 2,220 and 404 additional total delay. B03 keeps the same group price. Some groups will prefer the old option. |

These comparisons use seconds and the Engineering 4 ledger unless stated. G28 Maximum rises 2,400 to 4,200 at equal total delay. G23 Balanced cuts total delay from 2,235 to 102 while losing 2,948 accompanied seconds. Aggregate gains do not show unanimous benefit. No evidence here warrants widening every menu.

**I2 · Oracle coverage.** Add reachable, low-branching 5–12 person cases with known products, separate origins, overlapping continuous locks, two transfers, directed prohibitions and timed link boundaries. Extend scenario_adapter.py to multiple access points and projected actions. Test oracle rejection of C1 independently before changing search. Preserve existing pools. Include mutation tests for each new rule in Experiment 07. Require zero unsafe results and report recall separately.

**I3 · Deployment.** Harden native_dp.py loading and validate row lengths, integer ranges and aggregate bounds before copying. Test missing, malformed and wrong-ABI libraries in isolation. A missing file falls back, whereas a CDLL or symbol exception escapes _load on first use. Add target Linux build, startup parity check, deterministic replay and mixed-load soak tests. On Linux budget.py reads peak RSS, so a transient high-water mark may reject subsequent work. Use current worker memory and container limits for admission.

## Minor and deferred

**Minor M1** Publish nearest-rank and conventional medians explicitly, record the native binary digest and distinguish attempts from unique outcomes. **Deferred D1** Additional Rust ports, broader repeated-rejoin search and preference tuning need measured bottlenecks or user evidence. Public navigation additionally needs validated walking paths, reliable live state, disruption recovery and observed transfer and fare accuracy. Those are outside a supervised schedule comparison.

**Decision** Proceed after C1–C5 have enforceable guards and passing acceptance tests. Until then keep activity to internal simulation.
