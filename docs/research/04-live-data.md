# Can we tell two people to board the same vehicle?

R4 / R5 · GRP-07, GRP-15, NAV-03–10 · 18 December 2026

A useful stop countdown can coexist with very weak evidence of which run is coming. This matters most when one friend is already onboard. A 20:05 departure on the right line may branch before the other traveller's destination. Unison needs to express three separate judgements. Is the service available? Which scheduled or extra run does this update describe? Did the person board it? The feeds below address the first two to varying degrees. The third requires [traveller evidence](08-navigation.md).

## Field probe of the public API

[27 request observations](../../experiments/02_collective_checks/observations.jsonl) · [Cross-snapshot checks](../../experiments/02_collective_checks/live-results.txt) · [Identifier comparisons](../../experiments/02_collective_checks/snapshot-results.txt) · [Method](../../experiments/02_collective_checks/README.md)

Three sequential sweeps from 03:11:54 to 03:16:26 UTC. Five rail lines, two buses, a status request and a station lookup each time. The first and last queries in a sweep see different instants. This was a deliberately limited overnight capture. It measures what a client received. No station observations, independently clocked departures or peak-period sampling were available.

| Line | Prediction rows across sweeps | Result that changes an implementation |
|---|---:|---|
| 24 | 212 | 74 distinct stops, all in the corresponding timetable union. Each record had tripId. No tripId exactly matched a sampled line's scheduled code fields. |
| N1 | 569 | 164 of 165 distinct stops matched. First sweep had eight distinct trip strings and six vehicles. Same failed trip join as 24. |
| Victoria / Jubilee | 41 / 2 | No populated tripId. Location text can inform progress. It needs its own interpretation. |
| Elizabeth | 112 | No populated tripId. 29 records had a nonempty platform field saying the platform was unknown. |
| Windrush / DLR | 0 / 0 | Three empty arrays per line. No conclusion about daytime support. |

* All five rail statuses read “Service Closed” on each sweep. Prediction rows still appeared. This can arise from forecasts, operational movements or inconsistent horizons. The sample cannot identify the cause. A line-level alert also cannot determine every branch's boardability.
* 42 of 936 predictions had an expected arrival earlier than receipt. 14 had passed their supplied timeToLive. The sets may overlap. HTTP Age on the first 24 response was 47 seconds while the median record age was 68.9 seconds. Distinguish request latency, cache residence, record age and prediction horizon. A response may be fresh at one layer and stale at another.
* Match unique nonempty (vehicle, trip, stop, direction) keys in adjacent observations of the same line. On 24 the two comparisons had 63 and 60 matches, with maximum absolute revisions of 88 and 79 seconds. On N1 the counts were 177 and 179 with maxima of 190 and 192 seconds. All four medians were zero. These are revisions conditional on matching. They exclude disappearances and cannot measure forecast accuracy. A repeated cached prediction can also produce a zero revision.
* The initial Herne Hill string returned 404 three times. [Lookup by name](../../experiments/02_collective_checks/supplement-results.txt) yielded 910GHERNEH, which returned an empty array. Distinguish bad input, no forecasts, source outage and no service. Retain the bad identifier as a negative control.

### What the failed join actually rules out

The test pooled all PrivateCode, JourneyCode and VehicleJourneyCode text for the corresponding bus line in [these dated bundles](03-london-data.md). Zero exact string matches rules out a convenient literal equality for these observations. It says nothing decisive about transformations, other fields, different timetable vintages or a publisher crosswalk. The [Countdown specification, p.29](https://content.tfl.gov.uk/tfl-live-bus-river-bus-arrivals-api-documentation.pdf#page=29) describes an internal iBus identifier in a related interface. Do not assume its semantics transfer to a similarly named Unified API field. A vehicle may carry several trips in sequence. A stop can recur on one trip.

Test a layered matcher. Keep original IDs and service dates. Prefer documented instance identifiers. Otherwise partition by operator, line, direction, service day and reachable trip pattern. Use the ordered upstream and downstream calls, branch, dispatch slot, observed stop progression and plausible offset. Keep multiple hypotheses through a common corridor. Re-evaluate when a short turn, diversion or cancellation breaks the sequence. Leave ambiguous evidence at the stop or corridor level. A nearest-time join can switch vehicles precisely when delays bunch departures.

For validation, collect examples with independent run identity, timestamps and stop/branch confirmation. Include diversions and duplicates. Hold out whole days and routes. Report accepted correct, accepted wrong, abstentions, time to stable identity and switches per journey by mode. Missing truth stays unscored with a coverage denominator. If labels are unavailable, limit claims to internal consistency. A countdown-only product can still be useful on a line that fails this test.

## Sources to combine and test

| Evidence | Useful handling | Gaps |
|---|---|---|
| [TfL arrivals, status and disruptions](https://content.tfl.gov.uk/example-api-requests.pdf) / [API](https://api.tfl.gov.uk/) | Poll relevant stop or line scopes centrally. Use validity periods, affected stops, direction and severity. Check planned works separately from today's predictions. Give full station closures precedence over an inferred entrance. | Diversion prose may not identify exact replacement stops. Planned last departure needs calendar, works, directional calls and live cancellation checks. Silence is ambiguous. |
| [Darwin](https://www.nationalrail.co.uk/developers/darwin-data-feeds/) and [marketplace push](https://raildata.org.uk/dashboard/dataProduct/P-3f10bf96-d8e8-4041-aa5e-d75d82c45c4e/overview) | Seek passenger-facing rail forecasts, actuals, platforms, changes and cancellations. Check current feed version, entitlement, replay, message identifiers, timetable join and forecast suppression. National Rail describes free push access and a SOAP usage allowance. | Product registration and terms apply. No subscription was activated. Inspect an authorised snapshot plus deltas before assuming usable mapping into converted GTFS. Compare shared operators with TfL on identical dated runs. |
| [Network Rail feeds](https://www.networkrail.co.uk/who-we-are/transparency-and-ethics/transparency/open-data-feeds/) | Movement or schedule-change evidence can corroborate or explain Darwin changes. Keep technical locations distinct from public platforms. | A movement event alone cannot establish public pickup, cancellation policy or a person's position. |
| [DfT BODS](https://www.gov.uk/guidance/find-and-use-bus-open-data) | Evaluate SIRI-VM vehicle timestamps, coordinates, line and journey identifiers at the London boundary and in the Midlands. | Mandatory coverage differs by area. Arrival forecasts and vehicle observations serve different roles. No London-wide GPS entitlement established. |
| [Historical service performance](https://raildata.org.uk/dashboard/dataProduct/P-2dfd6e84-c3e7-460f-8b3c-ac201d259f51/discussion) | Investigate per-call rail residuals, cancellations and missed interchanges. Record forecasts as issued where permitted. | Final actuals do not reconstruct the forecasts seen at planning time. Verify missing trains, retention, licensing and inclusion of disrupted days before training. |

## Update contract and reliability experiment

Keep immutable timetable versions and a versioned overlay of dated calls. For each observation store origin, source timestamp, receipt, expiry, prediction versus actual, match alternatives and applicability. [GTFS Realtime reference](https://gtfs.org/documentation/realtime/reference/) and [best practices](https://gtfs.org/documentation/realtime/realtime-best-practices/) are useful comparisons for identity, stop sequence, cancellations and freshness. They do not set the behaviour of TfL JSON.

1. Interpret full snapshots, deltas, explicit cancellations and absent forecasts according to their own contract. Deduplicate retries. Detect gaps and resynchronise. Do not let a late packet reverse a later cancellation without evidence of reinstatement. Store supersession reasons.
2. Patch touched runs and transfer opportunities. Re-sort disrupted departures or recheck overtaking assumptions. A skipped stop disables boarding/alighting there while a through passenger may continue. A platform change modifies the transfer graph. Extra trips need new dated calls. Revalidate any index pruned on scheduled times.
3. Pin planning and explanations to one consistent version. Index active plans by downstream calls, stations, required joins and contingent branches. Re-evaluate this dependency set first. A new faster service outside that set requires periodic wider refresh if optimality matters. Compare repaired results with full recomputation after each test update.
4. Under outage retain a labelled scheduled option where physically plausible, expose last update, and avoid relying on a short uncertain connection. An explicit closure must not evaporate because a poll failed. For a last connection check the next viable alternative across the service-day boundary. If none is supported, show that exposure before the group separates.

For a group connection evaluate departure minus the **latest** plausible platform readiness of required travellers. Estimate joint success from whole-day replay preserving shared train delays, platform changes and correlated walks. Multiplying separate probabilities assumes independence. Compare against deterministic minima and conservative buffers, reporting calibration, missed joins, worst individual delay and chance of no onward service. Log what was knowable at the decision time. Reserve later outcomes for evaluation. A three-minute forecast revision in this sample motivates the experiment, without fixing a universal safety margin.

### Operating envelope

For each independently polled resource count 60 divided by its interval in seconds, sum, then budget retries and bursts. For illustration, 200 resources every 30 seconds mean 400 requests/minute before retries. The [TfL terms](https://tfl.gov.uk/corporate/terms-and-conditions/transport-data-service) and actual subscription both constrain this. Aggregation can reduce calls while increasing bytes, decode time and staleness. Coalesce subscriptions across parties, use cache validators where supported, back off on throttling and expire idle interests. Record compressed and parsed bytes, CPU and quota headroom. Retained bytes scale with observed ingress times permitted retention times replicas. No throughput or monthly hosting claim follows from this short capture.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019].

## Follow-up on the extra N1 stop

[Five additional queries](../../experiments/02_collective_checks/sequence-results.txt) overturn a tempting diagnosis. The NaPTAN-active Charlton Station / Woolwich Road stop 490001058F was absent from both current N1 sequence responses (84 and 91 stops) as well as the timetable union. Yet the stop's own line list included N1, consistent with the observed predictions. The outbound sequence included 490001058E. The later disruption list was empty. This cannot rule out an earlier diversion, a variant, different effective dates or stale metadata. Never silently substitute E for F. Compare coordinates, stop pole and direction against an observed service before offering this as a joining point. Separately, TfL resolved 490000283N to Brabham Court despite its absence from the inspected NaPTAN extracts. A failed join need not mean an invented stop.
