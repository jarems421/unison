# Experiment 10 · Unison's fares against TfL's official fares

18 December 2026 · [Benchmark comparison](run.py) · [Tariff cells](tariff_cells.py) · [Results](results/) · [Engineering 3 report](../../docs/engineering/05-credible-inputs.md)

## Question

Are the fares Unison shows each traveller right? Where they are wrong or unknown, why?

## Method

* **Reference.** TfL's Single Fare Finder data (`StopPoint/{from}/FareTo/{to}`): adult pay as you go, peak and off-peak, valid 1 November 2026 to 1 November 2027. It gives a default route plus named alternatives.
* **Benchmark comparison (`run.py`).** Every station-to-station benchmark request whose Unison journey is a single rail journey (70 of 108).
  * The reference is the alternative whose named stations the itinerary passes (or a Zone-1-avoiding alternative if the itinerary avoids Zone 1); otherwise the default route.
  * The time class follows TfL's weekday peak rule.
* **Tariff cells (`tariff_cells.py`).** For each fare class (TfL rail, National Rail) and zone pair, two station pairs are drawn from the timetable, where one train's calls stay within the pair's zones. This is independent of the benchmark.
  * A cell whose samples agree is verified.
  * A cell whose samples differ is not a single fare.
* **Zones.** Fare zones for 128 National Rail and other stations that TfL's station export omits come from TfL's StopPoint API (`python -m unison.ingestion.zones`, an input of the v9 graph).

## Results

| Benchmark journeys | Exact | Wrong | Unknown |
|---|---|---|---|
| Before, all 70 | 14 | 17 | 36 |
| After, all 70 | 34 | 7 | 26 |
| After, held-out only (50) | 21 | 6 | 21 |
| Held-out TfL rail (25), before → after | 10 → 19 | 8 → 1 | 5 → 3 |
| Held-out National Rail (7), before → after | 0 → 2 | 0 → 4 (at most 40p) | 7 → 1 |
| Held-out mixed (18), before → after | 1 → 0 | 1 → 1 | 16 → 17 |

* **The memory-entered values were wrong.** Zone 1 only is 300/310p (engine had 280/290p), Zones 1–3 at peak is 390p (engine 400p), Zones 1–4 at peak 480p (engine 460p), and so on.
* **National Rail is a different scale from TfL's.** Zone 3 only is 270/300p on National Rail against TfL's 220/230p. Zone 2 only differs by operator (220/230p or 270/300p). TfL itself says National Rail fares are point to point.
* **Some TfL cells are not single fares.** Zones 4–6 and 5–6 include special fares of 880–970p; between two Zone 6 stations one pair was free. These cells stay unknown.
* **Mixed TfL and National Rail fares** varied too much to tabulate and stay unknown, so savings on those journeys are withheld.

## Limits

* The reference is TfL's published single fare, not a traveller's settled bill: capping, Hopper chains across operators and out-of-station interchanges are not checked.
* Matching an itinerary to a named alternative route is a heuristic (one dev case matched a dearer alternative).
* Two samples per cell can miss variation.
