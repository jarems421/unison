# Engineering 3 · Credible inputs and comparisons

19 December 2026 · branch `engineering/credible-inputs` (from `main` at fa37a6a) · [Sources](../research/12-engineering-3-sources.md) · [Benchmark](../../experiments/08_benchmark/README.md) · [TfL comparison](../../experiments/09_tfl_comparator/README.md) · [Fares](../../experiments/10_fare_evidence/README.md) · [Walking and interchange](../../experiments/11_walking_interchange/README.md) · [Groups](../../experiments/12_group_benchmark/README.md) · [Roadmap](../../ROADMAP.md)

## Summary

Engineering 3 set out to ground Unison's journeys and comparisons in real-world evidence: timetable data, walking and interchange times, fares, and independent validation.

**What changed for users.**
* **Fares are right far more often.** On held-out benchmark journeys, exact fares rose from 11 to 21 of 50 and wrong fares fell from 9 to 6. The rest are now honestly unknown.
* **Bus services match the real evening.** 1,654 evening bus journeys that run only in school holidays are no longer offered on a school day.
* **Station complexes are joined up.** 287 rail platforms now connect properly to the rest of their station complex, for example West Brompton District to Southern, and Clapham Junction, Liverpool Street and Waterloo.
* **Walks and changes follow evidence.** Street walks follow measured OpenStreetMap path lengths. Station changes use TfL planner evidence where it exists.

**What was learned.**
* **The comparator was most useful for finding data defects.** TfL's Journey Planner is the best independent comparator available, but it is a heuristic. It skips departures that TfL's own published timetables list, so most remaining cases where Unison arrives earlier are TfL's choices, not Unison errors. The comparison's real value was exposing two data defects.
* **Agreement with TfL cannot tune walking or interchange times.** On held-out requests, agreement fell from 50.5% to 41.6% as the evidence-based changes went in. Most of the movement is one minute across the ±1-minute agreement threshold. Agreement with a heuristic planner cannot validate those models; measured observations can.
* **Recommendations hinge on unmeasured interchange times.** Shifting every assumed interchange by one minute changed the Balanced group recommendation in about half of the groups. Shortening them turned three "not worthwhile" groups into recommendations.
* **Where the remaining uncertainty lies.** It is in three places: mixed TfL and National Rail fares (point to point and still unknown), within-station change times (TfL never shows them), and real walking times.

**The two verification findings** from Astra's review of Engineering 2.1 are fixed (§2).

**Readiness:** Engineering 4 can start, with the adjustments in §9.

## 1. Research and how it shaped the work

Sources are in [docs/research/12-engineering-3-sources.md](../research/12-engineering-3-sources.md), each marked verified (checked here) or reported (stated by the source). Findings that changed decisions:

| Research finding | Decision |
|---|---|
| TfL's planner answers anonymously for past and future times and returns fares, but it is a planner with its own interchange model (recalibrated against Wi-Fi data at 55 stations in 2019) and default walking speed (4 km/h) | Use it as the independent comparator, but measure *consistency*, never treat it as truth. Planner comparisons differ systematically (Lahoorpoor and Levinson), so report bias and causes |
| A MOTIS or OpenTripPlanner comparison on Unison's own feeds would test the algorithm, which is already checked against brute force, not the inputs | Not built. An engine on the same inputs cannot validate ingestion |
| TfL's station data has topology (4,088 positioned points, 8,197 same-level paths) but no traversal times; its GTFS pathways carry neither length nor time | Station-internal times cannot be derived from TfL data alone. Recorded as a future input |
| Street networks are 14–50% longer than straight lines, with wide spread (Boeing); barriers matter | Measure London's walks directly (OSM sample) instead of trusting one factor |
| National Rail pay-as-you-go fares are point to point, not zonal (TfL) | A zonal National Rail table can only approximate. Verify it per cell, and keep mixed journeys unknown |
| Price-optimal routing is NP-hard in general (Euler and Borndörfer) | Keep pricing after search. Correct, verified prices matter more than fare-aware search at this stage |
| Rail minimum connection times live in the MSN/TSI files; the primary feed needs portal registration | Keep the GB GTFS conversion (6,312 published rules); no credentials are available here |
| Transfer reliability is a distribution (Eltved et al.; delay-robust routing) | Keep margins and fragility flags. Probabilistic reliability belongs with live data |

## 2. The two verification findings

| Finding | Root cause | Fix | Evidence |
|---|---|---|---|
| Replay accepted a walk recorded 600–820 s boarding a train at 790 s ("10 s spare") | Readiness came only from the edge rule (start + minimum), never from the recorded leg's end | One rule, `TransferEdge.board_after_sec` = max(minimum, walk), used by search, menus, the oracle, the split tree and replay. Replay also refuses boarding before the recorded leg ends | 7 tests; 4 fail on 2.1. Search now also refuses to board before a walk longer than its minimum ends, agreeing with brute force |
| Two travellers aboard one train with 50 s together left, needing 120 s, were told "no vehicle can carry them together" | The proof used each traveller's viable connections, which never include the ride in progress | The proof adds the ride in progress, and bounds achievable time together by the summed (clipped) duration of movements common to everyone's viable set. "No vehicle" is said only when nothing is common; otherwise "at most 0 min 50 s together" | A loose bound (200 s available on paper, 100 s really) is correctly *not* claimed as proof (`no_plan_found`) |

## 3. Benchmark (3D)

[Experiment 08](../../experiments/08_benchmark/README.md). The benchmark was generated once and committed before any comparison ran.
* **148 individual requests.** 108 station to station, across four distance bands and three evening time bands, plus 40 with bus-stop endpoints.
* **30 group scenarios.** Common origin, meeting at a destination, large groups of 6–12, strict requirements, and travellers already aboard.
* **Splits.** About a third is `dev`, used for calibration; the rest is `heldout`.
* **One correction after freezing.** The locks of G25–G27 had been serialized as key names only. They were restored from the generator's own values, and no request changed.

## 4. Timetable supply and the independent comparator (3A)

[Experiment 09](../../experiments/09_tfl_comparator/README.md).
* **Endpoint meaning matters as much as routing.** A TfL station code means the whole complex: Waterloo's Jubilee platforms for "London Waterloo", the K3 stop for "Hinchley Wood". The comparator therefore reports three endpoint models. Strict station endpoints were 30 minutes late in such cases.
* **Two data defects found, root-caused and fixed:**
  * **School-term operation.** 208 of 1,169 TfL timetable files mark journeys as running only in school term (33,902) or only in school holidays (9,247), against one school calendar. The parser ignored this, so on Friday 18 December (term; holidays from 21 December) 1,654 holiday-only evening bus journeys ran alongside their term-time counterparts. The parser now applies the calendar. An unknown calendar reference is counted as an ingestion exception, never guessed (snapshot v8).
  * **Station complexes.** Rail platforms (9100…) carry no TfL hub code; only their parent station (910G…) does. So 287 platforms at major interchanges were treated as separate stations joined by street walks with two 180 s access penalties. Platforms now inherit their station's hub. This also means the hand-entered London Bridge and Waterloo values never reached rail platforms in Engineering 1–2.
* **TfL's planner is not an earliest-arrival oracle.**
  * **The H12 case.** For I123 it skipped H12 departures at 21:35 and 21:47 that TfL's own published timetable for that stop lists, with no disruption. Unison's journey started on the 21:35.
  * **Skipped runs are common.** Of the "Unison earlier" requests, 8 bus, 9 Tube, 3 Overground, 3 National Rail and 1 Elizabeth line case have earlier runs of TfL's own route from TfL's own stop in Unison's graph that TfL skipped.
* **Bus timetables check out.** All 114 bus legs that could be matched to a Friday school-day schedule were confirmed against TfL's published Line Timetable, and none was contradicted. Another 10 had no such schedule and 2 had no timetable. Tube, DLR and Overground legs could not be checked: the endpoint returned no schedule for most station-level codes without a direction.

| Held-out (point model, product) | Agree ±1 min | Unison earlier | Unison later |
|---|---|---|---|
| Engineering 2 graph (v7) | 50.5% | 30 | 20 |
| After the data fixes | 48.5% | 32 | 20 |
| Plus TfL interchange evidence | 45.5% | 34 | 21 |
| Engineering 3 policy (plus OSM walking) | 41.6% | 34 | 25 |

The walking step moved 5 of its 6 flipped journeys from +1 to +2 minutes. The comparator measures consistency with a heuristic planner, so this table cannot say which configuration is closer to reality.

## 5. Fares (3C)

[Experiment 10](../../experiments/10_fare_evidence/README.md).
* **Zones (v9).** The StopPoint API adds zones for 128 of 281 zone-less stations. The rest lie outside the zones.
* **Verified tables.** Each class (TfL rail, National Rail) and zone pair was checked on two station pairs drawn from the timetable, where one train stays within the pair's zones, and queried in FareTo. Agreeing cells became verified values. Disagreeing cells are unknown, since they depend on special fares or operators.
* **Benchmark-filled gaps.** Two peak values the sample left open came from the dev split.
* **Mixed fares.** Mixed TfL and National Rail fares stay unknown apart from the one previously verified cell.

| Held-out benchmark journeys (50) | Exact | Wrong | Unknown |
|---|---|---|---|
| Before | 11 | 9 | 28 |
| After | 21 | 6 (at most 40p on National Rail; one 200p mixed; one 70p TfL) | 21 |

* **The memory-entered TfL values were wrong in 16 of 29 benchmark comparisons.** Zone 1 only is 300/310p, not 280/290p.
* **National Rail is not TfL's scale.** Zone 3 only is 270/300p against TfL's 220/230p.

## 6. Walking and interchanges (3B)

[Experiment 11](../../experiments/11_walking_interchange/README.md).

* **Walking.** 960 street-walk edges in 16 tiles were measured against OSM paths.
  * **Median right, spread not.** Circuity is 1.33 at the median (Unison 1.3), but 10% of edges are more than twice the straight line, and 3% have no path within three times plus 300 m, which suggests a barrier.
  * **New rule: path = 1.2 × straight line + 30 m.** It was fitted on the random tiles and validated on the river tiles, where walks more than 25% too short fall from 27 to 20 of 233. Walking speed stays 1.25 m/s (Fruin 1.3–1.4 in stations; TfL's default 1.11).
* **Station changes against TfL's planner.** The flat defaults were wrong in both directions: 7–11 minutes at West Hampstead, Vauxhall and Balham against 300 s, and 3 minutes or less at Highbury & Islington, Whitechapel and Canning Town against 300–420 s.
* **Survey of 228 planner journeys, separate from the benchmark.**
  * **What TfL reveals.** It never shows a walk inside one station, which yields only 12 stated walks (now allowances) and 129 upper bounds (which only shorten longer defaults).
  * **New provenance.** These enter as `tfl_planner_model`, below published rules and above every Unison default.
  * **Out-of-sample improvement.** On the benchmark's own changes, consistency with TfL rose from 83% to 86%.
* **A wrong first version.** It treated "no walk shown" as a 60 s change. It was caught before any result used it.
* **Own-station access stays 0.** On the dev split, adding 120–240 s collapses agreement with TfL (46% → 13–17%).

## 7. Groups and sensitivity

[Experiment 12](../../experiments/12_group_benchmark/README.md). Each scenario was capped at 180 s.

* **Outcomes across 30 groups.** 18 recommend a shared plan and 9 find none worthwhile. One strict pair has no plan in the searched candidates (stated as not proven), and 2 strict-requirement groups time out.
* **Onboard travellers.** One of the three onboard scenarios (G30) yields a shared plan with the traveller already aboard.
* **Replay.** 18,887 candidates replayed, 0 rejected; every category winner replays with its requirements and deadlines.
* **Travellers' own journeys against TfL.** 51 of 98 agree within a minute.
* **Performance is now the binding constraint.** Planning took a median of 46 s, a 90th percentile of 369 s and up to about 20 minutes, on a shared machine. The bounded menu search, which strict requirements and non-common origins need, did not finish in over 40 minutes on G25. Its catchments have about 46 origin and 50 destination stops per traveller.
* **Interchange sensitivity (±60 s on every assumed or estimated interchange, 27 groups).**
  * At +60 s the Balanced recommendation changed in 8 of 15 groups.
  * At −60 s it changed in 5 of 11 comparable groups, three groups went from "not worthwhile" to a recommended shared plan, and four timed out.
  * Every category winner replayed under both shifts.
* **The conclusion.** What Unison recommends depends heavily on interchange times nobody has measured. Measured times are a prerequisite for credible group advice.

## 8. Validation

* **Tests.** 101 tests, all passing except the documented Example A expected failure, offline in about 10 s.
* **New regressions.** These cover the two verification findings, school-term operation (fails on the old parser), hub inheritance, planner allowances and bounds, and the walking rule.
* **Mutation check.** All 30 rules caught when disabled, including 7 new Engineering 3 rules: change readiness, walk versus minimum, both conflict-proof parts, school terms, hub inheritance and planner bounds.
* **Every planner result still passes independent replay.** All category winners in the group benchmark replay with their requirements and deadlines.

**Verified, measured, or assumed:**

| Claim | Status |
|---|---|
| Bus departures Unison proposes exist in TfL's published timetable | **Verified** for all 114 legs with a matching schedule (none contradicted) |
| Tube, Overground and DLR departures | Not independently checked (timetable endpoint) |
| National Rail timetable | From the GB GTFS conversion; not checked against the primary feed |
| TfL-rail fares in verified cells | **Verified** against FareTo (19 of 25 held-out exact) |
| National Rail and mixed fares | Approximate or unknown, and labelled so |
| Street walking distance | **Measured** against OSM (sample); time still assumes 1.25 m/s |
| Station changes | TfL's planner model where surveyed; Unison defaults elsewhere (estimated) |
| Agreement with TfL's planner | Measured; not a correctness measure |

## 9. Recommendations for the next phases

1. **Get measured interchange and walking times.** No public source gives within-station times, and agreement with a planner cannot validate them. Ask TfL for its interchange time data (Wi-Fi recalibrated), or run a timed field study at the fragile-flag stations. Until then, surface uncertainty rather than tune.
2. **Add a station-pair fare source.** Mixed and National Rail fares are point to point. Add a cached FareTo lookup for the final journeys a user sees, as post-processing, never search. Mixed savings stay withheld until then.
3. **Import a full OSM network for walking.** Route every street walk on it instead of a corrected straight line; that is the only way to catch the 3% barrier cases.
4. **Performance before group-heavy work.** Group planning took up to about 20 minutes, and the bounded menu search does not scale to strict requirements with point catchments (two timeouts at 180 s; over 40 minutes uncapped). Engineering 4's dominance and suffix work is now on the critical path.
5. **Keep the comparator as a defect detector.** Rerun the benchmark when feeds change. A jump in disagreement found both data defects here.
6. **Endpoint identity in the product.** A user choosing a station means its complex. Expose station complexes as endpoints and keep point catchments for addresses.

## 10. Readiness

Engineering 4 can proceed.

**What holds:**
* Timetable supply has been checked against TfL and two real defects are fixed.
* Fares are verified where the evidence supports a zonal model and unknown elsewhere.
* Walking and interchange inputs carry their provenance and evidence.
* Every plan still replays independently.

**What does not hold yet:**
* That Unison's walking and interchange times match real passengers.
* That mixed fares are known.
* That large groups are fast enough.
