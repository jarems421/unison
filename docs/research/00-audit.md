# What the original London probe establishes

18 December 2026 • [Requirements](../product-discovery/06-requirements-register.md) • [Reproduction](../../experiments/02_collective_checks/audit.py) • [Comparison](../../experiments/02_collective_checks/audit-results.txt)

## The question under test

Would a person planning for friends find a useful journey they would otherwise miss? One success would be coordinating the same departure from different boarding stations. Another would be choosing a better place to part. In both cases every traveller needs a complete journey including a feasible exit. The strongest practical competitor is a person coordinating good individual alternatives. This is a tougher comparison than taking the first suggestion on each phone.

I reviewed the root instructions, roadmap, four Phase 0 reports, two ADRs, Experiment 01 including code and processed results, and the ten product discovery files at [7774e54](https://github.com/jarems421/unison/tree/7774e540a8993350d02156baeec8ad4e784ad32f). The [decision register](../product-discovery/09-decision-and-traceability-register.md) resolves the scope conflict. The one-origin branching case remains an important benchmark. The target includes all four origin/destination patterns, groups of 2–12, staggered joining, strict companions, useful subgroups and recovery during travel. Repeated reunion and the precise companion interval still need product decisions.

## Independent replication

I ran an unchanged copy of [the original script](../../experiments/01_london_split_point_probe/probe_split_points.py) anonymously, against the same 18 December 19:30 request, outside its original directory. All three processed scenario objects matched exactly. These were journey planner responses for future travel. Neither run observed passengers catching services.

| Measure | Historical run | Repeat |
|---|---:|---:|
| Finish time UTC | 01:38:40 | 03:17:32 |
| Requests / journey records | 53 / 173 | 53 / 173 |
| Missing total fare | 32 | 32 |
| HTTP sum, seconds | 54.89 | 239.34 |
| Median / p95, seconds | 0.716 / 3.219 | 3.676 / 10.331 |
| Wall seconds including throttle | 119.91 | 304.42 |

Latency includes this client's network path and overlapped other research activity. The 53 calls include shared queries cached across cases. The 173 include partial journeys, different modes and repeated corridors. These observations establish neither a provider SLA nor a London-wide fare omission rate.

## Recompute using the same clock

For each person take the minimum final arrival among returned independent options leaving no earlier than 19:30. Subtract it from the last arrival of each stitched candidate, using the split arrival when that person finishes there. This saved dataset fits on one evening. Production must preserve full dates and service days.

* Across 21 candidate plans, **13 of 45 traveller-level detours change**. Five results still beat a returned reference. Investigate transfer gaps and limited alternative sets before attributing an improvement to group search. Repeated examples are correlated.
* Herne Hill's 19:30–19:58 via Brixton is already option one. The 25-minute 19:39–20:04 journey consumes 34 minutes from readiness. The purported six-minute improvement becomes zero. The first Victoria departures align in the earliest alternatives. The summary cannot establish a common physical train. This remains a useful coordination example.
* White City to Peckham Rye via the orbital option arrives 20:30 versus 20:17, giving a 13-minute arrival difference. The four-minute duration gap omits nine minutes of additional initial wait. The London Bridge full option arrives 20:25, eight minutes later than the reference, despite a two-minute duration gap.
* The Jubilee-to-mainline stitch at London Bridge allows two minutes. A full option shows nine minutes between its arrival and onward departure. The latter includes possible waiting, so neither figure measures the minimum walk. Five stitched outcomes change mode with zero scheduled gap. Nine have zero gap and an identical line label. Those require separate checks for legal through travel.
* The 35 minutes from White City to Surrey Quays include 12 + 13 + 2 = 27 scheduled riding minutes, with eight minutes between legs. Even the headline 26 minutes to London Bridge includes a five-minute gap. Report riding, walking and waiting separately where identifiable.

## Defects and discriminating checks

| Implementation detail | Risk | Test or replacement |
|---|---|---|
| Minimum reported duration and separately shifted starts | Wrong detour, false ranking | Compare clock arrivals, show later leave-at opportunities separately |
| Unique mode/line signatures, first two only | Later synchronised departure can disappear | Preserve trip instances until the group decision |
| Prefix based on common names and route option zero | Same line five minutes apart counts, different alights among three lose partial overlap | Intersect ordered service-day segment IDs, track the people on each |
| Empty filtered onward set falls back to all results | Can accept a departure before arrival, clamping the wait to zero | Reject or mark incomplete. No negative gap occurred in this sample |
| Arrival formatted as HHMM with original date | Midnight can move continuation back one day | Test 23:58 through 00:04 and clock changes |
| Initial onward service name equals last shared line | A later train on the same line can trigger a false through flag | Require confirmed continuing run or explicitly linked through service |
| Handpicked hubs and one onward winner per person | Cannot establish a global or hierarchical optimum | Test search against a finite oracle, then a wider timetable |
| Missing fare field counted via nested dict access | Explicit null object or empty result set can instead raise a runtime exception | Exercise null, empty, partial, rate-limited and unavailable cases |

Carbon's central warning about joining independent HTTP legs survives. The evidence supports retaining continuous path state. It does not determine implementation language, hosting budget, optimality, feasibility of custom fare rules or reliable automatic train recognition. The preserved historical documents may still describe these as settled.
