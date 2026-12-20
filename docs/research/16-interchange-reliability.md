# Research 16 · Interchange reliability

21 December 2026 · Engineering 4.6 · [Experiment 19](../../experiments/19_interchange_reliability/run.py) · [Engineering 4.6 report](../engineering/14-engineering-4-6-report.md) · builds on [research 12](12-engineering-3-sources.md)

## Question

Engineering 4 and 4.5 found that recommended plans break easily. Adding 120 s to every change left about a quarter of travellers able to make every connection, and nearly half of recommended changes had under a minute to spare. The question is how to make recommended journeys more reliable without giving up shared travel, lengthening journeys needlessly or claiming confidence the evidence cannot support.

## Five different quantities

| Quantity | Meaning | Where Unison has it |
|---|---|---|
| Physically feasible transfer time | The fastest a fit person can change | Nowhere; no London data |
| Published or operational minimum connection time | The time an operator allows for a change to count | National Rail minimum connection times, from the MSN file via the GB GTFS conversion: 6,312 edges, `feed_transfer_rule`/`published` |
| Typical expected interchange time | What an average passenger takes | TfL's planner allowances (109 platform pairs, `tfl_planner_model`) and Unison's defaults and street-walk estimates |
| Allowance for a reasonably reliable change | Extra time so most people make it | Not modelled before Engineering 4.6; a "fragile" warning only (spare < 120 s on weak evidence) |
| Scheduled spare time | Next departure minus (arrival + minimum) | Computed for every change by replay |

The planner used to treat the minimum as the requirement and the spare as a warning. No recommendation changed because of the warning.

## What the current implementation uses

London snapshot, calibrated policy: 269,979 directed change edges.

| Source in the graph | Edges | Median | Evidence |
|---|---|---|---|
| Straight-line street walks between stops (`street_walk_estimate`, `rail_to_street_estimate`) | 237,908 | 279 s; 533 s with station access | Uncertain: path length 1.2 × straight line + 30 m (Engineering 3 OSM fit), at 1.25 m/s, plus an assumed 180 s per rail end |
| Same-stop default (`same_platform`) | 20,569 | 60 s | Estimated: a Unison default |
| National Rail minimum connection times (`feed_transfer_rule`) | 6,312 | 300 s | Published |
| Feed fixed links between stations | 1,874 | 1,311 s | Uncertain: feed walk times, raised to the platform estimate where shorter |
| Station and hub defaults (`hub_interchange_policy`) | 2,423 + 784 | 300–360 s | Estimated default, or assumed (hand-entered, with a note) |
| TfL planner allowances (`tfl_planner_model`) | 109 | 299 s | Estimated: a walk TfL's planner showed (Engineering 3 survey) |

**What is not handled.**

- **Boarding and alighting time** is folded into the change minimum. A rider who stays aboard through a link has no change and no allowance.
- **Direction-dependent transfers** exist only where a source gives them: National Rail rules are directed, and Unison defaults are symmetric.
- **Accessibility** is unsupported. There is no step-free routing, and TfL station data has 115 step-free interchange distances but no traversal times.

## Sources assessed

| Source | What it actually provides | Usable for |
|---|---|---|
| National Rail minimum connection times (MSN, via GB GTFS) | **Verified in use:** station-level directed minimums, operator-specific in places. Community sources describe them as covering the longest reasonable time to change ([railforums](https://www.railforums.co.uk/threads/minimum-connection-times.261938/)); no official definition was found | Kept as published rules; never scaled or overridden |
| TfL Journey Planner (Unified API) | **Verified (Engineering 3):** journeys with walks between station areas. TfL recalibrated 55 stations from Wi-Fi data ([TfL press release](https://tfl-newsroom.prgloo.com/news/tfl-press-release-first-improvements-to-customer-information-from-depersonalised-wi-fi-data-go-live)) | Typical times where observed (109 pairs). A reference, not ground truth |
| TfL interchange times | **Reported:** held internally between station areas and used by the planner ([TfL tech forum](https://techforum.tfl.gov.uk/t/finding-direct-connections-between-stations/2740?page=2)). No published file found on the [open data pages](https://tfl.gov.uk/info-for/open-data-users/our-open-data) | Not available. Ask TfL in Engineering 5 |
| TfL station data and station GTFS | **Verified (Engineering 3):** topology, levels, lifts, 5,115 pathways; no lengths or traversal times | Not timed; a future input with measured speeds |
| OpenStreetMap | **Verified (Engineering 3):** a street path-length fit; station interiors incomplete | Street walks only |
| Walking speed studies | **Reported:** 15th-percentile walking speed 1.25 m/s (ages 14–64) and 0.97 m/s (65 and over) at signalised crossings (Knoblauch et al. 1996, via [FHWA-RD-98-107](https://www.fhwa.dot.gov/publications/research/safety/pedbike/98107/section2.cfm)). TfL's planner default is about 1.11 m/s. Stairs 0.68–0.77 m/s and escalators 0.82–0.88 m/s ([TU Delft](https://repository.tudelft.nl/file/File_19e4bf28-2b8d-41c8-9a68-12b805c133d3?preview=1)) | Scaling walking-based times for slower walkers. Crossing speeds are not station speeds |
| Transfer-time variability studies | **Reported:** lognormal walking times; passenger variance matters ([TU Delft thesis](https://repository.tudelft.nl/file/File_1f91e2ea-14ad-4848-93c3-27611826e4f3)). Smart-card studies infer, rather than observe, walking time | No London distribution exists to calibrate a probability |
| Routing engines | **Reported:** OpenTripPlanner adds 2 min transfer slack by default, with zero board and alight slack ([OTP docs](https://docs.opentripplanner.org/en/latest/RouteRequest/)). Delay-robust routing weighs the cost of missed transfers, larger where service is sparse ([Dibbelt, Strasser and Wagner](https://i11www.iti.kit.edu/extra/publications/dsw-drjtn-14.pdf)) | A blanket buffer is common practice; consequence-aware routing is the research direction |

**No reliable London measurement exists.** There is no observed distribution of interchange times per station or per passenger, so no missed-connection probability can be calibrated. Any probability Unison stated would be invented.

## Candidate approaches

| Approach | Evidence support | Cost | Decision |
|---|---|---|---|
| Station- and platform-specific measured times | None available beyond TfL's 109 observed walks | Field work | Engineering 5 measurement protocol |
| Hierarchical fallbacks by station type and mode | Partly in place (published > TfL > assumed > default > street estimate) | Existing | Kept |
| Direction-dependent times | Only where published | Data | Deferred |
| Blanket buffer (as OTP's 2 min) | Practice, not evidence; penalises tight but safe cross-platform changes and published rules | Low | Rejected |
| **Slower-walker allowance on walking-based times** | Walking-speed percentiles; preserves published rules | Low (a policy; same search) | **Selected** |
| Slack-aware ranking or uncertainty scoring | Needs a calibrated failure model or preference weights | Medium | Not without data; robust siblings already join menus outside the cap |
| **Exact missed-connection consequence** | Timetable fact: the next way to the destination | Low per displayed plan | **Selected**, as information |
| Probabilistic reliability | No observations | — | Rejected: would mislead |

## Experiment 19

All 30 registered groups were planned twice on the same snapshot with identical requests (only change times differ):

* **Calibrated:** Engineering 4.5.
* **Slower-walker policy (`RELIABLE_POLICY`):**
  * street walks at 0.97 m/s;
  * other walking-based change times (same-stop and station defaults, assumed, TfL-planner and station access) scaled by 1.11 / 0.97 = 1.144;
  * published rules and stay-aboard links unchanged.
  
  It adds a median of 9 s to same-stop changes, 44 s to station changes and 80–127 s to street walks.

Every plan was then judged on the calibrated timetable, change by change. The slow-walker scenario holds for the new plans by construction, so it is a consistency check for them. The fixed shocks are the independent sensitivity test. Neither is an observed failure rate.

| Balanced (88 people, 22 groups) | Calibrated | Slower-walker |
|---|---|---|
| People / groups keeping every change, slow walker | 55 / 3 | 88 / 22 (by construction) |
| … with 60 s more at every change | 47 / 3 | 67 / 14 |
| … with 120 s more | 26 / 0 | 38 / 0 |
| … with 180 s more | 17 / 0 | 26 / 0 |
| Changes with under 60 s spare | 52 / 142 (37%) | 29 / 151 (19%) |
| Spare p10 / p50 / p90 | 0 / 87 / 300 s | 36 / 120 / 304 s |
| Arrival after the calibrated separate earliest, mean / median | 23 / 0 s | 110 / 0 s |
| Accompanied time, all groups | 1,372 min | 1,444 min |

**Paired, Balanced.**

- 26 of 88 people arrive later (mean +87 s, p90 +302 s, at most +759 s) and 2 earlier.
- The nine people more than five minutes later are all in the large groups G08, G21 and G23.
- At +60 s, 27 people newly keep every change and 7 newly miss one (a different tight change in the new plan).
- Accompanied time is unchanged for the median group; 7 groups get less and 7 more.

**The other categories** (people keeping every change at +60 s): Fastest 47 → 69, Maximum Time Together 32 → 68 (accompanied −2.6% in all), Cheapest 17 → 38, separate journeys 61 → 92 of 104.

**Unchanged:** statuses and category availability. Planner time is slightly lower (total 75 s against 90 s).

**Consequences today.** When a calibrated Balanced plan's change fails at +60 s, the next option arrives a median of 5 min later (p90 15 min, worst 38 min). The cost of a miss varies widely, and the planner now reports it exactly per change instead of calling every tight change "fragile" alike.

## Decision and implementation

The trial plans for slower walkers: `RELIABLE_POLICY` via `service.load_trial_graph`.

* Every change carries its planning minimum, its typical-walker time (`TransferEdge/TransferLeg.typical_seconds`, checked by replay) and its provenance.
* The displayed plan carries, per change, the exact consequence of missing it (`reliability.if_missed`) and whose company is lost.
* Published rules are never scaled. A person staying aboard has no allowance.
* The calibrated policy stays the reference for the frozen benchmark and comparisons, and keeps its graph version.

The choice of the 15th-percentile speed of people aged 65 and over is an assumption about whom a change should suit, not a measured London quantity. Crossing speeds are not station speeds.

## Limitations and what to measure

* **No validation against observations.** No observed London interchange data was available, so neither policy has been validated against observations. The +60/+120/+180 s results are sensitivity tests.
* **Uniform target.** One allowance suits nobody exactly. A per-person walking pace (as TfL's planner offers) is a product question for Engineering 5, and would need per-person change times in search.
* **Unscaled feed links.** Feed fixed links (1,874, uncertain) keep their feed times, raised to the platform estimate where shorter.
* **Field measurement.** The protocol and the stations to measure first are in the [Engineering 5 field-trial plan](../engineering/17-engineering-5-field-trial-plan.md).
