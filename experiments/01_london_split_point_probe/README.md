# Experiment 01: London Split-Point Feasibility & TfL Unified API Probe

## Purpose & Hypotheses

Before committing to a routing architecture, this experiment tests two hypotheses against live Transport for London (TfL) Unified API data (`/Journey/JourneyResults`):

1. **Product / Routing Hypothesis:** Do non-obvious collective routes and separation points (downstream local interchanges, orbital lines, parallel-corridor substitution, and hierarchical cascading splits) genuinely outperform both (a) passive overlap of individually optimal routes and (b) familiar Zone 1/2 interchange heuristics?
2. **Systems / API Hypothesis:** Can an external HTTP journey-planner wrapper ("API stitching" of $O \to S$ and $S \to D_i$ calls) serve as a viable routing core, or does it exhibit structural correctness and scalability defects?

## Methodology

`probe_split_points.py` (pure Python 3 standard library) queries live weekday evening off-peak schedules (`19:30` departure) across three station-to-station scenarios using TfL ICS hub identifiers:

1. **`west_to_southeast_pair`**: `White City` (`1000269`) $\to$ Traveller A: `Peckham Rye Rail` (`1001223`), Traveller B: `Deptford Rail` (`1001084`), evaluating 8 candidate separation hubs (`London Bridge`, `Canada Water`, `Surrey Quays`, `Queens Road Peckham`, `Peckham Rye`, `New Cross`, `Clapham Junction`, `Whitechapel`).
2. **`west_to_southeast_dlr_sensitivity`**: Same origin and Traveller A, shifting Traveller B 650m south to `Deptford Bridge DLR` (`1002029`) to measure last-mile station sensitivity.
3. **`north_to_south_trio`**: Three travellers departing `King's Cross & St Pancras` (`1000129`) for `Brixton` (`1000031`), `Clapham Common` (`1000050`), and `Herne Hill` (`1001149`).

Raw structured outputs are stored in [`results/latest_summary.json`](results/latest_summary.json).

---

## Verified Transit Findings

### 1. West to South-East Pair (`White City -> Peckham Rye + Deptford Rail`)

- **Individual fastest baselines (`19:32` departure):**
  - Traveller A (`Peckham Rye`): `45 min`, **£3.10** — Central $\to$ Bond Street $\to$ Jubilee $\to$ Canada Water $\to$ Windrush $\to$ Peckham Rye (arriving `20:17`).
  - Traveller B (`Deptford Rail`): `40 min`, **£5.10** (mixed TfL + National Rail tariff) — Central $\to$ Bond Street $\to$ Jubilee $\to$ London Bridge $\to$ Southeastern $\to$ Deptford (arriving `20:12`).
  - *Passive overlap of fastest individual routes:* **26 min** together, separating when Traveller B alights from the Jubilee line at `London Bridge` (`19:58`).
- **Pareto trade-offs discovered across candidate split strategies:**
  - **London Bridge split (Fastest / Mixed-Rail Tariff):** `26 min` shared. In TfL's full single-journey timetable (accounting for the realistic 8–9 minute underground-to-mainline escalator transfer at London Bridge, see Baseline A Option 2), Traveller A reaches Peckham Rye in `47 min` (+2m detour, £5.10) via Southern while Traveller B reaches Deptford Rail in `40 min` (+0m detour, £5.10) via Southeastern.
  - **Surrey Quays split strictly dominates Canada Water:** At `Canada Water` (`30 min` shared), both travellers descend to the *same* southbound Windrush Overground platform (`20:05`). Staying together one stop further to **`Surrey Quays`** increases shared travel to **`35 min` (~75% of total journey)** with **+0 min detour for Traveller A** (who stays seated on the same `20:05` Windrush train to Peckham Rye) and cuts Traveller B's total duration relative to splitting at Canada Water (`~48–51 min` via frequent Bus 47/188 or next New Cross train vs `50 min` via Canada Water/New Cross Gate).
  - **En-route accompaniment (`Queens Road Peckham` / `Peckham Rye`):** Extends shared time to **`41–45 min` (80–100% of A's trip)** with `+0 min` delay to A, at the cost of `+20 to +33 min` detour to B—only desirable when explicitly prioritising late-night accompaniment.
  - **Orbital Zone-1-Free option (`Shepherd's Bush -> Mildmay -> Clapham Junction -> Windrush`):** Verified on Baseline A Option 3 at **£2.20** (`49 min` to Peckham Rye, +4m vs fastest), saving £0.90 vs Zone 1 TfL (£3.10) and £2.90 vs mixed National Rail (£5.10) when tapping pink route validators.

### 2. 650-Metre Destination Sensitivity (`Deptford Rail` vs `Deptford Bridge DLR`)

Shifting Traveller B's destination 650m south to `Deptford Bridge DLR` equalises both baselines at `45 min` (`19:32 -> 20:17`) and makes **`Surrey Quays`** (`35 min` shared, ~77% shared ratio, `+0 min` detour for A, `+1 to +4 min` realistic detour for B) and **`New Cross`** (`42 min` shared, `+1 to +2 min` detour for B) markedly stronger for Traveller B. This confirms that **routing must resolve walkable multi-station home clusters rather than single neighbourhood labels**.

### 3. Zero-Overlap Failure Solved by Hierarchical Splitting (`King's Cross -> Brixton, Clapham Common, Herne Hill`)

- **Individual fastest-duration baselines:**
  - Traveller A (`Brixton`): `16 min` (`19:30 -> 19:46`, £3.10) via Victoria line.
  - Traveller B (`Clapham Common`): `19 min` (`19:30 -> 19:49`, £3.10) via Victoria line to Stockwell + cross-platform Northern line.
  - Traveller C (`Herne Hill`): `25 min` in-transit duration (`19:39 -> 20:04`, **£5.10**) via Metropolitan line to Farringdon + Thameslink.
  - **Passive overlap across all 3 travellers:** **0 minutes together** (C separates immediately inside King's Cross St Pancras).
- **Discovered 2-Stage Hierarchical Tree Split (`Stockwell` $\to$ `Brixton`):**
  - All three board the **`19:30` Victoria line train together** (`14 min` as a trio to `Stockwell`, `19:44`).
  - **Split 1 (`Stockwell`, `19:44`):** Traveller B crosses the platform to the `19:46` Northern line, arriving `Clapham Common` at `19:49` (**+0 min detour, £0.00 extra fare, 74% shared**).
  - **Split 2 (`Brixton`, `19:46`):** Travellers A and C remain together on the *same* Victoria line train to `Brixton` (`16 min` together = **100% of A's trip, +0 min detour**). Traveller C transfers (with TfL's verified 5-minute station-to-bus-stop walk buffer, see Baseline C Option 1) to the `19:51` Route 196 bus, arriving `Herne Hill` at **`19:58`—6 minutes earlier wall-clock arrival than the `20:04` Thameslink baseline, and £0.15 cheaper (£4.95 vs £5.10)**.

---

## Verified Defects of External HTTP Journey-Planner Stitching

Telemetry and timestamp inspection exposed **five concrete engineering defects** when attempting to build collective routing on top of external `/Journey/JourneyResults` HTTP calls:

| Defect | Empirical Evidence from Run | Architectural Implication |
| :--- | :--- | :--- |
| **1. Request Multiplication & Latency** | **53 HTTP requests**, **54.89s** cumulative HTTP wait (`0.716s` median, `3.219s` p95; `119.9s` wall time under anonymous rate limit) just to test 3 scenarios across 3–8 pre-selected hubs. | Evaluating all ~650 London rail stations (let alone ~20,000 bus stops or $k>2$ trees) via HTTP APIs is infeasible in real time. |
| **2. Intra-Hub Footpath Deletion (Phantom Transfers)** | Querying `White City -> London Bridge (1000139)` (arriving `19:58` on deep-level Jubilee) followed by `1000139 -> Peckham Rye` matched a `20:00` Southern mainline departure—a physically impossible **2-min transfer** where TfL's single-query router enforces an **8–9 min transfer**. Same 0-min rail-to-bus artifact observed at `Surrey Quays` (`20:07 -> 20:07`). | Multi-modal routing requires an internal stop-to-platform footpath matrix (`min_transfer_time` between exact ATCO child stops). |
| **3. Through-Train Re-boarding & Double-Counted Fares** | When splitting at `Surrey Quays`, `Queens Road Peckham`, or `Stockwell`, API stitching treats the continuing passenger as alighting and buying a second ticket (`£3.10 + £2.20 = £5.30` stitched vs `£3.10` actual continuous fare). | Routing state must track `active_trip_id` continuity and compute fares over the full origin-to-destination leg sequence. |
| **4. Missing Multi-Modal Fare Data** | **32 of 173 returned journeys (18.5%)** had `fare.totalCost = None`, particularly on DLR + walk and Tube + Overground + Bus combinations. | Unison must implement its own deterministic London Fare Engine rather than relying on `JourneyResults` fare fields. |
| **5. `HUB*` vs `icsId` Endpoint Inconsistency & WAF Header Rules** | `/StopPoint/Search` returns `HUB*` IDs (e.g., `HUBLBG`), which `/Journey/JourneyResults` misparses as free-text queries (`HTTP 300 Multiple Choices`); `icsId` (`1000139`) is required. Default `Python-urllib` `User-Agent` headers are blocked with `HTTP 403`. | Confirms fragility of coupling core solver logic to third-party REST endpoint quirks. |

## Reproduction

```bash
python experiments/01_london_split_point_probe/probe_split_points.py
```
