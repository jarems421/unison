"""Groups travelling together: who is coming, what each agreed to, and how far they have got.

One group goes through two stages:

* **Gathering.** The organiser starts it with their own station and shares one invitation. Friends add
  themselves; the organiser can add someone without a phone.
* **Going.** The organiser chose one option of a plan. Everyone else is asked; nobody is assumed to agree.
  "Plan again" returns to gathering and forgets every answer, because a yes was to that plan only.

Every person has one private link for the whole time. It shows their own part. The organiser's link shows
everyone's stations and journeys, which people are told before they join. The invitation shows names, the
shared station and the time, never anyone's own station.

An answer or a tap names the plan it was made on. One made on an older plan is refused, never carried over.
Groups are deleted when the travel day ends, from memory and from the optional state file.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from typing import Callable

from unison.london_clock import timestamp

MAX_GROUPS = 2000
MAX_PEOPLE = 12
MAX_PROMISES = 6
MAX_LABEL = 24  # a displayed name
IDS = "ABCDEFGHIJKL"  # one per person; the app gives each its colour
SHAPES = ("home", "meet", "mixed")  # same start, same finish, all different
_CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class ApiError(Exception):
    def __init__(self, http: int, code: str, message: str) -> None:
        super().__init__(message)
        self.http, self.code = http, code


def _bad(message: str, code: str = "invalid_request") -> ApiError:
    return ApiError(400, code, message)


class Store:
    """Groups on disk, so a restart does not strand people halfway. One JSON document per group."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA secure_delete = ON")  # a deleted group is overwritten, not only unlinked
        self._db.execute("CREATE TABLE IF NOT EXISTS groups (invite TEXT PRIMARY KEY, body TEXT NOT NULL)")
        self._db.commit()

    def load(self) -> list[dict]:
        return [json.loads(b) for (b,) in self._db.execute("SELECT body FROM groups ORDER BY rowid")]

    def save(self, group: dict) -> None:
        with self._db:
            self._db.execute("INSERT INTO groups VALUES (?, ?) ON CONFLICT (invite) DO UPDATE SET body = excluded.body",
                             (group["invite"], json.dumps(group, separators=(",", ":"))))

    def delete(self, group: dict) -> None:
        with self._db:
            self._db.execute("DELETE FROM groups WHERE invite = ?", (group["invite"],))

    def close(self) -> None:
        self._db.close()


def ends(group: dict, person: dict) -> tuple[dict, dict]:
    """The stations this person travels between: `{"id", "name"}` each."""
    return (group["place"] if group["shape"] == "home" else person["from"],
            group["place"] if group["shape"] == "meet" else person["to"])


class Groups:
    """All groups. `station` arguments turn a station id into `{"id", "name"}` or raise ApiError."""

    def __init__(self, clock: Callable[[], float] = time.time, store: Store | None = None) -> None:
        self._clock, self._store, self._lock = clock, store, threading.RLock()
        self._groups: dict[str, dict] = {}
        self._links: dict[str, tuple[dict, str]] = {}
        for group in store.load() if store else []:
            self._add(group)
        self._sweep()

    # -- keeping -----------------------------------------------------------------------------------------
    def _add(self, group: dict) -> None:
        self._groups[group["invite"]] = group
        self._links.update({p["token"]: (group, i) for i, p in group["people"].items()})

    def _drop(self, group: dict) -> None:
        self._groups.pop(group["invite"], None)
        for p in group["people"].values():
            self._links.pop(p["token"], None)
        if self._store:
            self._store.delete(group)

    def _save(self, group: dict) -> None:
        if self._store:
            self._store.save(group)

    def _sweep(self) -> None:
        now = self._clock()
        for group in [g for g in self._groups.values() if g["expires"] <= now]:
            self._drop(group)

    def _find(self, token: str) -> tuple[dict, str]:
        self._sweep()
        if token not in self._links:
            raise ApiError(404, "unknown_trip", "Its day is over, or the organiser ended it or took you off it. If not, check the link.")
        return self._links[token]

    def _host(self, token: str) -> tuple[dict, str]:
        group, me = self._find(token)
        if me != group["organiser"]:
            raise ApiError(403, "not_yours", "Only the person who started the trip can do that.")
        return group, me

    # -- people ------------------------------------------------------------------------------------------
    @staticmethod
    def _person(group: dict, body: dict, station: Callable[[str], dict], me: str | None = None) -> dict:
        """The checked fields of one person. Stations the group shares are not theirs to give."""
        own = {"home": ("to",), "meet": ("from",), "mixed": ("from", "to")}[group["shape"]]
        if set(body) != {"name", "time", *own}:
            raise _bad(f"Send name, time and {' and '.join(own)}.")
        name, at = body["name"], body["time"]
        if not isinstance(name, str) or not 0 < len(name.strip()) <= MAX_LABEL or not name.strip().isprintable():
            raise _bad(f"Use a name of 1 to {MAX_LABEL} characters.")
        name = name.strip()
        if any(i != me and p["name"].casefold() == name.casefold() for i, p in group["people"].items()):
            raise ApiError(409, "name_taken", f"There’s already a {name} in this group. Add an initial to tell you apart.")
        if at is not None and not (isinstance(at, str) and _CLOCK.fullmatch(at)):
            raise _bad("Give a time as HH:MM.")
        out = {"from": None, "to": None, **{k: station(body[k]) for k in own}}
        start, finish = ends(group, out)
        if start["id"] == finish["id"]:
            raise _bad(f"That’s the station {'everyone is leaving from' if group['shape'] == 'home' else 'everyone is going to' if group['shape'] == 'meet' else 'you start from'}.", "same_station")
        return {"name": name, "time": at, **out}

    @staticmethod
    def _settings(body: dict, shape: str, station: Callable[[str], dict]) -> dict:
        if not (isinstance(body.get("time"), str) and _CLOCK.fullmatch(body["time"])):
            raise _bad("Give a time as HH:MM.")
        if shape == "mixed":
            if body.get("place") is not None:
                raise _bad("This group has no shared station.")
            return {"time": body["time"], "place": None}
        return {"time": body["time"], "place": station(body.get("place"))}

    def _join(self, group: dict, person: dict, added: bool) -> str:
        free = next((i for i in IDS if i not in group["people"]), None)
        if free is None:
            raise ApiError(409, "full", f"This group is full: Unison plans for up to {MAX_PEOPLE} people.")
        token = secrets.token_urlsafe(16)
        group["people"][free] = {**person, "token": token, "coming": True, "added": added}
        group["rev"] += 1
        self._links[token] = (group, free)
        self._save(group)
        return token

    def create(self, body: dict, station: Callable[[str], dict], about: dict, expires: float) -> str:
        """Start a group: `{"shape", "place", "time", "you": {...}}`. Returns the organiser's private link."""
        if set(body) != {"shape", "place", "time", "you"} or not isinstance(body["you"], dict):
            raise _bad("A trip needs shape, place, time and you.")
        if body["shape"] not in SHAPES:
            raise _bad("Choose what kind of trip it is.")
        group = {**about, "invite": secrets.token_urlsafe(9), "expires": expires, "organiser": "A", "shape": body["shape"],
                 "people": {}, "promises": [], "rev": 0, "trip": None}
        group.update(self._settings(body, body["shape"], station))
        person = self._person(group, body["you"], station)
        with self._lock:
            self._sweep()
            if len(self._groups) >= MAX_GROUPS:
                raise ApiError(503, "overloaded", "Too many trips are open; try again later.")
            self._groups[group["invite"]] = group
            return self._join(group, person, added=False)

    def _invited(self, invite: str) -> dict:
        self._sweep()
        if invite not in self._groups:
            raise ApiError(404, "unknown_trip", "Its day is over, or the organiser ended it or took you off it. If not, check the link.")
        return self._groups[invite]

    def invitation(self, invite: str) -> dict:
        with self._lock:
            g = self._invited(invite)
            return {"service_date": g["service_date"], "practice": g["practice"], "shape": g["shape"], "place": g["place"],
                    "time": g["time"], "organiser": g["organiser"], "planned": g["trip"] is not None,
                    "full": len(g["people"]) >= MAX_PEOPLE,
                    "people": [{"id": i, "name": p["name"]} for i, p in g["people"].items() if p["coming"]]}

    def join(self, invite: str, body: dict, station: Callable[[str], dict]) -> str:
        with self._lock:
            group = self._invited(invite)
            return self._join(group, self._person(group, body, station), added=False)

    # -- changes -----------------------------------------------------------------------------------------
    def change(self, token: str, body: dict, station: Callable[[str], dict]) -> None:
        """One change by one person: `{"do": ..., ...}`."""
        fields = {k: v for k, v in body.items() if k != "do"}
        with self._lock:
            group, me = self._find(token)
            mine, trip = group["people"][me], group["trip"]
            match body.get("do"):
                case "answer":
                    self._answer(group, me, fields)
                case "done":
                    part = self._current(group, me, fields, {"steps"})
                    steps = fields["steps"]
                    if not isinstance(steps, int) or isinstance(steps, bool) or not 0 <= steps <= len(part["plan"]["actions"]):
                        raise _bad("That step is not in your plan.")
                    part["done"] = steps
                case "edit":
                    if trip and me in trip["people"]:
                        raise ApiError(409, "planned", "The plan is already made. Ask for a new one to change your station.")
                    mine.update(self._person(group, fields, station, me))
                    group["rev"] += 1
                case "leave" if not fields:
                    if me == group["organiser"]:
                        raise _bad("You started this trip. You can end it for everyone instead.")
                    if trip and me in trip["people"]:
                        raise ApiError(409, "planned", "Say you can’t make it instead, so the others know.")
                    self._remove(group, me)
                case "settings" | "add" | "remove" | "promises" | "again" | "end":
                    self._host(token)
                    self._organise(group, body["do"], fields, station)
                case _:
                    raise _bad("Unknown change.")
            if group["invite"] in self._groups:
                self._save(group)

    def timed(self, token: str, body: dict) -> tuple[dict, dict, dict, int]:
        """One change this person chose to time: the ride they left, the change, the ride they took next, and the
        seconds between their two taps. Once for each change. Who timed it is used here and never passed on."""
        with self._lock:
            group, me = self._find(token)
            part = self._current(group, me, {k: v for k, v in body.items() if k != "do"}, {"step", "seconds"})
            step, seconds, actions = body["step"], body["seconds"], part["plan"]["actions"]
            whole = all(isinstance(v, int) and not isinstance(v, bool) for v in (step, seconds))
            if not whole or not 0 < step < len(actions) or actions[step]["action"] not in ("change", "walk") \
                    or actions[step - 1]["action"] != "get_off":
                raise _bad("That step is not a change.")
            # Longer than four times the allowance is a coffee, not a walk.
            if not 10 <= seconds <= 4 * max(60, actions[step]["minimum_sec"]) or step in part.get("timed", []):
                raise _bad("That can’t be used as a timing.")
            before = next(r for r in part["plan"]["rides"] if r["vehicle"] == actions[step - 1]["vehicle"])
            after = next((r for r in part["plan"]["rides"] if r["depart_sec"] >= before["arrive_sec"] and r is not before), None)
            if after is None:
                raise _bad("That step is not a change.")
            due = timestamp(dt.datetime.fromisoformat(group["service_date"]) + dt.timedelta(seconds=before["arrive_sec"]))
            if abs(self._clock() - due) > 1800:  # tapping through a plan at home is not travelling
                raise _bad("That can’t be used as a timing.")
            part.setdefault("timed", []).append(step)
            self._save(group)
            return before, actions[step], after, seconds

    def _current(self, group: dict, me: str, fields: dict, keys: set[str]) -> dict:
        """This person's part of the plan the change was made on, or a refusal."""
        if set(fields) != {"trip", *keys}:
            raise _bad(f"Send trip and {', '.join(sorted(keys))}.")
        trip = group["trip"]
        if trip is None or fields["trip"] != trip["id"] or me not in trip["people"]:
            raise ApiError(409, "plan_changed", "The plan has changed. Have a look at the new one first.")
        return trip["people"][me]

    def _answer(self, group: dict, me: str, fields: dict) -> None:
        if fields.get("answer") not in ("in", "out"):
            raise _bad("Answer in or out.")
        if me == group["organiser"] and fields["answer"] == "out":
            raise _bad("You started this trip. You can end it for everyone instead.")
        coming = fields["answer"] == "in"
        if group["trip"] and me in group["trip"]["people"]:
            self._current(group, me, fields, {"answer"})["answer"] = fields["answer"]
        elif "trip" in fields:
            raise ApiError(409, "plan_changed", "The plan has changed. Have a look at the new one first.")
        elif len(fields) != 1:
            raise _bad("Send only an answer.")
        if group["people"][me]["coming"] != coming:
            group["people"][me]["coming"] = coming
            group["rev"] += 1

    def _remove(self, group: dict, who: str) -> None:
        self._links.pop(group["people"].pop(who)["token"], None)
        for p in group["promises"]:  # kept and marked, so that a promise is never quietly dropped
            if who in p["who"] or who == p["whose"]:
                p["who"], p["broken"] = [i for i in p["who"] if i != who], True
                p["whose"] = None if p["whose"] == who else p["whose"]
        group["rev"] += 1

    def _organise(self, group: dict, do: str, fields: dict, station: Callable[[str], dict]) -> None:
        trip = group["trip"]
        if do == "end":
            return self._drop(group)
        if do == "again":
            if trip and any(p["done"] for p in trip["people"].values()):
                raise ApiError(409, "under_way", "Someone has already set off, so the group can’t start again from the beginning.")
            group["trip"] = None
        elif do == "add":
            self._join(group, self._person(group, fields, station), added=True)
            return
        elif trip:
            raise ApiError(409, "planned", "The plan is already made. Plan again to change the group.")
        elif do == "settings":
            if set(fields) != {"place", "time"}:
                raise _bad("Send place and time.")
            group.update(self._settings(fields, group["shape"], station))
        elif do == "remove":
            if fields.get("person") not in group["people"] or fields["person"] == group["organiser"]:
                raise _bad("Choose someone else in the group.")
            self._remove(group, fields["person"])
            return
        else:
            group["promises"] = self._promises(group, fields.get("promises"))
        group["rev"] += 1

    @staticmethod
    def _promises(group: dict, wanted) -> list[dict]:
        if not isinstance(wanted, list) or len(wanted) > MAX_PROMISES:
            raise _bad(f"Send up to {MAX_PROMISES} promises.")
        out = []
        for p in wanted:
            if not isinstance(p, dict) or set(p) != {"kind", "who", "whose", "minutes"}:
                raise _bad("A promise has kind, who, whose and minutes.")
            who, home = p["who"], p["kind"] == "home"
            known = isinstance(who, list) and all(isinstance(i, str) and i in group["people"] for i in who)
            minutes = p["minutes"]
            if (p["kind"] not in ("together", "home") or not known or len(set(who)) != len(who)
                    or (home and (not isinstance(p["whose"], str) or p["whose"] not in group["people"] or p["whose"] in who or not who))
                    or (not home and (p["whose"] is not None or len(who) < 2))
                    or not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 60):
                raise _bad("Choose who the promise is between.")
            out.append({"kind": p["kind"], "who": sorted(who), "whose": p["whose"], "minutes": minutes, "broken": False})
        return out

    # -- planning ----------------------------------------------------------------------------------------
    def to_plan(self, token: str) -> tuple[int, dict, list[dict], dict]:
        """What the organiser is asking for now: revision, travellers, requirements, and the group."""
        with self._lock:
            group, _ = self._host(token)
            if group["trip"]:
                raise ApiError(409, "planned", "The plan is already made.")
            people = {i: p for i, p in group["people"].items() if p["coming"]}
            if len(people) < 2:
                raise _bad("You need at least one friend to plan with.", "alone")
            travellers = {}
            for i, p in people.items():
                start, finish = ends(group, p)
                if start["id"] == finish["id"]:
                    raise _bad(f"{p['name']} starts and finishes at {start['name']}.", "same_station")
                travellers[i] = {"from": start, "to": finish, "time": p["time"] or group["time"]}
            requirements = []
            for p in group["promises"]:
                named = set(p["who"]) | ({p["whose"]} if p["whose"] else set())
                if p["broken"] or not named <= set(people):
                    raise _bad("A promise includes someone who isn’t coming. Change or remove it first.", "broken_promise")
                requirements.append(
                    {"travellers": sorted(named), "mode": "shared_segment", "min_shared_sec": p["minutes"] * 60} if p["kind"] == "together"
                    else {"travellers": sorted(named), "mode": "final_ride", "min_shared_sec": p["minutes"] * 60, "recipient": p["whose"]})
            return group["rev"], travellers, requirements, group

    def rev(self, token: str) -> int:
        with self._lock:
            return self._host(token)[0]["rev"]

    def choose(self, token: str, rev: int, option: dict) -> None:
        """Start the trip with one option planned for revision `rev` of the group. Everyone but the
        organiser still has to say yes."""
        with self._lock:
            group, me = self._host(token)
            if group["trip"] or rev != group["rev"]:
                raise ApiError(409, "plan_changed", "The group has changed since this was planned. Plan again.")
            option["id"] = secrets.token_urlsafe(8)
            for i, p in option["people"].items():
                p.update(done=0, answer="in" if i == me else None)
            group["trip"] = option
            self._save(group)

    # -- views -------------------------------------------------------------------------------------------
    def view(self, token: str) -> dict:
        with self._lock:
            group, me = self._find(token)
            trip, host = group["trip"], me == group["organiser"]
            going = trip is not None and me in trip["people"]
            out = {k: group[k] for k in ("service_date", "practice", "shape", "place", "time", "invite", "organiser", "rev")}
            mine = group["people"][me]
            out.update(you=me, stage="going" if going else "gathering", planned=trip is not None,
                       mine={k: mine[k] for k in ("name", "from", "to", "time", "coming")}, people=[],
                       promises=[p for p in group["promises"] if host or me in p["who"] or me == p["whose"]])
            for i, p in group["people"].items():
                part = trip["people"].get(i) if trip else None
                steps = len(part["plan"]["actions"]) if part else 0
                out["people"].append({
                    "id": i, "name": p["name"], "coming": p["coming"], "added": p["added"], "in_plan": part is not None,
                    "answer": part["answer"] if part else None,
                    "progress": "not started" if not part or not part["done"] else "arrived" if part["done"] >= steps else "travelling",
                    **({"from": p["from"], "to": p["to"], "time": p["time"], "link": p["token"]} if host and i != me else {})})
            if going:
                part = trip["people"][me]
                out["trip"] = {
                    **{k: trip[k] for k in ("id", "category", "generation")}, "plan": part["plan"], "done": part["done"],
                    "answer": part["answer"], "separate_journey": part["separate"],
                    "requirements": [r for r in trip["requirements"] if host or me in r["travellers"]],
                    "ends": {i: e for i, e in trip["ends"].items() if host or i == me},
                    # people who left the group since are still in this plan's drawings, by name
                    "names": trip["names"],
                    **({"plans": {i: p["plan"] for i, p in trip["people"].items()}} if host else {})}
                stops = mentioned(out["trip"])
                out["trip"]["places"] = {s: p for s, p in trip["places"].items() if s in stops}
            return out


def mentioned(value) -> set[str]:
    """Every stop id a view mentions, so that it carries the names of those and no others."""
    if isinstance(value, list):
        return set().union(*map(mentioned, value)) if value else set()
    if not isinstance(value, dict):
        return set()
    here = {v for k, v in value.items() if k in ("at", "from", "to", "stop") and isinstance(v, str)}
    return here.union(*(mentioned(v) for v in value.values()))
