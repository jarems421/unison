# ADR 0001: Use an In-Memory Timetable Engine Over External Journey-Planner API Stitching

- **Status:** Proposed (Validated by Phase 0 Empirical Experiment)
- **Date:** 2026-12-18

## Context

To discover optimal collective journeys and separation points from a shared origin $O$ to destinations $D_1, \dots, D_k$, we considered two fundamental backend patterns:

1. **External API Stitching:** Query an existing public HTTP journey planner (such as TfL's `/Journey/JourneyResults`) across candidate intermediate stations $S \in V_{\text{hubs}}$ by requesting $O \to S$ and $S \to D_i$, then combining durations and fares.
2. **In-Memory Timetable Routing:** Ingest open static schedules (TfL TransXChange, BODS GTFS, National Rail CIF mapped via NaPTAN + OSM footpaths) and real-time overlays into a local in-memory timetable solver (RAPTOR / Connection Scan Algorithm) performing forward-backward profile joins and subset dynamic programming.

## Evidence ([Experiment 01](../../experiments/01_london_split_point_probe/README.md))

Live testing against TfL `/Journey/JourneyResults` demonstrated five blocking defects in API stitching:

1. **Request & latency explosion:** Evaluating just 3 scenarios across a small hand-picked hub list required **53 HTTP calls** (`0.72s` median, `3.22s` p95 latency; `54.9s` cumulative HTTP time). Exhaustively evaluating all ~650 rail stations or ~20,000 stops per user request is impossible.
2. **Intra-hub footpath deletion:** Separate $O \to S$ and $S \to D_i$ calls against multi-modal hubs (`1000139` London Bridge, `1000229` Surrey Quays) omitted internal platform-to-platform transfer walks, generating physically impossible 0–2 minute transfers where single-journey routing requires 5–9 minutes.
3. **Through-train blindness & double-counted fares:** Splitting at a station where one passenger stays seated on the *same* train forces a virtual alighting, re-boarding check, and double-counted single fare (`£3.10 + £2.20` instead of `£3.10`).
4. **Incomplete multi-modal fares:** `18.5%` (32/173) of returned TfL API journeys returned `fare = None`.
5. **Rate-limit coupling:** User traffic would directly contend against external 50–500 req/min quotas.

## Decision

We will **not** use external HTTP journey-planner stitching for the core collective router.

Instead, we will build the routing core around an **in-memory timetable representation (CSA / McRAPTOR)** where:
- Forward and backward scans evaluate **every stop in the network** in $k + 1$ passes (`< 100 ms` target in compiled code).
- State labels preserve `active_trip_id` so passengers continuing past a split stop on the same physical vehicle incur zero transfer buffer or penalty.
- Stop-to-stop transfer buffers use explicit platform/ATCO footpath durations.
- Fares are evaluated end-to-end per traveller by a dedicated Tariff Evaluator module.

External APIs (TfL Unified API, BODS, National Rail Darwin) will be used strictly for:
1. Background network-wide real-time status/arrival ingestion (decoupled from per-user query rate), and
2. Ground-truth validation benchmarks during development.

## Consequences

- **Positive:** Sub-second exhaustive discovery across all stations and bus stops; exact same-vehicle continuation; zero per-query third-party API bottleneck; direct portability to any GTFS city.
- **Negative / Risk to manage:** Requires building and validating an offline UK-to-canonical-timetable ingestion pipeline (TransXChange + CIF + NaPTAN + OSM footpaths) in Phase 1 before full multi-modal routing parity is reached. To mitigate risk, Phase 1 will start with **London rail/tube/overground/DLR/Elizabeth line** (~1,000 stations) before adding the ~19,000 London bus stops.
