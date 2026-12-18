# Project Roadmap

Unison follows an incremental, evidence-gated roadmap. Each phase resolves specific technical or product uncertainties before expanding scope.

---

## Phase 0: Discovery, Critique & Empirical Foundation (Completed)

- [x] Interpret product vision, interaction model, and core differentiation (`1 -> k` collective dispersal vs. `1 -> 1` individual routing).
- [x] Identify ambiguities, hidden assumptions, and scope traps (600m destination sensitivity, quality-weighted shared time, asymmetric accompaniment, stateful London fare capping, underground GPS limits).
- [x] Survey UK/London transit data sources (TfL Open Data, TransXChange, BODS, National Rail CIF/Darwin, NaPTAN, OSM) and open-data licensing (OGL v3.0, NRE Open Licence).
- [x] Formulate mathematical model (Time-Dependent Directed Steiner Arborescences, Forward–Backward CSA/RAPTOR, Time-Dependent Dreyfus–Wagner subset-DP).
- [x] Execute live empirical probe ([Experiment 01](experiments/01_london_split_point_probe/README.md)) proving both collective route discoveries and why external HTTP API stitching fails.
- [x] Establish clean public repository, ADRs, and contributor/agent guidelines.

---

## Phase 1: Canonical London Timetable Graph & Prototype Collective Solver (Next)

**Objective:** Prove fast, accurate, exhaustive `1 -> k` shared journey discovery offline across Greater London using real static schedules and deterministic fare rules.

- [ ] **1.1 Canonical Data Pipeline (London Rail + Intra-Hub Footpaths):** Ingest TfL TransXChange (Tube, Overground, DLR, Tram) + National Rail CIF commuter services + NaPTAN + `tfl-stationdata-detailed` transfer buffers + OSM access footpaths into a normalized GTFS-compatible local snapshot.
- [ ] **1.2 Bus Network Extension (Phase 1.5 / configurable):** Add Greater London bus timetables (TfL / BODS) for short last-mile solo and shared connectors.
- [ ] **1.3 Reference In-Memory Solver:** Implement `1 -> 1` baseline CSA/McRAPTOR, `1 -> 2` exact meet-in-the-middle split solver (preserving `active_trip_id` zero-cost continuation), and `1 -> k` ($k \le 6$) hierarchical tree splitting over multi-stop home walk clusters.
- [ ] **1.4 London PAYG Single-Fare Engine:** Deterministic Peak/Off-Peak zonal calculator supporting Pink Card Reader route validators, National Rail mixed scales, £1.75 Bus Hopper, and daily-cap / Railcard user flags.
- [ ] **1.5 30-Scenario London Benchmark Harness:** Automated validation against TfL single-journey baselines and qualitative review of archetype extraction (`Minimal Delay`, `Recommended Unison`, `Max Accompaniment`, `Lowest Fare`).

**Exit Gate:** Matches TfL single-journey durations within $\pm 2\text{ min}$ and fares across $\ge 95\%$ of validation pairs; discovers sound, non-pathological collective journeys across all 30 benchmark scenarios.

---

## Phase 2: High-Performance Core & Minimal Shareable Mobile Web V1

**Objective:** Put a fast, real-time-aware London collective journey planner into real users' hands on evenings out.

- [ ] **2.1 Compiled Routing Core (Rust):** Port validated inner scan and subset-DP loops for `< 100 ms` full-London (`rail + bus + walk`) query latency under concurrent load.
- [ ] **2.2 Real-Time Status & Delay Overlay:** Background ingestion of TfL Line Status / Arrivals and National Rail Darwin delays into the in-memory connection table.
- [ ] **2.3 Shareable Mobile Web App / PWA:** Low-friction group session flow (instant link/QR join with privacy-preserving home clusters), 3–4 clear collective route cards, pink-reader alerts, and split-hub platform choreography.

**Exit Gate:** Sub-300ms end-to-end API response time; real-world dogfooding across live London evening journeys.

---

## Phase 3: Live Session Assistance & Disruption Recovery

**Objective:** Support groups once they are already in motion.

- [ ] **3.1 One-Tap State Recovery:** *"Missed connection / Re-plan from current station"* re-rooting active group or post-split solo travellers instantly.
- [ ] **3.2 Proactive Disruption Alerts:** Push alert when a line on the group's active itinerary enters severe delays or suspension, pre-computing the best collective fallback.
- [ ] **3.3 Lightweight Progress Check-Ins:** Surface-GPS / station-arrival progression tracking respectful of battery life and underground tunnel signal gaps.

---

## Phase 4: UK & International Multi-City Expansion

**Objective:** Validate region-agnostic architecture beyond Greater London.

- [ ] **4.1 Second UK Metro Region (e.g., Greater Manchester / Bee Network or West Midlands):** Reuse BODS + NaPTAN + National Rail CIF adapter with local `FarePolicy`.
- [ ] **4.2 First Native-GTFS International City (e.g., Paris, New York, or Berlin):** Direct GTFS + GTFS-RT + OSM ingestion verifying zero-code-change core portability.
