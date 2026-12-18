# What kind of problem is Unison?

[Audit](00-audit.md) · R1 and R3 · GRP-01–15 · OPT-01–08 · NAV-09–10

**Working answer.** Model each traveller's path through scheduled events and link paths when people actually travel together. A rooted tree is a useful restricted solver. An event model gives us a common way to check answers from several solvers. I found direct precedent for planning shared journeys on timetables. I found no basis for claiming mathematical novelty or a ready-made solution to all the product constraints.

## The closest work and where it breaks

### L1 · Sharing a scheduled service

Hrnčíř, Rovatsos and Jakob, [Ridesharing on Timetabled Transport Services](https://doi.org/10.1080/15472450.2014.941759), 2015. [Author manuscript](https://www.pure.ed.ac.uk/ws/files/19995448/jits2012_hrncir.pdf), especially §§3–6, algorithm 1, figures 8–10.

This paper directly treats several people's different origins and destinations and shared sections on scheduled services. Its starting point is a pool of trips. It groups likely matches, constructs individual plans, seeks improvements through best responses in a simplified domain and then matches shared parts to the timetable. The authors describe cost incentives for sharing. Their equilibrium argument depends on the planning assumptions, individual deviations and best responses. An equilibrium can be worse for the group than another equilibrium. The implementation discusses satisficing planners and a temporal feasibility stage. In particular, rejecting a timeless route at the last stage does not establish that all timetabled routes fail.

Three details change how I would reuse it.

1. The experiments use Yorkshire demand and 2010 schedules. Grouping demand across a day is markedly easier than getting two friends onto one departure in the next ten minutes. Their batch throughput is a poor proxy for one interactive request.
2. Their cost function rewards sharing. Figure 8's mean prolongation omits 8% of groups whose journeys more than doubled. Averages conditional on acceptable groups would hide the exact cases where Unison should explain the fallback. Preserve the tail and include rejected requests in denominators.
3. Our parties already know each other. Search within the party for compatible journeys. Retain subgroup proposals and best-response improvement as heuristics. Test a two-person coordinated move as well. If both must change trains to gain shared travel, neither has a reason to move alone.

I traced their earlier [strategic planning paper](https://arxiv.org/abs/1301.0216), the [doctoral treatment, chapter on ridesharing](https://cyber.felk.cvut.cz/teaching/radaUIB/disertace_Hrncir.pdf#page=73) and the [forward citation list](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1080/15472450.2014.941759?fields=title,citations.title,citations.year). The latter returned 32 citing titles in this investigation, including non-cooperative planning and vehicle matching. Title screening gives no reason to transfer their results wholesale. The thesis and earlier study share a research lineage, so counting them as independent replications would be misleading. OpenAlex metadata resolved [W2016612645](https://openalex.org/W2016612645) but its citation query was throttled. No runnable implementation of this exact study was verified.

### L2 · Joint pickup and meeting points

Shang et al., [Collective Travel Planning in Spatial Networks](https://ai.ruc.edu.cn/uploads/20210522/971e7583d13566ce9cccefe50e8b4b75.pdf) (2016, pp. 1132–33, indexed text, [extended abstract](https://doi.org/10.1109/ICDE.2017.36)). They select at most k meeting sites for several origins with one destination. Their objective has a facility-location interpretation. The add/drop/swap neighbourhood is transferable to candidate joins. The approximation ratio belongs to that particular cost structure. In Unison, moving a meeting point one stop can miss the last departure, giving an unbounded cost change. Retain the next feasible service during every local move.

A related [public transit thesis implementation](https://github.com/sanderjk5/meeting-points-public-transit-backup/blob/267d567a33b4687eb4aa258bd89f870131007b25/src/meeting-point-algorithms/query-processor.cpp#L54-L105) aggregates earliest arrivals using minimum sum and minimum maximum. The best station for meeting may be the wrong place to continue. If X is reached at 08:03 and 08:04 and the only shared departure is 08:03, X loses to Y reached at 08:05 and 08:06 with an 08:08 departure. Score feasible onward events as part of the same decision.

### L3 · Where the analogies end

* [Feldmann and Marx, directed Steiner networks](https://arxiv.org/abs/1707.06808) study minimum-cost subgraphs connecting prescribed terminal pairs. The distinction between rooted and more general demands matters. Their edge purchase cost counts an edge once. For two travellers on a 12-minute ride, Unison accounts for 24 person-minutes, 12 minutes in company for each and two potentially different fares. Their tractability results do not by themselves prove a complexity class for these product rules.
* [Zeng et al., shared-route planning queries](https://www.vldb.org/pvldb/vol13/p3517-zeng.pdf) optimise ridesharing vehicle assignments/routes under request constraints. Request filtering is interesting. A dispatcher can change a vehicle route while Unison chooses from departures. Similarly, standard collision avoidance would forbid desired co-occupancy. Capacity guarantees would need additional data.
* A single flow with unlabeled people can swap their destinations at a merge. Two unit demands require two labelled paths or an equivalent identity-preserving formulation. Ordinary flow costs also miss the benefits of using a common edge. Prices and consent attach to people.
* [RideR](https://play.google.com/store/apps/details?id=nl.riderapp.app) describes comparing friends' planned trips. [Meetro](https://www.meetro.co/) describes finding companions along a commute. Their descriptions motivate a strong overlap baseline. They establish neither joint alternative search nor market exclusivity. No live product audit was conducted.

## A finite reference problem

Fix a service snapshot, disruption version, query clock, admissible access paths, time horizon and transfer policy. Exactness is relative to these choices. Use service-day time plus a timezone-resolved instant and event order. Split zero-duration events into ordered phases, or explicitly close equal-time transitions without admitting zero-time cycles.

For person i fix origin or onboard state, readiness rᵢ, acceptable destination set including egress and any hard limits. Generate events for access, wait, board, ride, remain aboard during dwell, alight, walk, exit and arrival. A ride atom identifies a dated run, ordered pair of adjacent calls and where needed a train portion. A cross-platform change has different state from remaining aboard at the same stop. Preserve pick-up, set-down, through/portion restrictions and interrupted services. A walk can be shared only with compatible directed path, time and co-location. Represent joint walking explicitly or leave it unknown.

For a tiny time-expanded DAG, binary xᵢₑ marks use of edge e. At every node outflow minus inflow is +1 at i's start, −1 at i's sink, zero elsewhere. Link every private fare-state copy of the same physical ride to the same physical atom. Let bᵢₐ be the sum of i's edge uses mapped to atom a, at most one per passenger. Define pair co-travel yᵢⱼₐ using

```text
y <= b_i       y <= b_j       y >= b_i + b_j - 1        y binary
z_i,a = OR over j != i of y_i,j,a
shared_i = sum over movement atoms a of duration_a * z_i,a
```

The lower bound ensures the model cannot conceal co-travel. The OR avoids double-counting a passenger in a group of three. In a path formulation choose exactly one column per passenger and derive the same b values from column incidence. All paths can be enumerated on tiny instances. A finite menu establishes only a restricted optimum. An equivalent checker can replay each selected journey and form an event-to-passengers index without materialising all pair variables.

**Strict companion requests need a scope.** Test two meanings independently. A specified join-to-handover interval requires compatible ordered movement and waiting through that interval, with a witnessed join, no escape via separate walks, and an agreed end. Accompany-to-destination adds a shared arrival at the handover point and a feasible onward completion for the escort. Simply requiring both passengers to travel on all the same edges makes different homes impossible. Requiring only one coincident edge makes a one-stop token overlap sufficient. Neither is a safe implicit interpretation. Carry semantics as an input to experiments until chosen. A proposed relaxation should name the blocking condition and show consequences. On tiny instances remove one restriction at a time, rerun and shrink an infeasible set to an inclusion-minimal explanation. A timeout cannot certify such a conflict.

## Expressivity checks

| Case | Minimal test and expected behaviour |
|---|---|
| Same start and end | Two parallel runs reach D at 10. Independent tie-breaking picks different trains. Choose one ride for both if constraints allow. With identical travellers, one winning itinerary can be copied. |
| One start, two ends | A and B ride O–S on run t. A stays to D. B leaves for another line. Add a walk only to B. A's fare and arrival are invariant to B's split. |
| Two starts, one end | A rides into Y at 09:20. B needs four minutes to reach its platform plus one minute of margin for departure at 09:21. Suggest B leave by 09:16. A super-root cannot make the arrival states identical. |
| Mixed starts and ends | A joins B at X. B leaves at Y and A continues with C who boarded at Y. The sets {A,B} and {A,C} intersect without nesting. A split-only tree requires nested or disjoint traveller sets, so it cannot express this case even without any reunion. |
| Generalisation | A split followed by a reunion has two predecessor paths at the join. The event graph supports it. Whether to expose repeated reunions is deferred. |
| Active trip | Re-root A onboard before Y and B offboard at Y. Restrict A's next actions to physically valid continuation or alighting. Never restart both at the station entrance. |

For one passenger all sharing variables vanish. For a common-origin pair restricted to one split, each itinerary factors into a shared prefix and two suffixes given the full split state. This justifies a specialised join under those restrictions. For different origins the feasible shared departure is constrained by the last person to be ready on its platform. These reductions provide tests for any future implementation.
