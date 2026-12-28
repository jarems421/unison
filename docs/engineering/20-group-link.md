# One link for the group, and steps towards production

28 December 2026 · built and checked by the development agent, not independently reviewed · [how the app works](19-trial-web-app.md) · [putting it online](../../deploy/README.md)

The [first trial app](19-trial-web-app.md) had one person type in everybody's station. Now they share one link and each friend adds their own. This pass also closed the gaps that did not need live train data.

| Built | In short |
|---|---|
| **Group link** | Start with your own station, share a link or QR code, watch friends appear, plan. One private link each from joining to arriving |
| **Planning again** | When someone drops out or joins late, the group stays and everyone agrees to the new plan. Refused once anyone has set off |
| **No signal** | An opened trip stays readable. Tapped steps are saved and sent later; answers are not |
| **Line status** | TfL's planned works and live status beside the plan. Never used to change it |
| **Restarts, limits, hosting** | Open trips survive a restart, one address cannot flood the server, and there is a hosting package |
| **Calmer pages** | "Best for everyone", a larger map, one fold for going separately |

## A planner fault found on the way

**A plan could fail because somebody else opened the page.** On Windows, the memory check rebuilt its structure on every call and stored the type on a function object shared by all threads. If a request or health check arrived while a group was being planned, the planner could pick up the other call's type and stop with an internal error. The group saw "Something went wrong".

* **Seen** once, in a browser test with two groups planning at once. Thirty repeats of the same steps through the API did not show it.
* **Cause shown directly:** four threads calling the old check 16,000 times failed 9 times, with that error. The new check failed none.
* **Fixed** in `routing/budget.py`: the structure is set up once. A test now fails on the old code (three runs of three), and M133 keeps it that way.
* **Not affected:** Linux, which reads the figure another way.

The server now also prints what kind of fault stopped a plan, without names or places.

## Checked

* **Tests:** 362 pass, one of them an expected failure declared earlier. Each of the 16 new or moved rules (M118–M133) was switched off in turn and a test failed each time; with earlier runs, 133 of 133.
* **In Chrome,** at phone size and on a dark desktop, against the 29 December practice timetable: an organiser and two friends on separate browsers join, promise, plan, agree, drop out, plan again, lose signal, reopen and catch up. Also meeting up, mixed trips, different ready times, friends added by hand, both kinds of promise, late, repeated and same-named joins, leaving, ending, dead links, reloading mid-search and a 320-pixel screen. The QR code's squares read back as the exact link.
* **Restart:** an agreed trip with one person on their way came back identical, and opened while the timetable was still loading.
* **London clock:** agrees with the time zone database at 200,000 random moments.
* **TfL's planned works against our timetable** for 29 December: three stray Hammersmith & City trains run through a stretch TfL lists as closed. The app would mark such a ride "closed on part of this route". The timetable is not corrected.

## Not checked

* The hosting package: no Docker on this computer.
* Real phones, Safari, screen readers, and many groups at once on a real host.
* Live line status during real disruption. It is tested on fixed examples; planned works were tested on TfL's real answer.

## Still missing for a public launch

| | Why it is not here |
|---|---|
| Live times and rerouting | Needs live train data, and evidence that a changed plan is safe for everyone in it |
| Notifications | Need the HTTPS host first |
| Any day, not one prepared day | Needs a daily build and a check on each new timetable |
| Accounts, saved groups | Guest links are enough to learn whether groups want this |
| Proof that people choose the shared route | [The trial](17-engineering-5-field-trial-plan.md) |
