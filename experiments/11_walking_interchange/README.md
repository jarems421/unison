# Experiment 11 · Walking and interchange evidence

18 December 2026 · [OSM circuity](osm_circuity.py) · [Interchanges vs TfL](interchanges.py) · [Calibration](calibrate.py) · [Survey](../../src/unison/ingestion/interchange_survey.py) · [Results](results/) · [Engineering 3 report](../../docs/engineering/05-credible-inputs.md)

## Questions

1. Are Unison's straight-line walking estimates close to real walking paths?
2. Are its station-change allowances close to TfL's, which TfL recalibrated against Wi-Fi movement data at 55 stations in 2019?
3. Which settings should the Engineering 3 policy use?

## 11a · Walking paths (OpenStreetMap)

**Method.**
* **Sample.** Twelve tiles centred on a seeded random sample of rail stations, plus four purposive tiles beside the Thames, reported separately. Old Street could not be fetched after retries.
* **Path lengths.** Each 1.6 km tile's walkable ways came from Overpass. For up to 60 street-walk edges per tile, both ends were snapped to the network and the shortest path was found.

**Results (960 edges).**
* **The median circuity is right; the spread is not.** Circuity is 1.33 at the median, against Unison's 1.3. But the 75th percentile is 1.54 and the 90th 1.97, and 10% of edges are more than twice the straight line.
* **3% may cross a barrier.** They have no path within three times the straight line plus 300 m.
* **Short walks are proportionally longest.** Under 100 m the median is 1.72; at 400–800 m it is 1.27.
* **Fit on the random tiles: path = 1.20 × straight line + 29 m.** Walks more than 25% too short fall from 118 to 75 of 697.
* **It holds out of sample.** On the river tiles, which were not used in the fit, they fall from 27 to 20 of 233.

## 11b · Station changes against TfL's planner

**Method.**
* **Comparison.** The 622 changes in TfL's benchmark journeys, each set against Unison's allowance for the same two stations.
* **Survey.** Separately, 228 survey journeys were run through TfL's planner, each chosen to change at a multi-line station (`python -m unison.ingestion.interchange_survey`). The survey never uses benchmark requests.

**Results.**
* **The flat defaults are wrong in both directions.** Of the 329 mappable changes, 272 were consistent, 40 conservative and 17 optimistic. TfL allows 7–11 minutes at West Hampstead, Vauxhall and Balham (Unison: 300 s), and 3 minutes or less at Highbury & Islington, Whitechapel and Canning Town (Unison: 300–420 s).
* **TfL never shows a walk inside one station.** Its allowance is hidden in the gap. The survey therefore yields only 12 stated walks, which become allowances, and 129 upper bounds. A bound can only shorten a longer Unison default.
* **A first version was wrong.** It treated "no walk shown" as a 60 s change, which would have made every same-station change 60 s. It was caught on inspection before any result used it.

## 11c · Calibration on the dev split

**Method.** Agreement with TfL on the 46 dev requests, for each combination of the two walking rules and five own-station access times (0–240 s).

**Results.**
* **No own-station access.** Any 120–240 s makes agreement collapse (46% → 13–17%), with Unison then later than TfL.
* **Walking rule.** The OSM fit moves agreement by one request (46% → 44%), which is noise. It is adopted on its measured evidence.

## Limits

* Sixteen tiles are not London.
* OSM path length ignores crossings, stairs and gradients.
* TfL's planner is a model, not a measurement.
* Within-station allowances remain Unison's defaults wherever TfL gave no bound.
