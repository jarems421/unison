# Technical Feasibility & Landscape Investigation

This document surveys the transport data ecosystem, routing literature, real-time capabilities, licensing, infrastructure economics, and geographic expansion strategy for Unison, explicitly distinguishing **empirically verified facts** from **literature benchmarks and working assumptions**.

---

## 1. London & UK Transport Data Landscape

A critical reality for engineering transit routing in London is that **the UK does not natively publish a single official all-modes GTFS file**. Building a complete London multimodal timetable graph requires fusing four open government/industry sources around a shared stop taxonomy.

### 1.1 Primary Static & Real-Time Data Sources

| Source | Coverage | Static Format | Real-Time Format | Access & Licensing |
| :--- | :--- | :--- | :--- | :--- |
| **TfL Open Data & Unified API** | Tube, London Overground (6 named lines), Elizabeth line (TfL metadata), DLR, London Trams, River Bus, London Buses | **TransXChange (TXC)** XML (`journey-planner-timetables.zip`), Detailed Station Topology CSVs (`tfl-stationdata-detailed.zip`) | REST JSON (`/Line/.../Arrivals`, `/Status`, `/StopPoint`), predictions & disruption feeds | Free registration (`500 req/min` tier; `50 req/min` anonymous — **verified**). Licensed under **OGL v3.0** + TfL attribution. |
| **DfT Bus Open Data Service (BODS)** | Local buses across England (including Greater London & cross-border Home Counties routes) | **TransXChange** and pre-converted **GTFS Schedule** | **SIRI-VM** and **GTFS-RT** live vehicle positions | Free API key; licensed under **OGL v3.0**. |
| **Rail Delivery Group (RDG) / Rail Data Marketplace & Network Rail** | All National Rail commuter services critical to South & Outer London (Southeastern, Southern, Thameslink, SWR, Great Northern, C2C, etc.) plus Elizabeth line heavy-rail timetable records | **CIF / ATOC** (`TTIS` timetable feeds) | **National Rail Darwin** (push feeds / LDBWS JSON arrival, platform, cancellation & delay predictions) | Free developer registration via Rail Data Marketplace / Network Rail open data; **NRE Open Licence** (attribution required). |
| **NaPTAN & NPTG** (DfT) | Every UK bus stop, tube entrance/platform, DLR stop, tram stop, ferry pier, and rail station | CSV / XML (`ATCO` codes, `TIPLOC` / `CRS` rail mappings, coordinates, stop hierarchies) | N/A (reference gazetteer) | Free download; **OGL v3.0**. |
| **OpenStreetMap (OSM)** | Street network, pedestrian footpaths, cycleways, park paths, station entrances | `.osm.pbf` (via Geofabrik Greater London / Great Britain extracts) | N/A | **ODbL** (free commercial & open use with attribution). |

### 1.2 Bridging UK Formats into a Canonical Timetable Graph

Because global transit engines (and non-UK cities) standardise on **GTFS (`gtfs.zip`)** or **NeTEx**, converting UK feeds into a clean, canonical GTFS + NaPTAN-linked internal model at ingestion time prevents UK-specific XML parsers from leaking into the core routing engine:

- **Established conversion tooling:** `UK2GTFS` (ITS Leeds) and community `atoc2gtfs` / `transxchange2gtfs` pipelines convert TfL TransXChange and RDG ATOC-CIF archives into standard GTFS feeds, while BODS already distributes national bus GTFS exports directly.
- **Critical London stitching requirement (verified in Experiment 01):** Multi-modal interchanges (such as `London Bridge`, `Canada Water`, `Stratford`, `Farringdon`, `Clapham Junction`, and `Whitechapel`) consist of distinct child ATCO/CRS nodes across Underground, Overground, and National Rail platforms. Realistic intra-station transfer times (`tfl-stationdata-detailed.zip` + OSM indoor/station pathways) are essential to prevent impossible 1–2 minute deep-tube-to-mainline transfers.

### 1.3 Fares Data Reality

- **Verified:** TfL `/Journey/JourneyResults` returned `fare = None` on **18.5% (32/173)** of live test journeys (especially multi-modal rail + bus and DLR + walk routes), and external API stitching double-counts fares across split points.
- **Feasible solution:** TfL's **Single Fare Finder** dataset / `/StopPoint/{id}/FareTo/{toId}` rules, Zone membership tables, Pink Card Reader route-validator rules, and the £1.75 60-minute Bus/Tram Hopper tariff are deterministic and publicly documented. Building a standalone **Tariff Evaluator module** over a complete candidate journey path `(origin -> ... -> destination, modes, zones_touched, pink_validators_passed)` provides reliable uncapped PAYG single fares (Peak, Off-Peak, Railcard) and supports user toggles for daily capping / Travelcards.

---

## 2. Existing Research & Routing Engine Landscape

### 2.1 Academic Literature

1. **Modern Timetable Routing Foundations:**
   - **RAPTOR** (*Delling, Pajor, Werneck, 2012/2015*) and **McRAPTOR** compute multi-criteria Pareto fronts (arrival time, transfers, fare/walking extensions) in rounds without building a memory-heavy time-expanded graph.
   - **Connection Scan Algorithm — CSA** (*Dibbelt, Pajor, Strasser, Wagner, 2013/2018*) scans a single chronologically sorted array of elementary connections $\mathcal{C}$, exhibiting exceptional CPU cache locality and straightforward real-time delay updates (updating departure/arrival timestamps in-place and re-sorting).
   - **Trip-Based Public Transit Routing — TBTR** (*Witt, 2015*) precomputes valid trip-to-trip transfers, enabling very fast profile queries.
2. **Optimal Meeting Point (OMP) & Group Trip Planning Literature:**
   - Classic spatial database research (*Yan et al., VLDB 2011*; Group Nearest Neighbour / OMP queries) focuses primarily on **road networks** and **convergent (`N -> 1`) meeting points** minimising $\sum_i d(o_i, m)$ or $\max_i d(o_i, m)$.
   - Time-dependent Steiner tree / temporal arborescence research (*Meusel, Müller-Hannemann, Reinhardt*; ZIB public-transport network design) establishes that general **Directed Steiner Tree** is NP-hard in arbitrary $k$, **but fixed-parameter tractable (FPT) in terminal count $k$** via Dreyfus–Wagner subset dynamic programming.
   - **Gap in commercial & open-source tools (verified):** Neither Citymapper, Google Maps, Apple Maps, Transit App, OpenTripPlanner, nor MOTIS offers native **`1 -> k` collective dispersal routing** that discovers non-obvious shared trunks, en-route accompaniments, and hierarchical subgroup splits under per-person detour guardrails. Existing consumer tools ("Splitspot", etc.) only compute static geographic/venue midpoints.

### 2.2 Open-Source Routing Engines vs. Custom Collective Solver

We evaluated three engineering paths for the routing backend:

| Approach | How It Works | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **1. Wrap OpenTripPlanner (OTP2) or MOTIS externally via HTTP** | Query OTP2/MOTIS point-to-point APIs across candidate split stops | Zero timetable-engine code initially | Same structural failure as TfL API stitching: $O(|V|\cdot k)$ HTTP calls, lost `active_trip_id` continuity, artificial transfer penalties. |
| **2. Fork / Embed inside OpenTripPlanner (Java) or MOTIS (C++)** | Extend OTP2's internal `RaptorService` or MOTIS's nigiri timetable engine with multi-target forward-backward intersection | Reuses battle-tested GTFS/NeTEx/OSM footpath graph builder and GTFS-RT/SIRI ingestion | OTP2's Java codebase is large and opinionated around `1 -> 1` request lifecycles; customising subset-DP ($k \ge 3$) inside OTP's internal Raptor state requires deep Coupling. MOTIS (`nigiri` C++20 timetable library) is much leaner and faster, though requires C++ expertise. |
| **3. Hybrid Pipeline: Standard OSM/GTFS Graph Builder + Purpose-Built In-Memory CSA/RAPTOR Collective Engine (Rust or Python-prototype $\to$ Rust)** | Use standard open tooling (`UK2GTFS` + `OSRM`/`Valhalla` or OSM footpath extractor) to emit a clean binary timetable + footpath transfer snapshot, loaded into a compact, dedicated ~2,000-LOC Collective CSA/RAPTOR solver | Total control over `active_trip_id` zero-cost splits, quality-weighted shared utility, subset-DP ($k \le 6$), and stateful London Fare Engine; tiny memory footprint (< 500 MB RAM for all of London) | Must validate GTFS ingestion edge cases (calendar exceptions, overnight past-midnight services, frequency-based trips, footpath generation) carefully against OTP2/TfL ground truth. |

**Assessment:** Using **OTP2 / TfL API as a validation reference** while building a **lean, dedicated in-memory Collective Timetable Solver (prototyped in Python for algorithmic validation in Phase 1, compiled in Rust for sub-100ms production execution in Phase 2) fed by canonical GTFS + OSM footpath graphs** gives the cleanest separation of concerns and avoids bending a monolithic `1 -> 1` router into a `1 -> k` tree solver. (Alternatively, embedding `nigiri`/MOTIS primitives remains a strong C++ option to benchmark during Phase 1.)

---

## 3. Real-Time Data, Live Tracking & Dynamic Re-Optimisation

### 3.1 Real-Time Transit Ingestion

- **London Underground / Overground / DLR / Buses:** Poll or stream TfL Unified API `/Line/{ids}/Status` (every 30–60s globally—only 1–2 API calls/min for the entire network!) and vehicle arrival predictions (`/Mode/{mode}/Arrivals` or targeted `/Line/{id}/Arrivals` for active lines), converting live arrival predictions into in-memory connection timestamp offsets $\delta(\theta_c)$.
- **National Rail:** Consume **Darwin** real-time delay/cancellation/platform messages via Rail Data Marketplace, mapped by `RID`/`UID` + `TIPLOC`/`CRS` onto the in-memory connection array.
- **Algorithmic advantage of CSA / RAPTOR:** Unlike Contraction Hierarchies or Transfer Patterns (which require expensive hours-long precomputation invalidated by major line suspensions), **raw in-memory CSA and RAPTOR require zero heavy precomputation**—suspending a disrupted line or delaying a train takes **microseconds** in memory and immediately reflects in the next query!

### 3.2 Live Journey Tracking & Dynamic Re-Optimisation Constraints

- **Theoretical capability:** Because a single collective query takes `< 100 ms` in memory, re-optimising when a user boards the wrong branch, misses a connection at Bond Street, or hits a severe signal failure is computationally effortless: simply re-root the solver from each traveller's current `(stop/vehicle, timestamp)` state!
- **Physical & OS constraints (critical realism check):**
  - On surface modes (Bus, Overground, DLR, National Rail, surface Tube sections), smartphone GPS + vehicle arrival matching accurately identifies which vehicle/stop the group is on.
  - In **deep-level Tube tunnels**, continuous GPS is unavailable and cellular coverage—while expanding across central London stations and selected tunnel sections—is still intermittent.
  - **Recommended staged implementation:** Start with **low-battery station-level check-in / manual trigger** (*"We missed the change" / "Currently at [Station]" / proactive disruption push alert when an active line changes status*), then layer optional foreground Live Activity / station-beacon progression tracking once core routing is proven.

---

## 4. Infrastructure Costs & Scalability

A common misconception is that transit routing requires expensive cloud infrastructure. In reality, **metropolitan timetable data fits comfortably in a single server's RAM**:

- **Memory footprint:** Greater London has ~20,000 stops (all bus stops + ~1,000 rail/tube/DLR/tram stations) and roughly 3–5 million elementary weekday stop-to-stop connections. Stored as packed 24–32 byte structs in Rust/C++, an entire day's London multimodal timetable + footpath transfer table occupies **~150–350 MB of RAM**.
- **Throughput:** At ~30–80 ms per `1 -> k` query on a single modern vCPU core, one modest 4-vCPU / 4 GB RAM instance (~£15–£30/month on Fly.io, Hetzner, or Cloud Run/ECS) can serve **40–100 collective route optimisations per second** (millions of queries per month).
- **External API cost:** £0/month using open data feeds (TfL Open Data, BODS, Rail Data Marketplace, NaPTAN, Geofabrik OSM) because user queries are answered from our **in-memory timetable engine**, while background workers poll network-wide status/disruption feeds at a fixed, tiny rate independent of user traffic.

---

## 5. Geographic Expansion Strategy

How does Unison expand from London to Manchester, Birmingham, Paris, New York, Berlin, or Tokyo without rewriting the routing core?

1. **Strict Architectural Boundary (`Canonical Transit Model`):**
   - The core **Collective Routing Engine** must know **nothing** about London, Oyster cards, or TransXChange. It operates strictly on:
     1. Canonical **GTFS Schedule + GTFS-RT** connections,
     2. **OSM-derived pedestrian transfer & access footpaths**, and
     3. A pluggable **`FarePolicy` interface**.
2. **Why London Is Actually Harder Than Cities #2–#20:**
   - Most major global transit agencies outside the UK (MTA New York, Île-de-France Mobilités Paris, BVG Berlin, MBTA Boston, BART/Muni SF, Transport for NSW Sydney, etc.) **already publish native official GTFS and GTFS-RT feeds**!
   - Even within the UK, **Manchester (Bee Network / TfGM), West Midlands, West Yorkshire, and Edinburgh** consume the exact same **BODS + NaPTAN + RDG National Rail** pipeline built for London!
   - Only the **Fare Evaluator** (`FarePolicy`) is city-specific (e.g., flat-fare / OMNY cap in NYC vs. Île-de-France rail/metro flat-fare reform in Paris vs. zonal + pink-reader rules in London)—and the router remains 100% functional on duration/shared-time/walking metrics in a new city even before a bespoke local fare plug-in is added.
