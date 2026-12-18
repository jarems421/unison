# 04 — Party coordination and live navigation

Status: **Confirmed** functional direction. Precise UX, identity implementation, privacy controls, platform and data retention choices are **Deferred** until needed; live tracking is subject to permission and technical feasibility.

## 1. Two levels of group use

### Basic planner (no account)

One person can plan a group journey on behalf of the others, even if nobody else has installed Unison or joined an account session. The planner manually supplies the relevant origins and destinations. It returns a coordinated journey for the group and instructions for each person's portions.

This is a fundamental low-friction use case, not a cut-down approximation that is only capable of one-person travel. A couple or friends should be able to solve the travel question without an account, including planning from separate origins.

No account is required merely to plan a journey. Standalone individual travel, when surfaced, also should not require an account simply to plan.

### Linked/live parties (accounts)

Advanced group coordination and adding identified users to live parties requires accounts. The host creates the party and invites other travellers; each member can receive their own relevant route and synchronised navigation. One host should still be able to run the group's basic plan rather than forcing everyone to use the application.

Example: One host invites three people (four travellers in total). The party can use their current locations, where each has enabled sharing, and represent all four travel goals. All could head to one destination, all could head home separately, or two could head to destination A and the other two to destination B. Allow smaller preferred companion subsets to be identified within the larger group, including when two people specifically want to travel together.

The user's notion of automatic live location means current position should be available for planning when shared. It does not imply location can be obtained without permission, that the platform will always provide it, or that precise coordinates should be exposed to every participant. Detailed disclosure, controls, account/session lifecycle and invitations are deferred. Do not publish any real location or identity in this repository.

## 2. Personalised journey participation

Everyone receives the parts of the collective plan relevant to their own travel goal. After a traveller separates, the app should shift their navigation focus to their independent onward route or onward subgroup. Travellers can still see companions' journey progress and estimated arrival times after separation; no exact-location visibility or retention policy has been agreed.

Relevant operational events include:

- Group members starting from different locations and joining the same service when useful.
- Shared vehicle legs, transfers, and splits into different onward legs.
- A companion reaching their destination while another continues.
- Group memberships and desired companionship changing as appropriate.
- Losing connectivity or being unable to determine exact progress.
- A route deviation affecting one traveller, a subset, or the entire group.

The exact controls for inviting, pairing, accepting, leaving, revoking access, and changing a planned destination are not yet specified. Research the routing implications without prematurely designing a social network.

## 3. Navigation capabilities desired for public beta / V1 direction

The founder considered all eight of the following necessary for navigation:

1. Walking directions on an interactive map, including the user's position and which way to go.
2. Current location and direction, where sensors and permissions permit.
3. Live vehicle arrival estimates.
4. Upcoming stop information.
5. Notifications when approaching a required alighting or separation point.
6. Wrong-train/wrong-vehicle and missed-stop detection where reliably possible.
7. Disruption/delay alerts.
8. Manual journey recovery when automatic tracking fails.

For live coordination, travellers should also be able to see their companion(s)' journey progress and ETA. Guidance should explain joining and splitting events and the relevant onward itinerary.

Live navigation is an explicit product goal, not merely a possible future enhancement. Exact delivery sequencing, mobile operating-system capabilities, battery/network behaviour, underground tracking and data quality must be investigated before claiming that any particular automatic detection capability works reliably. When location is uncertain or unavailable, disclose uncertainty and permit recovery; do not present inferred exact whereabouts as observed fact. The product must not depend on perfect GPS or infer that being on the same line means being on the same vehicle.

## 4. Dynamic reoptimisation

Unison should detect relevant potential disruption or deviation when technically possible: missed stop, wrong train/bus, missed connection, changes to a scheduled/active service, or otherwise changed feasible itinerary. The navigation experience should react instead of continuing to issue obsolete directions.

The confirmed interaction is **request confirmation before changing the active journey**. The app notices a change, informs the affected person(s), and asks if they want to reoptimise. When approval is given, use the current location and journey state at the time of acceptance, not a stale point recorded at detection. The proposed new plan must respect remaining destinations, actual trip progress, companionship commitments and any downstream impact.

Computation of a potential alternative may be done in advance for latency if technically useful, but visible changes to an active journey require applicable consent. The founder explicitly rejected blindly replacing the route because automatic detection may be wrong.

## 5. Who needs to be notified and decide

The founder distinguished **affected travellers** rather than a host who can unilaterally alter everyone's navigation.

- If only one person is affected and no other journey changes, the notification and confirmation should concern that person.
- If only two people are affected, do not unnecessarily prompt the rest of a larger group.
- If changes to those two people's journeys also delay or otherwise alter the rest of the group, notify the whole affected group.
- Every affected member should have the ability to accept or reject changes that affect their own journey or the group's collective journey.

Do not equate "initially affected by a delay" with "all people affected by the resulting reroute." The system needs a way to determine downstream effects in its dependency model.

**Deferred:** How to resolve multiple acceptances/rejections, timeouts, offline members, emergency/manual exits, notification ordering, and the exact distinction between informational notices and actionable proposals. No majority-vote, host override or automatic acceptance on timeout has been approved. Until specified, avoid silently imposing changes on someone who has not accepted them.

## 6. Boundary of the current research

The current task is to understand how the backend can represent an active, potentially joined/split group and efficiently recalculate valid journey proposals from new positions and times. Detailed location disclosure, account design, exact tracking mechanisms and UI layouts should be decided when evidence and platform choice make those choices necessary.

See [05-scope-and-release.md](05-scope-and-release.md) for release scope and [07-research-agenda.md](07-research-agenda.md) for the dynamic-routing research assignment.
