"""Public station/line observations only. Raw responses stay in ignored local cache."""
import hashlib, json, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/cache/observations"
AGENT = "UnisonTransitResearch/0.2 (+https://github.com/jarems421/unison)"
QUERIES = ["Line/" + line + "/Arrivals" for line in
           ("24", "n1", "victoria", "jubilee", "windrush", "elizabeth", "dlr")]
QUERIES += ["Line/victoria,jubilee,windrush,elizabeth,dlr/Status",
            "StopPoint/910GHRNHILL/Arrivals"]

def instant():
    return datetime.now(timezone.utc)

def age(now, value):
    if value:
        t = datetime.fromisoformat(value)
        if t.tzinfo:
            return round((now-t).total_seconds(),1)

def observe(path):
    req = urllib.request.Request("https://api.tfl.gov.uk/"+path,
             headers={"User-Agent":AGENT,"Accept":"application/json"})
    start = time.monotonic()
    row = dict(path=path, sent=instant().isoformat())
    try:
        with urllib.request.urlopen(req,timeout=18) as r:
            data = r.read()
            now = instant()
            row.update(http=r.status, received=now.isoformat(), age=r.headers.get("Age"),
                       cache_control=r.headers.get("Cache-Control"), elapsed=round(time.monotonic()-start,3),
                       sha256=hashlib.sha256(data).hexdigest())
            (CACHE/row["sha256"]).write_bytes(data)
            rows = json.loads(data)
            if not isinstance(rows,list):
                return dict(row, issue="non-list")
            row["rows"] = len(rows)
            if path.endswith("/Status"):
                row["states"] = [s.get("statusSeverityDescription") for line in rows for s in line.get("lineStatuses",[])]
            elif rows:
                ages = [a for item in rows if (a:=age(now,item.get("timestamp"))) is not None]
                row["ages_min_median_max_sec"] = [min(ages), median(ages), max(ages)] if ages else None
                row["present"] = {k:sum(bool(d.get(k)) for d in rows) for k in
                    ("tripId","vehicleId","naptanId","platformName","expectedArrival","timestamp","currentLocation")}
                row["vehicle_distinct"] = len({x["vehicleId"] for x in rows if x.get("vehicleId")})
                row["vehicle_zero"] = sum(str(x.get("vehicleId"))=="0" for x in rows)
                row["past_eta"] = sum((age(now,x.get("expectedArrival")) or 0)>0 for x in rows)
                row["expired"] = sum((age(now,x.get("timeToLive")) or 0)>0 for x in rows)
            return row
    except urllib.error.HTTPError as e:
        return dict(row,http=e.code)
    except (OSError,ValueError) as e:
        return dict(row,issue=type(e).__name__)

if __name__ == "__main__":
    CACHE.mkdir(parents=True,exist_ok=True)
    for i in range(3):
        if i:
            time.sleep(65)
        for path in QUERIES:
            row = observe(path)
            print(json.dumps(dict(row,iteration=i)),flush=True)
            if row.get("http")==429:
                raise SystemExit("Quota response, stopping")
            time.sleep(1.6)
