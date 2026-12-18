# 01 — Product direction and identity

Status: **Confirmed**, unless explicitly marked Research, Proposed, Deferred or Future.

## 1. Product vision

Unison is a travel navigation application whose defining capability is efficient group travel. It is designed for two or more people travelling together to a shared location, leaving a shared location for their respective destinations, or travelling from different origins to different destinations while sharing useful portions of their journeys.

A typical group should not need to open several individual planners, compare each person's route manually, guess where to meet or separate, or accept a poor compromise just to stay together. Unison should plan a coherent collective journey and give each person a workable route to their own destination.

The useful outcome is not necessarily one physical vehicle all the way. It may be a common journey for most of the trip, a convenient meeting on an existing vehicle, a sequence of joins and splits, or coordinated smaller subgroups. Where a shared itinerary is genuinely worthwhile, it should reduce the difficulty of coordinating the journey while remaining competitive with individual travel in arrival time, fare, transfers and walking.

The app must plan sensible routes, not unusual ones for their own sake. It should surface unconventional options when they outperform, or offer a valuable compromise relative to, familiar routes.

## 2. Why this is different

Ordinary individual routing answers how one traveller gets to one destination. Collective routing must answer how a number of people can complete their own journeys efficiently while sharing transport when useful. Neither a conventional group holiday itinerary nor an overlap detector is sufficient.

The defining feature is active, jointly considered routing: alternative routes must be explored because the best collective outcome may not be present in the individually fastest paths. This does not imply that every successful answer must be novel or absent from an existing point-to-point planner's alternatives. A straightforward route or a good combination of existing alternatives is valid when it is the best outcome. The benefit is doing the coordinated planning reliably, transparently and conveniently.

## 3. Motivations and priorities

- **Convenience and efficiency:** The overriding product aim. Coordinate transport choices and reduce unnecessary separate planning; get everyone to their actual destination efficiently.
- **Companionship:** Make shared travel available and meaningful without rewarding pointless delays. Users may voluntarily choose more shared time.
- **Safety and comfort:** Travelling in company can matter, particularly when someone wants accompaniment. This is a preference and coordination objective, not a claim that every route is safe or a substitute for personal judgement.
- **Affordability:** Account for fares and show them transparently. A modest increase in travel time can be worthwhile when it yields meaningful savings.
- **Practicality:** Consider transfers, walking and journey continuity alongside time and cost. A destination-near station is useful only if it makes sense for the complete collective journey.

The app should favour smooth, uninterrupted travel over fragmented travel when the time difference is modest. Travellers should not be made to ride past a sensible separation point and double back merely to accumulate more shared minutes.

## 4. Audience and use cases

Primary initial audience: **couples and friendship groups**, with other groups (including organised outings and groups travelling together for practical reasons) also in scope. The founder expects urban group travel to be a substantial, recurring use case; the size and frequency of actual demand remain unvalidated.

Both spontaneous journeys and journeys planned ahead matter equally. Serve people who know London's transport network and visitors who do not. Tourists should not need local knowledge of stations or routes to make the application useful.

Representative use cases:

1. Two friends leave an event and travel home in different directions.
2. Two people at different points travel towards the same venue, joining en route where practical.
3. A group travels from one place to the same destination.
4. A group with mixed origins and mixed destinations joins and separates in sensible combinations.
5. Travellers choose to accompany one particular person for longer and knowingly accept the consequent trade-off.
6. A larger group splits into smaller compatible parties rather than forcing everyone to use one inefficient route.
7. An active journey encounters a missed stop, wrong vehicle, missed connection, disruption or a changed group plan and needs a revised recommendation.

## 5. Product positioning and success

V1 focuses primarily on group travel. The intention is not to immediately replace every established individual-navigation application. A good specialised product that serves a real need is a successful outcome; a mainstream transport platform specifically recognised for its group travel use case is a greater ambition.

Standalone individual routing is a logical expansion after collective functionality, and the underlying system must already calculate individual baselines and fallback journeys. Building a polished standalone navigation surface is distinct from having an individual routing algorithm; the founder expects reuse to make it much easier, but no implementation duration has been established.

Do not dilute the V1 focus by trying to reproduce an incumbent's entire feature set or creating a generic travel itinerary/social application. The intended differentiation is collective travel, with useful live navigation and transparent fares.

The product name is **Unison**. Its association with acting or moving together reflects the vision. Public brand/trademark/domain clearance is not part of this discovery decision and remains to be checked before launch.

## 6. What this is not

- Not a holiday itinerary or venue-selection product.
- Not merely a mapping tool that overlays independently selected shortest paths.
- Not a shared-taxi dispatch or transport operator.
- Not a system that maximises raw companionship minutes at any cost.
- Not a requirement to force a joint trip when no reasonable one exists.
- Not a claim that an alternative route must be invented where a conventional route is better.

## 7. Product scope ownership

Read [05-scope-and-release.md](05-scope-and-release.md) for confirmed V1 boundaries. Detailed visual design, account policies, commercial decisions and other secondary matters are intentionally deferred until they affect actual development. This document does not approve the original Phase 0 architecture, ranking weights, performance predictions or a particular backend language.
