# Instructions for AI Development Agents (`AGENTS.md`)

When operating in this repository, adhere strictly to the following rules:

## 1. Phase Awareness & Scope Discipline

- Check [`ROADMAP.md`](ROADMAP.md) and [`docs/04-proposed-architecture-and-direction.md`](docs/04-proposed-architecture-and-direction.md) before introducing new modules or dependencies.
- Do **not** scaffold speculative microservices, premature frontend boilerplate, unused database schemas, or heavy dependency trees ahead of the current phase.
- Keep **collective / shared journey optimisation (`1 -> N` and hierarchical group splitting)** at the centre of every design decision. Do not dilute focus into building a generic `1 -> 1` transit app clone.

## 2. Privacy, Security & Secret Hygiene

- **Secrets:** Never commit `.env` files, API keys (`TFL_APP_KEY`, `BODS_API_KEY`, `RAIL_DATA_API_KEY`), or credentials. Load all keys exclusively from environment variables.
- **Personal Locations:** Never record or commit real personal home addresses, residential postcodes, or private user location traces in code comments, documentation, commit messages, or test fixtures. Frame all examples impersonally using public transit stations or synthetic coordinates.
- **Bulk Transit Feeds:** Do not commit raw GTFS, TransXChange (`.xml`), CIF, or OpenStreetMap (`.osm.pbf`) archives to Git. Store downloaded feeds under gitignored `data/raw/` and `data/processed/` paths and provide deterministic download/build scripts instead.

## 3. Technical & Algorithmic Standards

- **Separate Fact From Assumption:** Whenever documenting benchmarks, API behaviours, fare rules, or routing accuracy, clearly separate empirically verified results from unverified assumptions.
- **UK Transit Data Realities:**
  - Do not assume Transport for London publishes a single official all-modes GTFS feed; TfL static schedules are published primarily as TransXChange XML (`journey-planner-timetables.zip`), BODS covers buses (TransXChange / GTFS), and National Rail heavy-rail schedules come from Rail Delivery Group / Rail Data Marketplace (CIF / DTD), stitched via **NaPTAN** stop identifiers.
  - Do not rely on HTTP stitching of TfL `/Journey/JourneyResults` for production split-point search (see [`docs/adr/0001-in-memory-timetable-vs-api-stitching.md`](docs/adr/0001-in-memory-timetable-vs-api-stitching.md) and [`experiments/01_london_split_point_probe/README.md`](experiments/01_london_split_point_probe/README.md)).
  - In TfL Unified API probes, always send an explicit `User-Agent` header (default `Python-urllib` headers are rejected with HTTP 403 by TfL's CDN/WAF) and pass `icsId` or explicit ATCO codes rather than `HUB*` IDs to `/Journey/JourneyResults` (which misparses `HUB*` strings as free-text disambiguation queries returning HTTP 300).
- **Deterministic Testing:** Timetable routing logic must be tested against fixed, synthetic or snapshot micro-timetables so unit tests remain fast, offline, and deterministic.

## 4. Engineering Conventions (from engineering assignment 1)

- Start with [`docs/engineering/01-routing-foundation.md`](docs/engineering/01-routing-foundation.md). It records what is exact, what is heuristic and what is assumed.
- Run tests with `PYTHONPATH=src python -m unittest discover -s tests`. Build the London snapshot with `python -m unison.cli build`. Raw inputs are listed in `data/sources.txt`.
- **Transfer times carry provenance.** Never label a hand-entered time `verified`. Use `assumed` and state the source. A published feed rule (e.g. a National Rail minimum connection time) must not be overridden by a faster guess (`PROVENANCE_PRECEDENCE` in `models.py`).
- **Keep the exact solvers as the reference.** `routing/exact.py` and `routing/split_tree.py` are checked against brute force (`routing/oracle.py`) in `tests/test_exact_and_split_tree.py`. Any new pruning rule, search shape or speed-up needs the same kind of test before it is used for recommendations.
- **Line filters use archive tokens, not names.** In the TfL archive the Northern line is `NTN`. Prefer "all lines" plus explicit exclusions over hand-picked lists, and never pick lines because a reference scenario needs them.
- Recommendation weights in `recommendations.py` are provisional (OPEN-R02). Do not tune them to make a scenario look better. Change them only with preference evidence and update the founder-comparison tests.

## 5. Journey Integrity Rules (from engineering assignment 2)

- Read [`docs/engineering/03-journey-integrity.md`](docs/engineering/03-journey-integrity.md) before changing routing, ingestion or ranking.
- **Every result must survive replay.** `validation.replay_journey` / `replay_plan` re-read the graph from request to destination. The planner drops candidates that fail and returns `search_error` if a baseline fails. Never bypass the gate, and never rank or display a journey that has not been replayed.
- **Movement identity is `(trip_id, from_seq)`.** Stay-aboard links (`InSeatLink`) connect named calls on two trips (continuation, division or join). Never merge trips into one run ID.
- **No silent defaults in ingestion.** A source row that cannot be applied is counted in `graph.ingestion_exceptions` with a reason. It must never become a default edge. Prohibitions are applied before anything else.
- **Say what was searched.** Use the explicit statuses (`constraint_conflict_proven` only with an exact proof, `no_plan_found` otherwise) and fill `coverage` honestly. Never relax a companion requirement automatically.
- **Compare people fairly.** Savings are measured against the cheapest tied earliest journey and are withheld when a tied journey or either side is unpriced. A missing price is never zero.

## 6. Integrity Closure Rules (from engineering assignment 2.1)

- Read [`docs/engineering/04-integrity-closure.md`](docs/engineering/04-integrity-closure.md) alongside the Engineering 2 report.
- **One source for changes.** Search, profiles and replay take the changes available at a stop from `TimetableGraph.transfer_options`. Never synthesise a transfer or default buffer anywhere else.
- **Sharing has one written definition** (`recommendations.SHARING_DEFINITION`), implemented independently in `extract_shared_intervals_and_events` and `validation.derive_sharing`. Change both together; replay requires an exact match.
- **Future only.** `IndividualJourney.ride_atoms` starts at readiness. Never count movement before the request towards shared time, companion requirements or comparisons. A request with someone aboard has one request moment.
- **Every derived claim is replay-checked.** A new field in `PersonComparison`, a plan or an explanation must either be verified by `replay_plan` or be documented as unverified.
- **Mutation-check new rules.** Add each new integrity rule to `experiments/07_integrity_closure/mutations.py` and make sure a test fails when it is disabled.

## 7. Evidence Rules (from engineering assignment 3)

- Read [`docs/engineering/05-credible-inputs.md`](docs/engineering/05-credible-inputs.md) and [`docs/research/12-engineering-3-sources.md`](docs/research/12-engineering-3-sources.md) before changing inputs, walking, interchanges or fares.
- **Generated inputs are inputs.** `data/raw/tfl_zones.json` (`python -m unison.ingestion.zones`) and `data/raw/tfl_interchanges.json` (`python -m unison.ingestion.interchange_survey`) are hashed into the graph version like downloaded feeds. Regenerate them with their commands; never edit them by hand.
- **Never enter a value from memory.** A fare, interchange time or walking parameter needs a source and a provenance label. With no evidence, return unknown (fares) or keep the labelled default (`estimated`/`assumed`), never a guess presented as fact.
- **TfL's planner is a reference, not ground truth.** It skips departures its own timetables list. Use agreement with it to find defects, never as an objective to tune. Only a walk TfL shows becomes an allowance; a gap it accepts is an upper bound that may only shorten a longer default (`tfl_planner_model` ranks below published rules, above every Unison default).
- **Change times keep their order of evidence.** `ingestion/change_times.py` never shortens a published rule or a planner walk. TfL's released sheet and `tfl_change_times.json` are not cleared for republishing: never commit them. Say "predicted" for a predicted change.
- **The benchmark is frozen.** Calibrate on `dev` only, evaluate on `heldout`, and never change requests in `experiments/08_benchmark/registry.json`. Regenerate only as a new registry version.
- **Ingestion follows the source's calendar.** TransXChange school-term operation (`ServicedOrganisationDayType`) applies, and an unknown calendar reference is counted in `graph.ingestion_exceptions`, never guessed.

## 8. Performance Rules (from engineering assignment 4)

- Read [`docs/engineering/07-collective-scale.md`](docs/engineering/07-collective-scale.md) before changing search, pruning, menus or the combination step.
- **A speed-up returns what its reference returns.** Each one needs a randomised test against the slower implementation or a brute-force reference (see `tests/test_collective_scale.py`), and a frontier comparison on the registered groups (outcomes identical; a different representative plan for an equal outcome is reported, not hidden). Approximations are not speed-ups: they change candidate sets, so they need a quality comparison like the one that made run-anchored menus the default.
- **One admissible-access contract.** A start stop may take any change edge (or walk to a destination) before the first boarding, in every search, profile, oracle and replay (review R1).
- **Prune only on exact bounds.** Split-tree stop pruning uses `ArrivalProfile.latest_ready`. Member profiles are restricted to forward-reachable connections, so query them only at states the member can reach. Scans whose journeys must arrive by the deadline may visit only `TravellerBounds.viable_sorted`; scans that establish reachability may not.
- **Visited sets are projected.** Split-tree labels keep only the station groups their state can still reach (`split_tree._Future`). A new kind of continuation (another way to ride, walk or split) must add the groups it can test to `_Future`, or dominance stops being exact.
- **Every long loop ticks the budget.** A planner budget must stop the search within a fraction of a second of expiry; a new loop over labels, states or candidates calls `budget.tick` or `budget.check`.
- **Measure with Experiment 14.** Compare runs back to back on one machine with the same runner, snapshot, registry and budget (`--src` runs another checkout). Report completion within budget and censored percentiles, separate runtime settings (`--gc-freeze`) from algorithmic gains, and repeat a configuration to show run-to-run noise.

## 9. Refinement Rules (from engineering assignment 4.5)

- Read [`docs/engineering/12-engineering-4-5-report.md`](docs/engineering/12-engineering-4-5-report.md) before changing scans, the split tree, menus, combination, contracts, replay or fares.
- **The oracle is independent.** `tests/oracle_events.py` must never import `unison`. Planner behaviour is checked against it through `tests/scenario_adapter.py` (actions, admissibility, instructions, recall). A new rule needs an oracle fixture before it is used for recommendations.
- **Equal clocks are ordered by dependency.** `CompiledTimetableIndex.build` orders zero-second connections at one clock by dependency. A cycle makes the index proof-ineligible. A negative verdict (unreachable, conflict proven) needs `proof_eligible` and a horizon inside `graph.time_window_sec`.
- **Contracts are explicit.** `CompanionConstraint.mode` is one of `COMPANION_MODES` and is validated. The planner (`_satisfies_constraint`) and replay (`contract_problems`) check each contract independently; change both together. Never relabel a weaker relation as delivery.
- **Events come from actions.** After each movement a rider stays aboard, goes through a link or alights (`ride_roles` / `ReplayResult.roles`). Events are compared as a multiset with their vehicle (`validation.event_key`). Continuity is per pair across joins and links.
- **Nothing is shown without the final gate.** `validation.finalise_plan` needs a complete comparison held to `ComparatorEvidence`, an independent repricing and a replayable fallback. Do not render prose from unchecked fields.
- **Dominance is a written product order** (`recommendations` table). A known and an unknown price are incomparable. Content never decides dominance.
- **Approximate prices decide nothing.** Use `decision_fare` in every cap, lane, DP and comparison. An unknown price is imputed pessimistically per person, never as a constant that an approximation could beat.
- **Admit before spending slots.** Prohibitions that hold whatever the others do (doubling back without exemption) are applied before menu caps, beams and lock steps. The exemption needs every known earliest tie to double back.
- **Polls everywhere.** A new loop over connections, labels, states, options or candidates calls `budget.tick` or `budget.check`. A stopped search is never proof-eligible and publishes nothing.
- **The native kernel is optional and checked.** `native/unison_dp.rs` must reproduce `_combine_layers_dp`'s transition loop exactly (`tests/test_native_dp.py`). The Python loop stays the reference; never commit a built library.

## 10. Trial Rules (from engineering assignment 4.6)

- Read [`docs/engineering/14-engineering-4-6-report.md`](docs/engineering/14-engineering-4-6-report.md) and the [integration contract](docs/engineering/16-frontend-integration-contract.md) before changing the request boundary, views, replanning, the service or change times.
- **The boundary refuses, never reinterprets.** `_validate_request` refuses duplicates, unknown stops and out-of-range values. The trial service owns every search setting and refuses unknown fields. Delivery to the door stays refused (`allow_delivery` is experimental) until escort actions are bound to a door and timed paths.
- **Views are bound to the request.** Views read requirements from `CollectiveResult.constraints`. Every coordination event about a person must appear in their actions (`projection.unrendered_events`); otherwise the plan is withheld. A separate journey under a requirement is never activatable.
- **Consent is exact.** Anyone whose dated actions, dated company or joins and splits change is affected. An approval names the proposal id, and silence is never consent. Active-plan changes stay off in the trial.
- **Change times carry their basis.** The trial plans with `RELIABLE_POLICY`, which never scales published rules or stay-aboard links. `typical_seconds` is checked by replay. State the cost of a missed change from the timetable, never as a probability, until observations exist.
- **The native boundary is checked.** The cancel token belongs to the library and is set under the budget's lock. Inputs are bounded before crossing the interface. A service runs `native_dp.self_test()` at startup and switches the kernel off on any difference.

## 11. Trial App Rules (from the review of 4.6 and the trial web app)

- Read [`docs/engineering/18-review-engineering-4-6.md`](docs/engineering/18-review-engineering-4-6.md) and [`docs/engineering/19-trial-web-app.md`](docs/engineering/19-trial-web-app.md) before changing the service, trial preparation, `web.py` or `frontend/src/live`.
- **A refusal is not an answer.** Never cache or record a refused or failed request as evidence, and never work around a provider's bot check. A timetable without TfL's change times is for practice only.
- **A failure stays with its request.** No request, plan or explanation may end the worker, and an optional explanation never costs someone a finished plan.
- **A friend's link shows only their part.** Add nothing to `Groups.view` or `Groups.invitation` that reveals another person's stations, fare or separate travel.
- **The app states only what the plan states.** Company comes from `rides` and named actions (`company.ts`, `npm test`). What a link cannot know is left open, never guessed.
- **Drawn paths are only drawings.** `track-shapes.json` never reaches planning, and a hop that cannot be followed is drawn straight, never guessed.
- **A location stays on the phone.** Never send or store it, and never move the map to it (tile requests would reveal it). It gives a hint and never completes a step.
- **A yes belongs to one plan.** Answers and taps name the plan's id. Planning again forgets them all, and a plan is chosen only for the group it was made for. An answer is never queued for later.
- **A timed change names nobody.** Only by choice, never in practice or away from the planned time, and only station, lines, platforms, seconds, month and hour are kept.
- **Line status informs, it never plans.** Show TfL's words with the age of the check and what was not checked. A failed or old check is "not known".
- **Shared process state is set up once.** Web threads and the planner run together: never assign to a shared `ctypes` function, module or class attribute inside a call.
