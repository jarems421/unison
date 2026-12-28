# The trial web app

28 December 2026 · server: [`src/unison/web.py`](../../src/unison/web.py) · app: [`frontend/src/live`](../../frontend/src/live) · [service contract](16-frontend-integration-contract.md) · [trial plan](17-engineering-5-field-trial-plan.md)

One person plans a group's journey from real stations on a real timetable, chooses an option and sends each friend a private link. For a supervised trial. Not for public use or live navigation.

## Run it

```sh
export TFL_APP_KEY=...                                  # free, from https://api-portal.tfl.gov.uk
python -m unison.cli prepare --date 2027-01-12          # about 10 minutes: feeds, zones, TfL survey, timetable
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
* **Restarting** takes about half a minute and forgets every plan and trip: nothing is written to disk.
* **Who can reach it.** Without `--host`, only this computer. With `--host 0.0.0.0`, everyone on the same network, so use a private hotspot, not shared or public Wi-Fi. The server prints the address to open; links made at `localhost` do not work on phones.
* **HTTPS.** The server speaks plain HTTP, which is enough on one private network. Friends need the page during the journey, so a trial on the move needs a host they can reach over mobile data, behind a proxy that adds HTTPS. Never expose port 8000 to the internet directly: there are no accounts and no rate limit beyond the queue.

## Endpoints

JSON. Errors are `{"error": {"code", "message"}}`.

| | |
|---|---|
| `GET /api/health` | `loading`, `failed` or `ready`, with the date, window, generation, `stale`, `practice`, and `max_extra_min`: how much later than alone anyone may arrive (18) |
| `GET /api/stations` | Every station that can be chosen: id, name, other names, position, lines |
| `POST /api/plans` | `service_date`, `travellers` (`id`, `from`, `to`, `ready_at`), `requirements`. Answers with a `request_id` |
| `GET`, `DELETE /api/plans/<id>` | The [contract's](16-frontend-integration-contract.md) states and organiser view, or cancel |
| `POST /api/plans/<id>/trip` | `category`, `you`, `names`. Makes the trip and the organiser's `token` |
| `GET /api/trips/<token>` | One person's view of the trip |
| `POST /api/trips/<token>` | `{"answer": "in" or "out"}`, or `{"done": n}` steps |

The server adds `places` (names and positions) and each ride's `calls`, so the app never looks a stop up elsewhere.

## Who sees what

* The organiser entered everyone's stations, so they see every journey and hold the links.
* A friend sees their own journey, when and where they travel with others, everyone's name, answer and rough progress (not started, on the way, arrived). Never another person's start, destination, fare or separate travel. Tests hold this (`tests/test_web.py`, M118 and M119).
* Anyone holding a link has that person's view, and can answer for them. Links are random, not listed anywhere and not logged.
* Progress is what people tap. The app never asks for a location.

## What is kept

| | Where | How long |
|---|---|---|
| Plans | Server memory | 30 minutes, at most 200 |
| Trips: first names, stations, answers, progress | Server memory | Until 04:00 after the trip (12 hours in practice), or a restart |
| Half-filled form | The browser tab | Until the tab closes |
| "Your trips": link, names, date | The browser | The last 20, until cleared |

Requests are not logged. The browser fetches map tiles from Esri and the font from Google, so those companies see its address and the part of London on the map.

## How the app shows company

Each person has one colour. Their strand runs beside the others' while they are on the same vehicle and parts where they part. `company.ts` builds it only from the plan's `rides` and stated facts. A friend's link does not know what others do on their own, so their strands trail off, and the app never says they got off when the plan says they stayed on.

## Limits

* Times come from the timetable. There is no live running, no disruption and no rerouting. An agreed trip cannot be changed, only planned again.
* "Can't make it" does not replan. It tells the group the plan no longer works and offers the organiser a new one.
* Stations only: no addresses, postcodes or bus stops.
* Checked in Chrome on Windows at phone and desktop sizes, in light and dark. Not yet on a real phone, in Safari or with a screen reader.
