# Engineering 4 · Sources on search performance and collective routing

19 December 2026 · Research for [Engineering 4](../engineering/07-collective-scale.md) · Earlier: [Engineering 3 sources](12-engineering-3-sources.md)

"Reported" means stated by the source and not re-checked here; "measured" means checked in this repository.

## Routing algorithms and pruning

| Source | What it establishes | Use in Engineering 4 |
|---|---|---|
| [Delling, Pajor and Werneck, RAPTOR](https://i11www.iti.kit.edu/extra/publications/dpw-rbptr-12.pdf) | **Reported:** round-based search; McRAPTOR keeps a label bag per stop and round for extra criteria; target pruning discards labels the best known target arrival already dominates | Applied as exact bound pruning: a split-tree stop label from which some member cannot meet their deadline is never inserted (one comparison against each stop's latest feasible ready time) |
| [Dibbelt et al., Connection Scan](https://arxiv.org/abs/1703.05997) | **Reported:** earliest-arrival and profile scans over sorted connections | Unison's exact individual layer already follows this and is kept |
| [Early Pruning for public transit routing (2026)](https://arxiv.org/abs/2603.12592) | **Reported:** sorting transfers by duration and stopping the transfer loop once no transfer can beat the best target arrival cuts query time by up to 57% on Switzerland and London; correctness holds for criteria non-decreasing in transfer duration | Same principle as bound-based pruning: stop expanding what provably cannot help |
| [FLASH-TB](https://arxiv.org/pdf/2312.13146), [T-REX](https://arxiv.org/pdf/2605.18778) | **Reported:** trip-segment pruning against the best target arrival; checking per segment rather than per event can be cheaper | Prune at coarse granularity where checks are costly |
| [Scalable bicriterion Trip-Based Routing](https://arxiv.org/pdf/2111.06654), [Potthoff thesis](https://i11www.iti.kit.edu/_media/teaching/theses/ba-potthoff-20.pdf) | **Reported:** trip-based search is faster than McRAPTOR on real networks for arrival and trips; it needs preprocessing of transfers | Not needed: profiling showed the bounded label searches, not scan cost, dominated menu time. They were replaced by exact constructions through each candidate run from scans already done (report §4) |
| [Baum et al., ULTRA](https://arxiv.org/abs/1906.04832) | **Reported:** precomputed walking shortcuts for unrestricted walking | Relevant once a full OSM network exists (Engineering 3 recommendation) |
| [Bast et al., Route Planning in Transportation Networks](https://arxiv.org/pdf/1504.05140) | **Reported:** Pareto sets can grow exponentially; relaxed dominance and (1+ε)-Pareto sets give polynomial size | Bounding candidate sets is legitimate only with a stated quality loss. Menus and the large-group beam stay bounded and say so; every speed-up in Engineering 4 is exact against its reference |
| [Delling et al., Computing multimodal journeys in practice](https://i11www.iti.kit.edu/extra/publications/ddpww-cmjp-13.pdf), [Fast one-to-many multicriteria search](https://ar5iv.labs.arxiv.org/html/2201.12684), [ATMOS 2025 regret minimisation](https://drops.dagstuhl.de/storage/01oasics/oasics-vol137-atmos2025/html/OASIcs.ATMOS.2025.13/OASIcs.ATMOS.2025.13.html) | **Reported:** fuzzy filtering, restricted Pareto sets and regret-based selection shrink Pareto sets to meaningful subsets | Informs robust, meaningful tie-breaking: keep differences people care about (margin, partner, walking) |
| [Feillet, Dejax, Gendreau and Gueguen (2004), *Networks* 44(3):216–229](https://www.math.u-bordeaux.fr/~rsadykov/slides/Sadykov_POC19slides.pdf) (citation as listed there), credited in [Mainz logistics working paper](https://logistik.bwl.uni-mainz.de/files/2025/02/LM-2023-04.R1.pdf) | **Reported:** in elementary shortest-path labelling, labels carry visited sets; treating nodes a label can no longer reach as visited strengthens dominance | The split tree's no-doubling-back rule makes the same blow-up (G25: 2,236 labels at one stop, 10–17 without visited sets). Unison drops unreachable station groups from each label's set, the same principle from the other side (report §4) |

## Collective and group journeys

| Source | What it establishes | Use |
|---|---|---|
| [Hrnčíř, Rovatsos and Jakob, strategic multiagent planning for travel sharing](https://arxiv.org/pdf/1301.0216) | **Reported:** a planner for shared journeys on UK timetables that splits a group into subgroups when a joint plan cannot be mapped to a timetable, and guarantees each person is better off than alone | The closest prior work. Unison's split tree plus individual bounds generalise it, and its per-person guarantee matches Unison's comparison principle |
| [Tsatsanifos, optimal connecting points](https://arxiv.org/pdf/1601.01396) | **Reported:** exact and greedy methods for where travellers from different origins should join, on road networks | Different origins converging is Engineering 4.3; the exact-vs-greedy split mirrors Unison's tree-vs-menu split |
| [Czioska et al., meeting points](https://arxiv.org/pdf/1709.08489) | **Reported:** response time grows with participants; meeting-point choice uses total or maximum time | Report worst-member as well as total outcomes |
| [Optimal route and stops for a group](https://arxiv.org/pdf/1706.07829.pdf), [cost splitting among travellers](https://arxiv.org/pdf/2105.02669) | **Reported:** group routes and cost allocation that leave every member no worse off | Supports per-person regret as a quality gate |

No source found handles timetabled group journeys with joins, splits and rejoins in one algorithm (reported search result). Unison's problem remains its own.

## Robustness and uncertain inputs

| Source | What it establishes | Use |
|---|---|---|
| [Dibbelt, Strasser and Wagner, delay-robust journeys](https://i11www.iti.kit.edu/extra/publications/dsw-drjtn-14.pdf) | **Reported:** prefer journeys with viable backups; expected-arrival objectives | Robustness enters dominance and ties before probabilities exist |
| [Eltved, Petersen and Lemaitre, transfer walking time distributions](https://journals.aau.dk/index.php/td/article/view/6933) | **Reported:** transfer times are distributions with activity outliers | Scenario perturbation until observations exist (Engineering 3 sensitivity) |

## Implementation acceleration

| Source | What it establishes | Use |
|---|---|---|
| [Python performance ladder (blog)](https://docs.bswen.com/blog/2026-03-10-python-performance-optimization-ladder), [Numba vs Rust (blog)](https://dev.to/copyleftdev/when-i-took-numba-to-the-dojo-a-battle-royale-against-rust-and-cuda-1b78), [A* in Python, Numba, PyO3 (student report)](https://hps.vi4io.org/_media/teaching/autumn_term_2024/stud/hpcsa/valerius_mattfeld.pdf) | **Reported, unverified methodology:** compiled kernels (Cython, PyO3) reach roughly 100x on tight loops, Numba about half that, with inconsistent scaling on graph search | Not adopted. After the algorithmic changes the remaining cost is spread over several Python loops (split-tree labels, the large-group combination), none dominant enough to justify a second language yet (report §6) |
