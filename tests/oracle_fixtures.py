"""Hand-written raw scenarios for the Engineering 4.5 oracle (positive and negative cases).

`fx(runs, people, edges, ...)` uses the compact notation of experiments/16_engineering_4_review:
a run is a string of stop letters followed by one time per call (arrival = departure); a person
is "OD" (origin, destination, ready 0) or a tuple (origin, destination, ready, onboard, egress)
where onboard is (trip, call index of the movement in progress) or None; `edges` lists stops with
a published zero-minute same-stop change (every other change is absent); locks are
(member indices, minimum seconds, recipient index or None[, kind]); links map
(trip, arriving call index) to [(trip, departing call index)], indices from 0.
"""

from __future__ import annotations


def fx(runs: dict, people: list, edges: str = "", locks=(), links=None, no_pick=(), no_drop=(), name: str = "",
       slack: int = 900, changes=()) -> dict:
    trips = {}
    for r, spec in runs.items():
        stops, times = spec[0], spec[1:]
        trips[r] = [[s, t, t, int((r, i) not in no_pick and i < len(stops) - 1), int((r, i) not in no_drop and i > 0)]
                    for i, (s, t) in enumerate(zip(stops, times))]
    stops = sorted({c[0] for calls in trips.values() for c in calls})
    ppl = []
    for i, p in enumerate(people):
        o, d, ready, on, egress = (p[0], p[1], 0, None, 0) if len(p) == 2 else p
        ppl.append({"id": str(i), "origin": None if on else o, "access": 0, "dest": d, "egress": egress,
                    "ready": ready, "onboard": [on[0], on[1] + 2] if on else None, "slack": slack})
    lks = []
    for lk in locks:
        members, n, target = lk[0], lk[1], lk[2]
        kind = lk[3] if len(lk) > 3 else ("shared_segment" if target is None else "delivery")
        lks.append({"members": [str(m) for m in members], "min_shared": n, "kind": kind,
                    "recipient": None if target is None else str(target)})
    return {"id": name, "stops": {s: s for s in stops}, "trips": trips,
            "changes": [[s, s, 0, 0] for s in edges] + [list(c) for c in changes],
            "links": [[r, i + 1, u, j + 1, "continuation"] for (r, i), ts in (links or {}).items() for u, j in ts],
            "people": ppl, "locks": lks}


LOCK = (((0, 1), 120, None),)

FIXTURES = {
    "stagger": fx({"t": ("OXYD", 100, 200, 600, 900)}, ["OD", ("X", "Y", 199, None, 0)], locks=LOCK),
    "mixed": fx({"s": ("AX", 0, 90), "t": ("BXYD", 50, 100, 500, 900), "u": ("YE", 510, 830)}, ["AD", "BE"], "XY", LOCK),
    "cascade": fx({"t": ("OABC", 0, 350, 700, 1100), "u": ("AD", 360, 820)}, ["OD", "OB", "OC", "OC"], "A"),
    "through": fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]},
                  no_pick={("u", 0)}),
    "aboard": fx({"t": ("OXY", 0, 400, 800)}, [("O", "Y", 200, ("t", 0), 0), ("X", "Y", 240, None, 0)], locks=LOCK),
    "blocked": fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "XD"]),
    "escort": fx({"t": ("OXD", 100, 300, 500)}, ["OD", ("O", "X", 0, None, 600)], locks=(((0, 1), 120, 1),)),
    "join": fx({"t": ("OXD", 100, 300, 500)}, ["OD", "OD", "XD"]),
    "loop": fx({"t": ("OXOD", 100, 300, 500, 700), "s": ("OD", 50, 600)}, ["OD", "OD"]),
    "paired exits": fx({"t": ("POXY", 50, 100, 500, 600), "b": ("YX", 610, 700), "w": ("XD", 800, 900)},
                       ["OD", "PY"], "XY"),
    "rejoin": fx({"t": ("OX", 100, 500), "u": ("XY", 550, 850), "v": ("XY", 520, 900), "w": ("YD", 910, 1300)},
                 ["OD", "OD", "XY"], "XY", LOCK),
    "linked": fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]}),
}
for n in (4, 18, 24):
    FIXTURES[f"diversity {n}"] = fx({f"r{i}": ("POD", 50, 100, 500 + 20 * i) for i in range(n)}, ["OD", "PD"])
for first, second in (("z", "a"), ("a", "z")):
    FIXTURES[f"zero {first}"] = fx({first: ("OX", 100, 100), second: ("XY", 100, 100), "u": ("YD", 100, 600)},
                                   ["OD", "OD"], "XY", LOCK)
    FIXTURES[f"proof {first}"] = fx({first: ("OX", 100, 100), second: ("XY", 100, 100), "u": ("YD", 100, 600),
                                     "v": ("OD", 200, 700)}, ["OD", "YD"], "XY", LOCK)
FIXTURES["future"] = fx({"t": ("OXD", 100, 300, 500)}, [("O", "D", 0, ("t", 1), 0), ("O", "D", 0, ("t", 1), 0)])
FIXTURES["future"]["people"][1]["onboard"] = None
FIXTURES["future"]["people"][1]["origin"] = "O"
for k in FIXTURES:
    FIXTURES[k]["id"] = k
