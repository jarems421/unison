# 02 — Collective journey model

Status: **Confirmed** product behaviours; suggested mathematical representations are **Research**, not implementation instructions.

## 1. Supported journey classes

All four combinations are V1 product requirements. Initial experiments may tackle narrower cases first; this does not reduce the target scope.

| Origin pattern | Destination pattern | Behaviour |
|---|---|---|
| Shared origin | Shared destination | Plan an efficient journey together. |
| Shared origin | Different destinations | Find a worthwhile common route and appropriate separation points. |
| Different origins | Shared destination | Discover effective joining points or synchronized shared services on the way to a common destination. |
| Different origins | Different destinations | Coordinate groups and subgroups over compatible segments, allowing joining and separation as necessary. |

A request can include a mixture: some travellers share origins or destinations while others differ. The V1 group cap is **12 people**, not six. Product support for twelve does not imply a guarantee that the same exact solver scales well to every such instance or that a global optimum is computationally cheap.

## 2. Journey-level concepts

These are product-level definitions, not prescribed data structures.

- **Traveller:** A person with an origin/current journey state and a destination.
- **Collective journey:** A coordinated set of individual journeys covering the travellers' travel goals. At least one useful shared segment is sought, rather than guaranteed irrespective of feasibility.
- **Shared segment:** A period of practical co-travel or shared movement; scheduled boarding, alighting and physical co-location must be compatible.
- **Joining event:** A traveller or subgroup becomes part of a shared segment after beginning from another origin, stop or time.
- **Separation event:** One or more travellers leave a shared segment and follow their own feasible onward journey.
- **Subgroup / preferred companion unit:** A subset of a larger group that should coordinate its travel together; membership can reflect travel goals or an explicit preference.
- **Party:** An authenticated, linked session between users for more advanced live coordination. The host's group and preferred companion subsets are distinct concepts; final product terminology and membership interaction design are deferred.
- **Individual leg:** Access, transfer or onward travel that a person performs independently, potentially before joining or after separating.
- **Travel goal:** The required destination of a person or set of people, with shared destinations represented only when intended.

## 3. Dynamic group formation

The routing engine should be able to:

- Discover a common route starting together when origins match.
- Discover where and when independently starting people can meet or board the same appropriate vehicle.
- Suggest a later departure to a person farther along a route, if that aligns them with another person's vehicle and improves the collective journey.
- Handle one traveller leaving at an earlier stop and others continuing.
- Support multiple separation points and subgroup formation; not force all travellers to stay together as one unit until a single split.
- Support a mixed group with more than one destination, including multiple people independently wanting the same destination.
- Allow a pair or smaller subset to travel together when keeping all participants together would be inefficient.
- Continue individual routes after splits or when a traveller has reached their destination.

Illustrative joining case: A boards a scheduled service at Station X. B is close to Station Y farther along that service. Rather than B travelling towards X or leaving unnecessarily early, Unison may recommend B leave for Y at a time that allows B to board the same service as A. It must account for actual access and waiting time; a nominal train connection does not justify an impossible boarding instruction.

**Not decided:** Whether arbitrary repeated split/rejoin patterns are required, general user-supplied earliest/latest availability windows, strict arrive-by constraints across multiple parties, and whether people can intentionally wait together after reaching their destination. Spontaneous and pre-planned journeys are confirmed; specific time-input semantics and optimization constraints are a research/product detail. The founder did not endorse optimizing a generic case where one unavailable friend happens to be ready later; the stated motivation was useful synchronization along the route. Do not generalise that into hard scheduling requirements without evidence.

## 4. Preferred companions and deliberate accompaniment

Explicitly selecting a particular companion to travel with (e.g., inviting them into a preferred party within a larger group) is a **strict co-travel requirement**, rather than just a tiny ranking bonus. The founder initially considered it a strong preference, then clarified that it should be strict because the invitation is for that reason.

The person(s) must still reach their intended destinations; strict co-travel does not mean physically remaining together for the entirety of an impossible trip. Research must formalise appropriate start/end semantics, the treatment of one person's earlier arrival or intentional separation, and preference conflicts.

Users should be able to explicitly request to accompany someone, knowingly accepting additional journey time. A longer route that allows particularly valuable companionship may be a chosen alternative. It is not the default for all groups.

When strict requirements conflict or cannot be satisfied reasonably, Unison should identify and explain the conflict, then allow the travellers to relax requirements. It should not silently ignore a preferred-companion requirement or manufacture a technically false solution.

The exact invitation/acceptance interaction, precedence among incompatible requests, withdrawal and availability-constraint semantics are deferred product details. Do not interpret the requirement as authorising one person to track or compel another person.

## 5. Feasible and useful shared travel

A separation point must be physically and temporally feasible. Staying on the same actual vehicle should not incur a fictitious alight/reboard delay or second fare; transferring to another vehicle needs realistic access/walking/waiting time. Meeting on the same line or heading in the same direction is not proof of sharing the same vehicle.

The chosen route may use a station different from the one ordinarily assumed, provided it gets both people to their real destinations conveniently. Optimising to the first person's doorstep at the expense of a disproportionate walk or detour for someone else is not automatically desirable. Accompaniment to a destination is an explicit use case, not a general reward to route past a sensible split.

The founder wants to avoid doubling back unless it genuinely produces a meaningful time saving. Prefer getting off when that is sensible; do not create redundant backtracking to increase nominal shared time.

### No worthwhile shared journey

This is a confirmed, explicit exception to the group-first principle.

1. Clearly state that no worthwhile shared route was found, rather than forcing a poor compromise.
2. Offer the fastest feasible separate journeys to each actual destination from the travellers' respective origins/current locations, as a conventional individual navigation app would.
3. Explain why collective travel is not recommended. Distinguish no useful shared result found from a proven global absence: if search coverage is limited, disclose that limitation rather than claiming proof.

Fully individual options should not routinely crowd the group recommendation list when useful shared options exist. The founder also highlighted very short journeys as a possible trivial exception (a journey of around three minutes was illustrative, not a fixed threshold).

## 6. Formulation consequences for research

The original Phase 0 common-origin, split-only model is an important special case, not the full approved product. A rooted branching arborescence alone does not cover all combinations above. Research must consider multi-origin, multi-destination, joining and splitting, timed synchronization, subgroup membership, explicitly required companionship and reoptimisation of a partially completed journey.

A feasible formulation should preserve each person's end-to-end itinerary and the collective coordination constraints rather than treating group routing as a single vehicle dispatch problem or a sum of independent route durations. See [07-research-agenda.md](07-research-agenda.md).
