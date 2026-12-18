# Proposed Direction, Architecture & Open Decisions

Following Phase 0 product critique, literature review, and empirical probing on live London data, this document sets out the proposed direction for Unison—what the product should look like, how the core system should work, the primary technical risks, what must be validated before production build-out, and the key decisions to align on next.

---

## 1. What the Application Should Ultimately Look Like

Unison should be a **mobile-first web and native companion (starting as a responsive PWA / mobile web app for zero-install group sharing)** focused relentlessly on **collective homeward and dispersal journeys**:

1. **Frictionless Group Session Creation:**
   - One person ("host") starts a journey from the group's current location (`Use current location` or station/venue search).
   - Host either selects companions' saved home areas locally *or* shares a lightweight invite link/QR so friends can add their destinations from their own phones in 5 seconds **without installing an app or revealing their exact house number** to the group (others only see *"Sam -> Peckham area"*).
2. **Per-Person Comfort Guardrails:**
   - Fast presets per person (`+5 min strict`, `+10 min balanced`, `+20 min unhurried`), plus one-tap flags (`Step-free`, `Rail only / No bus`, `Already hit daily fare cap`, `Prioritise accompanying me / someone home`).
3. **3–4 Human-Legible Collective Cards:**
   - Instead of raw mathematical Pareto tables, present distinct journey archetypes side by side with clear visual timelines showing **who travels together on which line**, **exact separation station(s)**, **shared minutes vs. individual detour ($\pm$ min)**, and **estimated fare ($\pm$ £, including Pink Reader reminders)**.
4. **Live Split Choreography & Recovery:**
   - Clear step-by-step guidance at each split hub (*"At Stockwell: Alex crosses straight across to Northern line Platform 1 (2 min wait); Maya & Jordan stay on this Victoria line train 1 more stop to Brixton"*).
   - One-tap recovery (*"Missed train / Disrupted — Re-plan from here"*) plus proactive line-disruption alerts.

---

## 2. How the Core Routing System Should Work

```text
  [Offline / Periodic Schedule Builder]          [Background Live Poller (30-60s)]
  TfL TXC + National Rail CIF + BODS GTFS        TfL Line Status/Arrivals + Darwin
        + NaPTAN + TfL StationData + OSM                        │
                       │                                        ▼
                       ▼                               [In-Memory RT Overlay]
         [Canonical Timetable Snapshot] ────────────────────────┤
                       │                                        ▼
                       └──────────────► [Collective Routing Engine (CSA / McRAPTOR)]
                                        1. Resolve origin & privacy-safe home stop clusters
                                        2. Compute k individual baselines (T_i*, F_i*)
                                        3. Forward/Backward temporal-ellipsoid pruning
                                        4. Exact meet-in-the-middle (k=2) or
                                           Time-Dependent Dreyfus-Wagner subset-DP (3<=k<=6)
                                           with active_trip_id zero-cost continuation
                                        5. Evaluate LondonOysterFarePolicy & shared utility
                                        6. Extract 3-4 distinct Pareto journey archetypes
```

### Why This Implementation Approach Is Most Promising

- **Two-Stage Language Strategy (Python Reference Prototype $\to$ Rust Production Core):**
  - Writing the Phase 1 prototype solver in **Python 3** over London's **rail/tube/overground/DLR/Elizabeth line network (~1,000 stations)** allows rapid iteration on the trickiest domain logic: multi-station home clusters, intra-hub footpath validation, quality-weighted shared utility, hierarchical splits ($k \ge 3$), and Oyster/Pink-reader fare rules—validated directly against TfL ground truth.
  - Once the mathematical formulation and objective weights pass human sanity checks across 30+ real London scenarios, porting the compact inner CSA/RAPTOR scan loop (~1,500–2,500 lines of self-contained array code) to **Rust** (exposed via HTTP JSON or PyO3 bindings) delivers `< 50–100 ms` query latency across the full **20,000-stop rail + bus network** on a single inexpensive server.

---

## 3. Main Technical Challenges

1. **Intra-Hub Transfer Accuracy in London:** Multi-modal hubs (`London Bridge`, `Stratford`, `Bank/Monument`, `King's Cross St Pancras`, `Waterloo`, `Clapham Junction`, `Canada Water`) have complex vertical and corridor topologies. Underestimating transfer time recommends missed connections; overestimating hides valid cross-platform splits (like `Stockwell` Victoria $\leftrightarrow$ Northern, which takes 45 seconds!). Combining `tfl-stationdata-detailed` pathway times with curated cross-platform interchange overrides is critical.
2. **National Rail + TfL Seam Stitching:** South London (Peckham, Deptford, Lewisham, Brixton, Herne Hill, Streatham, Wimbledon, Greenwich) relies heavily on Southeastern, Southern, Thameslink, and SWR alongside Overground, Tube, and DLR. A London-only Tube/Overground timetable *without* National Rail CIF timetables will completely miss key baselines (such as `London Bridge -> Deptford` in 6 minutes or `St Pancras -> Herne Hill` on Thameslink).
3. **Objective Calibration ("Taste" in Route Ranking):** Ensuring the utility model never recommends silly artifacts (e.g., riding one stop past a hub and doubling back just to gain 3 "shared minutes", or adding a 12-minute walk along an A-road) requires disciplined penalty terms and a diverse regression suite of real London journeys.
4. **London Fare Edge Cases:** Accurately encoding Zone 1 default routing assumptions, pink route validators, peak vs. off-peak timestamps (06:30–09:30 and 16:00–19:00 weekdays, noting evening contra-flow/Zone-1 rules), mixed National Rail tariffs, and 60-minute Bus Hopper chaining.

---

## 4. What Must Be Validated Before Production Development Begins

Before building user accounts, production databases, polished mobile UI, or live tracking, **Phase 1 must empirically validate four gates**:

1. **Data Completeness Gate:** Can we cleanly build an unified static timetable graph covering **TfL Rail/Tube/Overground/DLR/Elizabeth line + London National Rail commuter lines** with accurate intra-hub transfer durations that match TfL's own single-journey durations within $\pm 2$ minutes on a 50-pair benchmark?
2. **Algorithmic Quality & Speed Gate:** Does our Forward-Backward / Subset-DP solver discover genuinely compelling collective routes across a diverse **London Benchmark Suite** (20+ pairwise and 10+ 3–5 person scenarios across North/South/East/West corridors, daytime and late-night) without generating pathological double-backs?
3. **Doorstep / Multi-Station Sensitivity Gate:** When destinations are given as realistic postcode centroids / street intersections (walking up to 12–15 minutes to multiple candidate stations) rather than single station names, how much better are the discovered routes, and does bus integration materially improve last-mile splits?
4. **Fare Accuracy Gate:** Does our standalone `LondonOysterFarePolicy` match TfL Single Fare Finder outputs across 95%+ of test cases (including Zone-1-avoiding pink-reader routes and mixed NR + TfL routes)?

---

## 5. What Phase 1 (Next Development Phase) Should Accomplish

Phase 1 (**Core Timetable Ingestion & Rail-Plus-Walk Collective Solver Prototype**) should stay strictly backend/CLI and notebook-free, delivering:

1. **Automated Open-Data Ingestion Script:** Downloads and normalises London rail-family timetables (Tube, Overground, Elizabeth line, DLR, Tram + Greater London National Rail) plus NaPTAN stops and intra-station transfer footpaths into a local gitignored canonical dataset.
2. **Minimal In-Memory CSA / McRAPTOR Engine:** Implements `1 -> 1` baseline routing, `1 -> 2` exact meet-in-the-middle split discovery (with `active_trip_id` continuity), and `1 -> k` ($k \le 5$) hierarchical tree splitting over multi-stop origin/destination walk clusters.
3. **London PAYG Single-Fare Evaluator (v1):** Zone-set, pink-reader, Hopper, and mixed NR/TfL tariff calculator.
4. **Curated 30-Scenario London Evaluation Harness:** Automated CLI report comparing Unison's Pareto archetypes against naive individual overlap and human hub heuristics, enabling fast collaborative inspection and tuning of utility weights before any UI is built.

---

## 6. Open Decisions Requiring Discussion With You

Before starting Phase 1 implementation, we should align on six product and scoping decisions:

1. **Project Name:** The workspace and initial public repository use **`unison`** (`jarems421/unison`). Would you like to keep **Unison** as the project name, or treat it purely as a working codename?
2. **Buses in Phase 1 vs. Phase 1.5:** In South and Outer London (e.g., `Surrey Quays -> Deptford` via Bus 47/188, or `Brixton -> Herne Hill` via Bus 196), buses are critical short onward connectors even when the shared trunk is rail. Should Phase 1 ingest **Greater London buses immediately alongside rail**, or validate the **rail + walking graph first** (faster iteration, ~1,000 stops) and layer the ~19,000 bus stops in Phase 1.5?
3. **Privacy vs. Precision for Destinations:** Do you agree with the **"private local home coordinates $\to$ multi-station/stop walk cluster, showing only neighbourhood/station to companions"** model for group sessions?
4. **Asymmetric Accompaniment ("Walk/Ride Someone Home" Mode):** Should asymmetric late-night accompaniment (minimising one or all travellers' solo post-split wait/walk even at higher detour to an accompanying partner/friend) be a first-class mode from V1?
5. **Initial Platform Target (Phase 2 UI):** Do you envision V1 launching first as a **mobile-optimised Progressive Web App (PWA)**—so one person can text/WhatsApp a link to friends at the pub with zero App Store install friction—before building native iOS/Android apps?
6. **Group Size Target for V1:** Is targeting **$k \in \{2, \dots, 6\}$ with hierarchical cascading splits** (and clustering beyond $k > 6$) aligned with the real social groups you want to serve first?
