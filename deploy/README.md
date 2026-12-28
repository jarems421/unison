# Put Unison online

For a supervised trial: one small server, HTTPS, reachable from phones on mobile data.

> **Not yet run.** This package was written on a computer without Docker. The server and app are tested; the image, the proxy setup and the kernel on Linux are not. Do the check at the end before anyone relies on it.

## You need

* A Linux server with Docker, 2 processors and **8 GB of memory** (the timetable takes about 1.3 GB, planning up to 4 GB, and building a timetable was not measured).
* A web address pointing at it, with ports 80 and 443 open.
* A free TfL key from https://api-portal.tfl.gov.uk

## Start

```sh
git clone https://github.com/jarems421/unison && cd unison
printf 'UNISON_DOMAIN=unison.example.org\nTFL_APP_KEY=...\n' > .env      # never commit this file

# Build the timetable first: about 10 minutes. The server will not start without one.
docker compose -f deploy/compose.yaml --env-file .env build
docker compose -f deploy/compose.yaml --env-file .env run --rm unison python -m unison.cli prepare --date 2027-01-12
docker compose -f deploy/compose.yaml --env-file .env up -d
```

**Change times.** The server builds them itself, except for the 12 walks collected in December. To keep those, copy `data/raw/trial/tfl_change_times.json` from the computer that has it into the same place on the server before running `prepare`. It holds data TfL has not cleared for republishing, so never commit it.

**A new day** needs its own timetable: run `prepare` for it, then `docker compose -f deploy/compose.yaml --env-file .env restart unison`. Do it when nobody is planning. Open trips survive the restart; everyone waits about half a minute to plan.

**To take it down and erase it:** `docker compose -f deploy/compose.yaml --env-file .env down --volumes`.

## Check before a session

1. `https://<your address>/api/health` says `ready`, the right `service_date`, and `false` for `stale` and `practice`.
2. On two phones on mobile data: start a trip on one, scan the code with the other, plan, agree.
3. Turn on flight mode and reopen the trip. It should still open.
4. Restart the server and reopen both links.

## How it is kept safe

* Only the proxy is public. It adds HTTPS and passes each visitor's address to the server, which limits how much one address can do. Never publish port 8000.
* Neither part logs requests, because paths hold private links. Leave Caddy's access log off.
* Trips are in the `trips` volume until 04:00 after the travel day. Do not back it up.
