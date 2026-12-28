# Engineering 3 · Sources and what each established

18 December 2026 · Research for [Engineering 3](../engineering/05-credible-inputs.md) · Earlier bank: [README](README.md)

Each entry says what the source *establishes* and how it was used. "Verified" means checked directly in this repository (a download, an API response or a measurement). "Reported" means stated by the source and not re-checked here.

## Independent comparison of journeys

| Source | What it establishes | Use in Engineering 3 |
|---|---|---|
| [TfL Unified API, Journey Planner](https://api.tfl.gov.uk/) (probe 18 Dec 2026) | **Verified:** anonymous `JourneyResults` answers for today's past times and for future dates, and returns PAYG fares per journey | The independent comparator: different data pipeline, different engine, TfL's own interchange model |
| [TfL API portal FAQ](https://api-portal.tfl.gov.uk/faq), [TfL tech forum on quotas](https://techforum.tfl.gov.uk/t/what-is-the-rate-limit-or-quota-for-the-api/22) | **Reported:** anonymous use is limited to 50 requests a minute; a subscription key allows 500 | Comparator and fare scripts throttle to at most 40 requests a minute |
| [TfL press release PN-132, 5 Nov 2019](https://tfl-newsroom.prgloo.com/news/tfl-press-release-first-improvements-to-customer-information-from-depersonalised-wi-fi-data-go-live), [Railway Gazette](https://www.railwaygazette.com/uk/london-journey-planner-tweaked-to-incorporate-data-analytics-insights/55027.article) | **Reported:** TfL changed planner timings at 55 stations after Wi-Fi data (about 2.7 billion points) showed that interchanges took longer than allowed. Biggest changes at Baker Street, Canada Water, Earl's Court and Notting Hill Gate | TfL's interchange allowances are calibrated against observed movement, so they are the best available evidence for station changes, though still a model |
| [TfL tech forum: hidden assumptions](https://techforum.tfl.gov.uk/t/hidden-assumptions-in-journey-planners-tube-routes/3398), [walking speed reply](https://techforum.tfl.gov.uk/t/finding-direct-connections-between-stations/2740?page=2) | **Reported:** the planner's default walking speed is about 4 km/h (1.11 m/s); interchange data is held between station areas (entrance, concourse, escalator, platform) | Unison's 1.25 m/s is faster than TfL's default; TfL times are compared, not copied |
| [Lahoorpoor and Levinson, Transit Travel Time Machine](https://ses.library.usyd.edu.au/handle/2123/21351) | **Reported:** OpenTripPlanner times averaged 2.8 min above Google Maps on 30 Sydney stations | Planner comparisons differ systematically; report bias and spread, not just agreement |
| [ISPRS 2026, OTP and R5 on Japanese GTFS](https://isprs-archives.copernicus.org/articles/L-4-W1-2026/355/2026/isprs-archives-L-4-W1-2026-355-2026.pdf) | **Reported:** discrepancies concentrate at specific origins and destinations | Stratify requests and root-cause the outliers, rather than averaging them away |
| [MDPI review report](https://www.mdpi.com/2073-431X/15/1/58/review_report) | **Reported:** a reviewer criticised qualitative planner comparisons and asked for quantified differences and checks for systematic bias | Comparator reports signed differences, route-signature agreement and causes |

## Interchange and walking

| Source | What it establishes | Use |
|---|---|---|
| [TfL station data (detailed)](https://api.tfl.gov.uk/stationdata/tfl-stationdata-detailed.zip) (in `data/raw/station.zip`) | **Verified:** 510 stations, 4,088 positioned station points on levels, 8,197 same-level paths, 574 lifts, 115 step-free interchange distances. No traversal times | Topology exists but is untimed. Recorded as a future input |
| [TfL station GTFS export](https://api.tfl.gov.uk/stationdata/tfl-stationdata-gtfs.zip) | **Verified:** 5,115 pathways with mode and direction, no `length` or `traversal_time` | Cannot time interchanges on its own |
| [GTFS pathways reference](https://gtfs.org/getting-started/features/pathways/) | **Reported:** `traversal_time` is the average walking time; empty means no estimate | Confirms the TfL export carries no timing |
| [Boeing, Morphology and Circuity of Walkable and Drivable Street Networks](https://arxiv.org/abs/1708.00836) | **Reported:** network distances are at least 14% and sometimes over 50% longer than straight lines in 40 US cities; walking is more direct than driving | Unison's 1.3 detour factor is plausible on average. The spread and the barrier cases are the risk, which led to measuring London directly |
| [Fujiyama, walking speed](https://discovery-pp.ucl.ac.uk/id/eprint/145191/1/Fujiyama_WalkingSpeed.pdf), [Fruin (1971) as cited there](https://discovery-pp.ucl.ac.uk/id/eprint/145191/1/Fujiyama_WalkingSpeed.pdf) | **Reported:** average station walking speeds of about 1.3–1.4 m/s (Fruin); much slower on stairs | Speed assumptions are bounded by sensitivity runs, not fixed |
| [TU Delft pedestrian report](https://repository.tudelft.nl/file/File_19e4bf28-2b8d-41c8-9a68-12b805c133d3?preview=1) | **Reported:** about 0.68–0.77 m/s on stairs and 0.82–0.88 m/s on escalators | Level changes dominate interchange time; flat-distance models underestimate deep stations |
| [Eltved et al., transfer walking time distributions (DTU)](https://orbit.dtu.dk/en/publications/estimation-of-transfer-walking-time-distribution-in-multimodal-pu/) | **Reported:** smart-card data gives a *distribution* of transfer walking times, with a separate group doing activities | A single minimum hides spread; Unison keeps margins and fragility flags |
| [Baum et al., ULTRA](https://arxiv.org/abs/1906.04832v3) | **Reported:** most transit algorithms cap walking or require a transitively closed footpath graph; restricting walking has a measurable cost | Unison caps street walks at 400–800 m; the comparator checks what that cap loses |
| [MOTIS](https://github.com/motis-project/motis), [PPR](https://www.github.com/motis-project/ppr) | **Reported:** MOTIS can route transfers over OSM (`use_routed_transfers`, off by default) with a pedestrian profile | Established engines route walks on OSM; Unison should too once the network is imported |
| [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API), [forum note on quota](https://help.openstreetmap.org/questions/52384/very-restrictive-usage-limit-on-the-overpass-api-since-a-while) | **Reported:** about 10,000 requests a day per IP on the main instance; heavy users should use extracts | OSM sampling uses small, cached queries; a London-wide network needs an extract |
| [OpenRailData wiki, DTD timetable](https://wiki.openraildata.com/index.php/DTD:Timetable), [forum on minimum connection times](https://groups.google.com/g/openraildata-talk/c/lrXVmN9wf_A) | **Reported:** rail minimum connection times are in the MSN file, with operator-specific times (TSI) and fixed links (ALF) | Unison's rail interchange rules come from the GB GTFS conversion of these files (6,312 published edges) |
| [RDG timetable data](https://www.raildeliverygroup.com/our-services/rail-data/timetable-data.html), [National Rail Data Portal](https://wiki.openraildata.com/index.php/National_Rail_Data_Portal) | **Reported:** the primary rail timetable needs portal registration | Not used: no credentials in this environment. The GB GTFS conversion remains the rail source |

### Added 28 December 2026: change times

| Source | What it establishes | Use |
|---|---|---|
| [TfL's LU, LO and DLR interchange values](https://www.whatdotheyknow.com/request/289110/response/709528/attach/3/LU%20LO%20DLR%20interchange%20values.xls), FOI release | **Verified:** 355 stations, 339 timed entries, 330 read as changes between lines. **Reported:** maxima, set after site visits, about 2013 | The main change times for trial timetables. Not cleared for republishing |
| [Diamond Geezer on the sheet](https://diamondgeezer.blogspot.com/2015/10/tube-ticket-gate-times.html), [2024 request to TfL](https://www.whatdotheyknow.com/request/london_underground_within_statio) | **Reported:** how the values were made; TfL said it holds no newer version | Why rebuilt stations are treated cautiously |
| TfL station data (`station.zip`) | **Verified:** platform positions and levels, but no stairs, lifts or escalators | Predicting changes the sheet leaves out |

## Fares

| Source | What it establishes | Use |
|---|---|---|
| [TfL FareTo / Single Fare Finder](https://tfl.gov.uk/fares/single-fare-finder) (probe 18 Dec 2026) | **Verified:** `StopPoint/{from}/FareTo/{to}` returns dated adult PAYG peak and off-peak fares per route description (valid 1 Nov 2026 to 1 Nov 2027) | The fare oracle for verification and the station-pair evidence table |
| [TfL National Rail PAYG fares](https://tfl.gov.uk/fares/find-fares/national-rail-fares-beyond-zone-9) | **Reported:** single rail fares are point to point, not zonal, and can vary by direction, time and day | A zonal scale for National Rail is structurally wrong; rail needs station-pair evidence |
| [TfL press release, July 2018](https://tfl.gov.uk/info-for/media/press-releases/2018/july/pay-as-you-go-fares-information-added-to-tfl-s-journey-planner-and-open-data-feed) | **Reported:** PAYG fares were added to the Journey Planner and open data | Journey-level fares from the comparator are a second, itinerary-specific check |
| [Euler and Borndörfer, Price Optimal Routing](https://arxiv.org/abs/2204.01326v3) | **Reported:** price-optimal routing with zone fares is NP-hard in general; conditional fare networks with McRAPTOR solve real cases | Keep post-pricing for now; route-specific fares matter more than fare-aware search at this stage |
| [TfL out-of-station interchanges](https://tfl.gov.uk/corporate/publications-and-reports/out-of-station-interchanges) | **Reported:** OSIs let a passenger change stations without paying twice, within time limits that vary | Not modelled yet; a known source of fare error |

## Reliability and collective routing

| Source | What it establishes | Use |
|---|---|---|
| [Dibbelt, Strasser and Wagner, delay-robust journeys](https://i11www.iti.kit.edu/extra/publications/dsw-drjtn-14.pdf), [Bast et al. survey](https://arxiv.org/pdf/1504.05140) | **Reported:** robust routing keeps a viable backup if a transfer is missed; reliability can depend on buffer time | Supports the fragility flags; a probabilistic version belongs with live data (Engineering 6) |
| [Probabilistic delays for train journeys with transfers](https://arxiv.org/html/2504.17479v1) | **Reported:** transfer success can be modelled from delay distributions | Same |
| [Ali, Banerjee and Prasad, multimodal group trip planning](https://arxiv.org/pdf/2502.03144v2), [trip-based group nearest neighbour](https://arxiv.org/pdf/2509.00173) | **Reported:** group trip planning minimises an aggregate cost or a meeting location; none models staying together on vehicles and splitting | Unison's collective objective is still distinct; Engineering 3 keeps inputs credible for it |

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights. Map data © OpenStreetMap contributors (ODbL) where used.
