# Commit IDs before and after 28 December 2026

Commit messages were edited on 28 December 2026, which gives every later commit a new ID. File contents, authors and dates did not change. Documents and scripts now use the new IDs. Recorded results (`*.jsonl`, `*.json`) are evidence and keep the ID they were measured on; look it up here.

| Recorded ID | Current ID | Commit |
|---|---|---|
| `eb2ac34` | `2fed99b` | Build full-London snapshot, exact collective search and validation harness |
| `e25f31d` | `aa9de93` | Record London validation results and engineering findings |
| `f04345d` | `1c0a7fb` | Add independent engineering review, reproducible probes and revised roadmap |
| `4eaa876` | `456c169` | Prove journey integrity: rail links, independent replay and honest comparisons |
| `fa37a6a` | `d3067de` | Close journey integrity findings from the second review (Engineering 2.1) |
| `69fca6a` | `09a799e` | Fix the two Engineering 2.1 verification findings |
| `894b1cb` | `4d95e14` | Register the Engineering 3 benchmark before any comparison (148 requests, 30 groups) |
| `9ef01b3` | `a4850c3` | Engineering 3: credible inputs and comparisons |
| `2d4822c` | `77fc97a` | Add Astra's independent review of Engineering 3 and its reproduction scripts |
| `5289495` | `9a0f8f5` | R1: one admissible-access contract for every search |
| `ed15cf0` | `fa42c32` | R2: replay rejects chained changes between rides |
| `1831163` | `336877b` | R3: replay derives fragility and checks every member's summary |
| `c914feb` | `9fe7754` | R4: generated inputs can no longer silently change or invent service |
| `f5ddd9c` | `1cfdeb4` | R5: only decision-grade prices decide rankings, savings and dominance |
| `72538db` | `249a0a7` | Robust, content-based tie-breaking; one named walking policy; truthful menu bound |
| `7a5549d` | `31081d2` | Planner time budget and per-stage timing |
| `3aab9ee` | `b4d833e` | Experiment 14 runner: immutable per-attempt performance and quality records |
| `57c3863` | `1b84b66` | Exact search-space and bookkeeping reductions |
| `b11c012` | `5d5f64a` | Reachable-restricted member profiles and exact run-anchored menus (opt-in) |
| `95d0577` | `e860b58` | Split tree: exact liveness thresholds, inlined dominance, rides as a tie-break only |
| `0edeaae` | `ffe8fbb` | Deadline-bound scans visit only viable connections; one bounds scan; runner --src/--gc-freeze |
| `f0c7f42` | `9940225` | Split tree: visited sets restricted to reachable groups; faster combination DP |
| `976abc0` | `9827d3e` | Split tree scan: per-connection work out of the label loop; block caches |
| `77e33d2` | `d6c4acc` | Run-anchored exact menus become the default (menu_search="runs") |
| `3ad4818` | `aba77c4` | Combination DP: movement classes, grouped options and packed occupancy keys |
| `8f594aa` | `a427739` | Run-anchored menus offer the roomiest first change at the same arrival |
| `719c1f2` | `b07476d` | Experiments 14 and 15: before/after performance, quality and robustness records |
| `a54a64e` | `fb1bca1` | Engineering 4 report: collective quality and scale |
| `95b7ec9` | `111abb1` | Review Engineering 4 and define the Engineering 4.5 implementation and validation plan |
| `be85bd5` | `6a25c76` | P0: Experiment 17 evidence ledger, registered pools and planner counters |
| `eeb7669` | `dc654ed` | P1-P2: independent event oracle; safe equal-clock reachability, onboard states, windows and split history |
| `a6abe4c` | `2a45925` | P3: companion contracts, actions and events, per-pair continuity, final gate |
| `f57075e` | `869f094` | P4: transitive dominance, decision-grade fares in every decision, action identity |
| `f0a6668` | `91c103d` | P5: admission before slots, diverse exits and boardings, priced family, peer runs, protected lanes |
| `d08cd2c` | `c7c2901` | P6-P7: fail-first lock assembly, lock anchors; margins, stress tests, consented replanning |
| `81abf13` | `c1604fa` | P8-P9: deadlines, cancellation and memory guard everywhere; optional native combination kernel |
| `02fa839` | `1751fea` | P10 groundwork: consumer projection, Engineering 4.5 rules, robustness and service experiments |
| `9cace1e` | `aee0cb6` | P10 validation: canonical traveller order, oracle archive, stability and service evidence |
| `24f0ecc` | `62d183d` | Poll the budget in every candidate loop after the scans; test the kernel deadline |
| `5a3d216` | `56b4f3a` | Change-point siblings and coordinated change points (G20 quality gate) |
| `7d298e7` | `dc2edb0` | Experiment 17: gc.freeze repeats and service measurements (ledger) |
| `b4f8b9a` | `865f1fb` | Engineering 4.5 report: final validation, witness verdicts and integration decision |
| `25ed649` | `fb3071b` | Review Engineering 4.5 trial readiness and reproduce contract, proof and consent gaps |
| `364d9ba` | `76d27db` | Add frontend UI prototypes, design explorations, and architecture log |
| `fa26ac6` | `cb136bf` | Merge remote-tracking branch 'origin/frontend/ui' into engineering/integration-readiness |
| `4bba175` | `d169207` | C1, C2: refuse delivery in the trial, one escort one door, strict request boundary |
| `edc5724` | `33dc178` | C4: views show every companion instruction and are bound to the request |
| `1909af6` | `61760d5` | C3: consent covers everyone whose dated company or instructions change |
| `bc044ed` | `f962120` | C5: bounded trial service, race-free native cancellation, hardened kernel boundary |
| `e10de35` | `1fa9d68` | Interchange reliability: slower-walker change times, typical times, exact miss consequences |
| `36957a0` | `a8cd618` | Register the large synthetic pool (parties of 5-12) before evaluating it; oracle checks continuous requirements |
| `d20df2f` | `2fc4631` | Large-pool oracle sweep (120 parties of 5-12): all scored, no mismatch, recall 145/149 |
| `7658986` | `f9d5515` | Engineering 4.6 documents, kernel digest, per-plan witness verdicts, regression runs |
| `8edd31e` | `57fb916` | Mutation check: 110/110 killed; retarget M91, check every target before running |
| `3c7867e` | `917285c` | Engineering 4.6 report: per-plan witness verdicts and mutation results |
| `7d5a8a7` | `237d650` | Frontend demo: warm charcoal and violet redesign, dark mode, trip drafts, real route shapes |
