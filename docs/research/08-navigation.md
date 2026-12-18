# When should Unison ask the group to change course?

R5 · UX-01–07, NAV-01–10 · [Product rules](../product-discovery/04-party-and-navigation.md) · [Network evidence](04-live-data.md)

A delayed vehicle, an uncertain position and a changed journey are three different events. Update the forecast as evidence arrives. Ask before changing the active plan. A traveller should always be able to tell the app where they actually are.

## Observations and limits

* [Citymapper Get Off Alerts](https://citymapper.com/news/823/get-off-alerts) provides a user-facing comparison for stop prompts. Public feature descriptions cannot establish its internal inference method or failure rates.
* [Newson and Krumm](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/12/map-matching-ACM-GIS-camera-ready.pdf) combine noisy position evidence and plausible transitions on road networks. Test an analogous filter over footpaths, entrances, platforms and dated vehicle runs. A moving point near two parallel tracks may fit both. A train forecast alone cannot identify a passenger.
* A [London Underground accelerometer study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6806589/) illustrates how several stops can disambiguate a route. Its Bakerloo first-stop station result of 35.42% under the reported conditions is a warning about early interventions. Test different devices, direction, carriage, motion and unseen line sections before relying on inertial inference. High accuracy after the decision point has little practical value.
* [Web geolocation](https://www.w3.org/TR/2024/REC-geolocation-20240613/) depends on visibility. [Android background limits](https://developer.android.com/about/versions/oreo/background-location-limits) and [Apple Core Location](https://developer.apple.com/documentation/corelocation/handling-location-updates-in-the-background) require platform-specific testing. A shareable planning page is plausible. Screen-off navigation needs a device trial with explicit permission, battery measurement, connectivity loss and OS suspension before committing to a client platform.

## A falsifiable tracking strategy

Maintain a small set of possible states per person including time, accuracy, heading confidence, walking edge, waiting platform, candidate run, last confirmed stop and offline/unknown. Score observations against distance and plausible speed, then transitions against walking access, dwell, stop order and live evidence. Always allow an off-plan state. Compare against a simple rule-based stop sequence and user confirmation. Avoid treating correlated location samples as independent proof.

| Situation | Action to test |
|---|---|
| Surface walk | Show turn, next landmark, correct entrance or bus pole and remaining walk. Suppress confident direction when stationary or heading is unreliable. |
| Two trains share a corridor | Retain both hypotheses. Ask about destination display before the branch if the answer matters. A timetable coincidence cannot confirm boarding. |
| Signal lost underground | Cache route, upcoming calls, split alerts and fallback instructions. Label projected progress and its age. Offer “still onboard”, “got off” and station selection. |
| Missed alighting or wrong bus | Check sustained downstream evidence, direction and cancellation/skip data. Ask for confirmation where uncertain. Start from the next legal action, including continuing onboard. |
| Delayed friend or missed join | Compare waiting, later rendezvous and alternative routes with any strict companion constraint. Surface any last-service risk immediately. |

## Who needs to approve?

Guest planning can run on one phone with manual endpoints. Linked parties need per-person instructions and permissioned progress. Use a versioned accepted plan plus observations and pending alternatives. Keep precise locations private by default in the research design. Separate post-split ETA visibility from control over someone else's onward journey.

1. Start at the changed leg. Follow dependencies through agreed joins, shared runs, waits, escorts and downstream connections. Recompute proposed impacts including changes to cost, instructions, risk or timing. Notify and seek approval from every affected member. A solo disruption after the final split may affect just one.
2. For example, A misses the train that B is on. If B must wait and that changes C's onward connection, include C. D left earlier with no dependencies, so leave D's route alone. If only A can take a later train to the same agreed meeting with no impact on B or C, ask A alone.
3. Bind responses to the proposal and accepted-plan version. On acceptance refresh positions and feeds, resolve from current states and recalculate the affected set. If terms change materially, show the revision and collect appropriate approvals. Commit once against the expected version. Ignore duplicate messages and reject stale approvals. A host cannot take consent for granted.
4. If someone declines, goes offline or a proposal expires, retain still-valid instructions. Mark impossible legs explicitly and offer manual recovery. Reconnect by fetching current accepted state before replaying pending events. Unresolved timeout and urgent last-service behaviour need product testing.

Replay delayed packets, false GPS jumps, missed notifications, divergent approvals and simultaneous edits. Compare partial repair with full recomputation from identical frozen histories. Measure false alerts per trip, lead time before the decision, missed events, abstention, unnecessary notifications, energy use and recovery success. Preserve manual guidance if automation fails. No device or passenger field trial was undertaken.
