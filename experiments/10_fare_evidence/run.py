"""Experiment 10: Unison's fare estimates against TfL's official single fares (roadmap 3C).

For every station-to-station request in the frozen benchmark whose Unison journey is a single
rail journey (no bus leg), compare the fare engine with TfL's Single Fare Finder data
(`StopPoint/{from}/FareTo/{to}`, adult pay as you go, dated). TfL lists a default route and
named alternatives ("Avoiding Zone 1 via ...", "Via Whitechapel, Shadwell or Canada Water").
The reference fare is the alternative whose named stations the Unison itinerary passes, or
the default route when none matches; the time class follows TfL's weekday peak rule.

Raw responses are cached under gitignored `data/cache/e3_fareto/`; only derived fares are
committed. Usage (repository root, snapshot built, after Experiment 09):
    python experiments/10_fare_evidence/run.py --fetch
    python experiments/10_fare_evidence/run.py --label after   # cache only, current fare engine
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import statistics
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))

from run import USER_AGENT, policy_named  # noqa: E402  (Experiment 09)
from unison.fares import _stop_zones, evaluate_journey_fare, is_weekday_peak  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import AccessStop, RideLeg, TravellerRequest, parse_hhmmss  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

HERE = Path(__file__).resolve().parent
REGISTRY = ROOT / "experiments/08_benchmark/registry.json"
CACHE = ROOT / "data/cache/e3_fareto"
RAIL = {"underground", "overground", "dlr", "elizabeth-line", "national-rail", "tram"}


def fareto(o: str, d: str, fetch: bool) -> list | dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{o}_{d}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if not fetch:
        return None
    url = f"https://api.tfl.gov.uk/StopPoint/{o}/FareTo/{d}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        payload = {"_http_error": e.code}
    except (urllib.error.URLError, TimeoutError) as e:
        return {"_network_error": str(e)}
    path.write_text(json.dumps(payload), encoding="utf-8")
    time.sleep(1.5)
    return payload


def routes(payload) -> list[dict]:
    """[{description, default, peak, off_peak}] for adult pay-as-you-go fares (pence)."""
    out = []
    if not isinstance(payload, list):
        return out
    for sec in payload:
        for row in sec.get("rows", []):
            if row.get("passengerType") != "Adult":
                continue
            fares, peak_desc = {}, ""
            for t in row.get("ticketsAvailable", []):
                if t.get("ticketType", {}).get("type") == "Pay as you go" and t.get("passengerType") == "Adult":
                    kind = (t.get("ticketTime", {}).get("type") or "").strip()  # TfL sends "Peak " too
                    fares[kind] = round(float(t["cost"]) * 100)
                    if kind == "Peak":
                        peak_desc = t.get("ticketTime", {}).get("description", "")
            if fares:
                out.append({"description": row.get("routeDescription", ""), "default": sec.get("index") == 1,
                            "peak": fares.get("Peak", fares.get("Anytime")),
                            "off_peak": fares.get("Off Peak", fares.get("Anytime")),
                            "peak_windows": peak_windows(peak_desc)})
    return out


def peak_windows(description: str) -> list[tuple[int, int]]:
    """Peak windows TfL states for this fare, e.g. "Monday to Friday from 0630 to 0930" (some
    evening journeys into Zone 1 have only the morning window), as seconds after midnight."""
    out = []
    for a, b in re.findall(r"(\d{4})\s*(?:to|-)\s*(\d{4})", description or ""):
        out.append((int(a[:2]) * 3600 + int(a[2:]) * 60, int(b[:2]) * 3600 + int(b[2:]) * 60))
    return out


def norm(name: str) -> str:
    n = name.lower()
    for junk in (" underground station", " rail station", " dlr station", " (london)", " station", "london "):
        n = n.replace(junk, "")
    return re.sub(r"[^a-z]", "", n)


def matching_routes(rs: list[dict], passed: set[str], touches_z1: bool) -> tuple[list[dict], str]:
    """Alternatives consistent with the itinerary; the default route if none is."""
    picked = []
    for r in rs:
        if r["default"]:
            continue
        desc = r["description"]
        if desc.lower().startswith("avoiding zone 1") and touches_z1:
            continue
        via = re.split(r"\bvia\b", desc, flags=re.I)[-1] if re.search(r"\bvia\b", desc, re.I) else ""
        names = [norm(x) for x in re.split(r",|/| or | and ", via) if norm(x)]
        if desc.lower().startswith("avoiding zone 1") and not names:
            picked.append(r)
        elif names and any(any(nm in p or p in nm for p in passed) for nm in names):
            picked.append(r)
    if picked:
        return picked, "alternative"
    return [r for r in rs if r["default"]], "default"


def journey_class(modes: set[str]) -> str:
    nr, tfl = "national-rail" in modes, bool(modes & (RAIL - {"national-rail"}))
    return "mixed" if nr and tfl else ("national-rail" if nr else "tfl-rail")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--label", default="before")
    ap.add_argument("--policy", default="baseline")
    args = ap.parse_args()
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    graph = load_london_graph(policy_named(args.policy), verbose=False)
    index = CompiledTimetableIndex.build(graph)
    rows = []
    for req in reg["individual"]:
        if req["kind"] != "station-station":
            continue
        ready = parse_hhmmss(req["depart"])
        origins = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(req["origin"]))
        dests = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(req["destination"]))
        res = plan_collective_journey(index, (TravellerRequest("X", origins, dests, ready, 900),))
        j = res.baselines.get("X")
        row = {"id": req["id"], "split": req["split"], "origin": req["origin"], "destination": req["destination"]}
        rides = [s for s in j.steps if isinstance(s, RideLeg)] if j else []
        if res.status != "ok" or not rides or any(s.mode not in RAIL for s in rides):
            row["status"] = "excluded_" + (res.status if res.status != "ok" else ("bus_leg" if rides else "no_ride"))
            rows.append(row)
            continue
        fare = evaluate_journey_fare(graph, j)
        passed = {norm(graph.stops[s.from_stop_id].name) for s in rides} | {
            norm(graph.stops[a.to_stop_id].name) for s in rides for a in s.atoms}
        touches_z1 = any(_stop_zones(graph, a.to_stop_id) == (1,) for s in rides for a in s.atoms) or \
            _stop_zones(graph, rides[0].from_stop_id) == (1,)
        rs = routes(fareto(req["origin"], req["destination"], args.fetch))
        # Time class from TfL's own stated peak windows for this fare (not the engine's rule)
        tod = rides[0].departure_sec % 86400
        windows = next((r["peak_windows"] for r in rs if r["default"] and r["peak_windows"]), None)
        peak = (is_weekday_peak(graph.service_date, rides[0].departure_sec) if windows is None else
                any(a <= tod < b for a, b in windows) and is_weekday_peak(graph.service_date, 8 * 3600))
        if not rs:
            row["status"] = "no_tfl_fare"
            rows.append(row)
            continue
        picked, basis = matching_routes(rs, passed, touches_z1)
        refs = sorted({r["peak" if peak else "off_peak"] for r in picked if r["peak" if peak else "off_peak"] is not None})
        default = next(r for r in rs if r["default"])
        engine = fare.amount_pence
        row.update({
            "status": "compared", "class": journey_class({s.mode for s in rides}), "peak": peak,
            "engine_pence": engine, "engine_basis": fare.tariff_basis, "engine_notes": list(fare.notes),
            "reference_pence": refs, "reference_basis": basis, "default_pence": default["peak" if peak else "off_peak"],
            "routes": [(r["description"], r["off_peak"], r["peak"]) for r in rs],
            "lines": [s.line_name for s in rides],
        })
        if not refs:
            row["verdict"] = "no_reference"
        elif engine is None:
            row["verdict"] = "engine_unknown"
        elif engine in refs:
            row["verdict"] = "exact"
        else:
            row["verdict"] = "wrong"
            row["error_pence"] = min((engine - r for r in refs), key=abs)
        rows.append(row)

    compared = [r for r in rows if r.get("status") == "compared"]
    summary = {}
    for split in ("dev", "heldout", "all"):
        for cls in ("tfl-rail", "national-rail", "mixed", "all"):
            sel = [r for r in compared if (split == "all" or r["split"] == split) and (cls == "all" or r["class"] == cls)]
            if not sel:
                continue
            v = Counter(r["verdict"] for r in sel)
            errs = [r["error_pence"] for r in sel if "error_pence" in r]
            summary[f"{split}/{cls}"] = {
                "n": len(sel), "exact": v["exact"], "wrong": v["wrong"], "unknown": v["engine_unknown"],
                "mean_abs_error_pence_when_wrong": round(statistics.mean(abs(e) for e in errs), 1) if errs else 0,
                "max_abs_error_pence": max((abs(e) for e in errs), default=0),
                "over": sum(e > 0 for e in errs), "under": sum(e < 0 for e in errs)}
    report = {"experiment": "10_fare_evidence", "label": args.label, "graph_version": graph.graph_version,
              "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "excluded": dict(Counter(r["status"] for r in rows if r.get("status") != "compared")),
              "summary": summary, "rows": rows}
    out = HERE / "results" / f"fares_{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    for k, v in summary.items():
        print(k, v)
    print("excluded", report["excluded"])
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
