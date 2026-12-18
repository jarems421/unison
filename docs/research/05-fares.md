# What can a traveller expect to pay?

R4 · OPT-04, OPT-09–13 · 18 December 2026

**Separate the published single fare, the additional charge given a person's existing travel, and the eventual settled bill.** Two friends on one vehicle can have different answers to all three. Give a per-person estimate, assumptions and tap instructions. Only add comparable estimates. A blank estimate must never help an option win Cheapest.

## Direct test

[Four FareTo lookups and journey comparisons](../../experiments/02_collective_checks/supplement-results.txt) · [Extraction](../../experiments/02_collective_checks/supplement.py) · [TfL single fare finder](https://tfl.gov.uk/fares/find-fares/single-fare-finder)

Filter on Adult and Pay as you go, ticket time and route description. These rows had a start date of 1 November 2026. Amounts in pounds. Verify the effective dates and applicable route when quoting again.

| From White City | Route description, abbreviated | Off peak | Peak |
|---|---|---:|---:|
| Peckham Rye | Default | 5.10 | 5.90 |
| Peckham Rye | Whitechapel, Shadwell or Canada Water | 3.10 | 3.60 |
| Peckham Rye | Avoid Zone 1 via Shepherd's Bush and Clapham Junction | 2.20 | 2.30 |
| Deptford Rail | Default | 5.10 | 5.90 |
| Bond Street | Default | 3.10 | 3.60 |

The orbital rail alternative has a **90p** off-peak advantage against the Canada Water rail fare under these assumptions. Comparing with default would give £2.90 and answer a different question. An origin/destination pair fails as a sufficient price key. A route description alone cannot prove a particular itinerary qualifies. Check interchanges, validator instructions and timing. The Peckham traveller staying aboard at Canada Water should not pay a new £2.20 Canada Water–Peckham fare because a companion left.

The [original sample](../../experiments/01_london_split_point_probe/results/latest_summary.json) had 32 missing prices among 173 options. In the supplemental queries the 20:07 Surrey Quays bus 47 to a walk for Deptford Rail returned 185p, and a 20:07 bus 47 to Deptford Bridge returned no total. Missingness can affect very similar routes. The [bus tariff](https://tfl.gov.uk/fares/find-fares/bus-and-tram-fares) at retrieval gave £1.85 for adult Hopper, superseding the older £1.75 assumption in Phase 0. The original £4.95 result is consistent with £3.10 plus £1.85. This sanity check alone cannot establish the billed fare.

## Pricing state to test

| Decision | Data needed and failure case |
|---|---|
| [Peak or off-peak](https://tfl.gov.uk/fares/find-fares/tube-and-rail-fares) | Use local touch-in time and tariff calendar. Ordinary weekday peak windows 06:30–09:30 and 16:00–19:00 exclude public holidays. Account for evening journeys into Zone 1 from outside and special routes such as Heathrow via Zone 1. A delayed boarding after the gate need not change the fare. A later gate entry might. |
| [Route evidence](https://tfl.gov.uk/fares/touching-in-and-out) | Preserve operator sequence, zones, entry, pink validator, exit and required touches. A missed pink touch may change inferred route. Mixed rail and Tube can differ from either alone. Maximum journey times and incomplete touches can trigger maximum fares. Check route/day limits before promising savings on long escorts. |
| [Out-of-station interchange](https://tfl.gov.uk/corporate/publications-and-reports/out-of-station-interchanges) | Model eligible exit to next entry with a directed time window. The physical minimum and fare maximum are different tests. A friend waiting outside may break the fare link. The current workbook and maximum-time matrix still need machine validation. |
| Hopper | Keep the first qualifying touch and same card/device, including any intervening separately charged rail leg. Test second touch after 59 vs 61 minutes, then three touches at 0, 45 and 80. A rolling window from the last ride underprices the third. Check negative Oyster balance exceptions. |
| [Caps](https://tfl.gov.uk/how-to-pay/pay-as-you-go/fare-capping) | Day 04:30 through 04:29, weekly Monday to Sunday. Carry zones, covered modes, prior eligible spend and medium. A rider capped in a smaller area can still owe more. Changing card/device breaks accumulation. A new destination can change the relevant cap. |
| [Travelcards](https://tfl.gov.uk/how-to-pay/season-and-paper-tickets/travelcards) and [Railcards](https://tfl.gov.uk/fares/free-and-discounted-travel/national-railcard-discount) | Check zones traversed, extensions and bus entitlement. Qualifying Oyster-linked Railcards can discount eligible off-peak fares and caps by a third. Check Disabled Persons rules separately. Avoid generic discounts for contactless, children, visitors or concession holders. |

No verified source here supplies the user's private spend history. Default to a labelled adult PAYG scenario when appropriate. Offer explicit user assumptions. Do not infer an exact marginal charge from a generic capped toggle. Example of a conditional calculation under a fixed, fully applicable cap with 50p remaining and no extensions or exceptions, either £2.20 or £3.10 would add 50p. The faster option could then win. This example illustrates sensitivity, without modelling settlement.

## Consequences for search

[Euler, Lindner and Borndörfer](https://arxiv.org/abs/2204.01326) use conditional fare networks and relaxed dominance for price-optimal earliest arrival. The applicable idea is to retain ticket state when future transitions depend on it. Consider two labels at the same stop, one 20p cheaper so far and one with a valid Hopper window. If the next bus costs the first rider £1.85 and the second zero, the ranking reverses. Prune only when every relevant continuation is at least as good under the competing fare state. Their method supplies no proof of complete London coverage.

First replay each traveller's **whole** itinerary as ordered fare events in integer pence. Keep provenance, validity, payment profile and uncertainty. Cache public tariff results by version, route, product and time class. Compare [rail fares data](https://raildata.org.uk/dataProduct/P-03ed70e9-cc9d-45f3-949b-45adffc70791/overview), FareTo and complete itinerary quotes. Confirm licences, update cadence, age and API allowance before bulk use. Rail ticket products alone do not reconstruct TfL account settlement. Inspect [existing engine support](02-code-and-reuse.md) against the boundary cases above.

Post-pricing a time-only shortlist can miss the cheapest journey. Retain diverse fare-relevant routes and search specifically for alternatives avoiding expensive transitions. On tiny cases compare post-pricing with exhaustive event replay. Escalate to fare-aware labels if misses matter. If intervals overlap show conditional trade-offs. If a fare is unknown, say “lowest known estimate among these options” and expose the gap. Validate every new supported fare class against independent official examples, including cases either side of a timing boundary. Private bill validation would require a separate consented study.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019].
