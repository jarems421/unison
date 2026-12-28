# The trial web app

28 December 2026 · server: [`src/unison/web.py`](../../src/unison/web.py) · app: [`frontend/src/live`](../../frontend/src/live) · [service contract](16-frontend-integration-contract.md) · [trial plan](17-engineering-5-field-trial-plan.md)

One person starts a trip and shares one link or QR code. Friends add their own station, the organiser plans, and everyone agrees to their own part. For a supervised trial. Not for public use or live navigation. [What was built and checked last](20-group-link.md).

## Run it

```sh
pip install xlrd                                        # once: reads TfL's released change times
export TFL_APP_KEY=...                                  # free, from https://api-portal.tfl.gov.uk
python -m unison.cli prepare --date 2027-01-12          # about 10 minutes: feeds, zones, change times, timetable
(cd frontend && npm ci && npm run build)
python -m unison.web --host 0.0.0.0                     # http://<this computer>:8000
```

On Windows PowerShell use `$env:TFL_APP_KEY = "..."` and `$env:PYTHONPATH = "src"`.

* **The date.** One prepared day at a time, 17:00 to midnight unless `--window` says otherwise. It must be an ordinary day: [bank holidays and 24–26 and 31 December are refused](18-review-engineering-4-6.md).
* **Practice.** `--replay` allows a day that has passed. `prepare --without-tfl-changes` makes a timetable that can only be used for practice. Both show "Practice only" on every screen.
* **Before a session.** Open `/api/health`: `state` is `ready`, `service_date` is today, `stale` and `practice` are false.
* **Developing.** `npm run dev` in `frontend/` passes `/api` to port 8000. `npm test` checks who is shown travelling with whom.

## The host

* **Memory.** About 1.3 GB for the timetable, more for large groups. `--memory-limit-mb` (4000) refuses new plans before the machine runs out.
* **One plan at a time.** Others wait in a queue of eight. On the development laptop with the 29 December timetable, groups of 2–5 took 1.2–5.7 s (four requests, three runs each) and one group of twelve about 20 s.
* **Restarting** takes about half a minute. Open trips are kept in `data/run/groups.sqlite3` and open straight away; planning waits for the timetable. `--no-state` keeps them in memory only.
* **Who can reach it.** Without `--host`, only this computer. With `--host 0.0.0.0`, everyone on the same network, so use a private hotspot, not shared or public Wi-Fi. The server prints the address to open; links made at `localhost` do not work on phones.
* **HTTPS.** The server speaks plain HTTP, which is enough on one private network. A trial on the move needs a host phones can reach over mobile data, with HTTPS in front: [`deploy/`](../../deploy/README.md) has a package for that, **not yet run**. Opening a trip with no signal also needs HTTPS. Never expose port 8000 directly.
* **Limits per address, every ten minutes:** 30 trips started, 120 joins, 60 plans, 2,000 other changes. Behind a proxy, `--behind-proxy` takes the address from `X-Forwarded-For`; use it only there.

## Endpoints

JSON. Errors are `{"error": {"code", "message"}}`.

| | |
|---|---|
| `GET /api/health` | `loading`, `failed` or `ready`, with the date, window, generation, `stale`, `practice`, and `max_extra_min`: how much later than alone anyone may arrive (18) |
| `GET /api/stations` | Every station that can be chosen: id, name, other names, position, lines |
| `POST /api/groups` | `shape` (`home`, `meet`, `mixed`), `place`, `time`, `you`. Starts a trip: answers with the organiser's `token` |
| `GET /api/invites/<invite>` | What a friend sees before joining: names, shared station, time |
| `POST /api/invites/<invite>` | `name`, `time`, and their own `from` or `to`. Answers with that person's `token` |
| `GET /api/trips/<token>` | One person's view, before and after the plan |
| `POST /api/trips/<token>` | One change: `{"do": ...}`. Anyone: `answer`, `done`, `edit`, `leave`. The organiser: `settings`, `add`, `remove`, `promises`, `choose`, `again`, `end` |
| `POST`, `GET`, `DELETE /api/trips/<token>/plan` | The organiser starts, reads or cancels the search. The answer is the [contract's](16-frontend-integration-contract.md) organiser view, with `group_changed` and `line_status` |

`answer` and `done` name the plan they were made on. One made on an older plan is refused, never carried over. A plan can only be chosen while the group is the one it was made for.

The server adds `places` (names and positions) and each ride's `calls`, so the app never looks a stop up elsewhere.

## Who sees what

* **The invitation** shows first names, the shared station and the time. Anyone holding it can join, so it belongs in the group's own chat.
* **The organiser** sees everyone's station and journey, can remove people, and holds the links. People are told this before they join.
* **A friend** sees their own journey, when and where they travel with others, and everyone's name, answer and rough progress (not started, on the way, arrived). Never another person's own station, fare or separate travel (`tests/test_web.py`, M118, M119, M124).
* **A private link** gives whoever holds it that person's view, and can answer for them. Links are random, not listed anywhere and not logged.
* Progress is what people tap. A person may turn on their location for the next step ("3 stops to Brixton") and a dot on the map. It is worked out on the phone (`near.ts`), held in memory, and never sent or stored. The map never moves to it, because the tiles requested would reveal it to the map provider. It needs HTTPS (or this computer), works only while the page is open, and often finds nothing underground.
* **Lines on the map follow the real track.** `python -m unison.ingestion.track_shapes` (needs `pip install osmium` and `data/raw/greater-london.osm.pbf` from Geofabrik) writes `data/processed/track-shapes.json`, which the server reads at start. Run it after `prepare`; without it, or for a hop it leaves out, the map draws a straight line. It is for drawing only: planning never reads it. Measured on the 29 December timetable:
  * 700 of 733 Underground hops, every DLR and tram hop, 243 of 257 Overground, 28 of 32 Elizabeth line, 831 of 1,121 National Rail and 35,773 of 36,887 bus hops follow the route. Most missing Underground hops are outside the extract (beyond Woodford and Moor Park).
  * Against TfL's own published hop distances, which the builder does not use, 93–100% of hops on each Underground line are within 15%, and 89% of bus hops (76% when drawn straight). National Rail has no such check: a fast train's path between distant calls is the shortest railway, not a confirmed route.
* **No accounts.** A phone remembers its owner's name and usual station, and friends the owner typed in by hand (`device.ts`). A friend who joined by link is not remembered, because they are told their details go with the trip. "Forget me" clears all of it.
* `TFL_APP_KEY` can be set in a gitignored `.env` file. A variable already set in the environment wins.
* **Verified 28 December 2026:** a valid key does not get past the browser check on TfL's journey planner (HTTP 403, `cf-mitigated: challenge`). The key does work for line status. `prepare` still asks, and goes on without it.

There are no accounts. The product register expects them for advanced linked parties; guest links are the trial's simpler version.

## How long a change takes

`python -m unison.ingestion.change_times` writes `data/raw/trial/tfl_change_times.json`; `prepare` runs it when it is missing or travellers have timed more changes. For a change between two lines at one station, the strongest evidence wins:

| Evidence | Where | Used for |
|---|---|---|
| Published National Rail minimum times | Timetable feed | Never shortened by anything below |
| Walks TfL's planner showed on 18 December | 12 walks | The longest known walks, on any date |
| Travellers' own timings | None yet | Can lengthen a change from 5 timings and replace it from 20 (85th percentile) |
| TfL's released values, maxima from about 2013 | 330 changes | Most changes between lines |
| A prediction from TfL's station layout, plus 92 s | 132 changes | Pairs the sheet leaves out. At rebuilt and Elizabeth line stations, the longer of this and the sheet |
| Nothing known | 8 minutes | Nine in ten of TfL's values are no longer |

* **How good the prediction is (measured).** Fitted to 166 of TfL's values at 65 stations, on the distance and levels between platforms. At stations left out of the fit it is 1.1 minutes out on average, against 1.6 for the fixed 3 and 5 minutes used before. The 92 s covers nine in ten.
* **Not established:** that TfL's values still hold, or that the prediction does at Elizabeth line stations, which the sheet predates. TfL's data has no stairs, lifts or escalators.
* **Effect (measured).** The same 14 random groups on the 29 December timetable, before and after: nine and nine had a shared plan (eight in common), those eight arriving from 1 minute earlier to 10 minutes later.
* **The sheet is not cleared for republishing.** It and the file made from it stay in gitignored `data/raw/`.
* **Timings** go to `data/run/change-times.jsonl`: station, lines, platforms, seconds, month and hour. Off unless the traveller turns it on, refused in practice, and refused more than half an hour from the planned time, so tapping through at home does not count.

## When plans change

* **Someone joins or changes something after a search:** the result says so and has to be planned again.
* **Someone can't make it, or joins late:** the organiser can plan again. Everyone's earlier yes is forgotten, because it was to another plan.
* **Someone has set off:** planning again from the start is refused. Everyone keeps their own steps.
* **Someone in a promise leaves:** the promise is marked broken, and planning waits until the organiser removes or replaces it.

## What TfL says about the lines

The server asks TfL's line status (`line_status.py`) for **planned works** on the day, every half hour, and for **live status** on the day itself, every minute and a half, only while somebody is looking.

* A planned closure counts only where a ride passes the stretch TfL lists, in that direction. Without a stated stretch it is shown for the line. A live problem is shown for the whole line.
* It informs. It never changes a plan, and it cannot say which train is late.
* National Rail and buses are listed as not checked. A failed or old check reads "couldn't check", never "no problems".
* Requests carry `TFL_APP_KEY` if set, and nothing about anyone's trip.

## With no signal

Each phone keeps the last view of its trips, so an opened trip still shows the steps, with the time it was last updated. A tapped step is saved and sent later. An answer is not: nobody should think they said yes when the others have not heard it. Over HTTPS (or on the same computer) the app itself also opens with no signal; map tiles do not.

## What is kept

| | Where | How long |
|---|---|---|
| Plans being compared | Server memory | 30 minutes, at most 200 |
| Trips: first names, stations, answers, progress | Server memory and `data/run/groups.sqlite3` | Until 04:00 after the trip (12 hours in practice), or until the organiser ends it. Then overwritten |
| Changes someone chose to time, without who, trip or day | `data/run/change-times.jsonl` | Kept: it cannot be traced back to delete |
| Visitors' addresses, for the limits | Server memory | Ten minutes |
| "Your trips", their last view, your name | The browser | A trip: until it ends or is left, or 36 hours after last opened once its day has passed. The name: until cleared |

An ended trip leaves a phone the next time that phone opens it. Requests are not logged. The font is served by Unison. The browser still fetches map tiles from Esri, which sees its address and the part of London on the map.

## How the app shows company

Each person has one colour. Their strand runs beside the others' while they are on the same vehicle and parts where they part. `company.ts` builds it only from the plan's `rides` and stated facts. A friend's link does not know what others do on their own, so their strands trail off, and the app never says they got off when the plan says they stayed on.

## Limits

* Times come from the timetable. Line status is shown beside a plan, never used in it: there is no rerouting, and an agreed trip can only be planned again before anyone sets off.
* No notifications: people see changes when the page is open.
* Stations only: no addresses, postcodes or bus stops.
* Checked in Chrome on Windows at phone and desktop sizes, in light and dark. Not yet on a real phone, in Safari or with a screen reader.
