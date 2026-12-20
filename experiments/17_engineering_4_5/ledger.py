"""Experiment 17 evidence ledger (Engineering 4.5, package P0).

An attempt is one planner run on one request under one fully described configuration. Every
attempt carries the fingerprints needed to decide whether two attempts may be compared:

* source: the revision of the tree holding `src/`, whether it was modified and a hash of that
  modification (two dirty runs of one revision are different code);
* runner: a hash of the runner files themselves, so an edited runner is a new configuration;
* interpreter, OS and hardware (CPU model, logical cores, physical memory);
* graph version, transfer policy tag, registry hash, budget, menu mode, GC setting, seed.

The ledger is append-only. It refuses a duplicate attempt ID, refuses to write anywhere but
this experiment's `results/` folder (historic Experiment 14 records are read-only here), and
`pair()` refuses to compare attempts whose controlled fields differ unless the caller names the
field it deliberately varies. Projections turn a plan into two comparable forms: the dated
actions each person takes, and the outcomes they experience.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ROOT = HERE.parents[1]

# Fields two attempts must share to be compared. A comparison that varies one of these on
# purpose (the code under test, say) names it in `pair(..., vary=...)`.
CONTROLLED = ("graph_version", "policy_tag", "registry_sha256", "budget_sec", "runner_sha256", "python",
              "os", "cpu", "logical_cores", "memory_gb", "gc_freeze", "menu_search", "source_sha256", "native_dp")
IDENTITY = CONTROLLED + ("code_revision", "code_dirty", "dirty_sha256", "group", "variant", "repeat", "seed", "trace",
                         "warmup", "planner_kw")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def runner_hash(files: list[Path]) -> str:
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(f.name.encode())
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def source_identity(src: Path) -> dict:
    """Revision of the checkout holding `src`, whether `src` differs from it and a hash of the
    difference, plus a content hash of every planner source file (independent of git)."""
    tree = src.parent
    git = lambda *a: subprocess.run(["git", *a], cwd=tree, capture_output=True, text=True).stdout  # noqa: E731
    rev = git("rev-parse", "HEAD").strip()
    diff = git("diff", "HEAD", "--", "src")
    untracked = git("ls-files", "--others", "--exclude-standard", "--", "src").strip()
    h = hashlib.sha256()
    for f in sorted(src.rglob("*.py")):
        h.update(str(f.relative_to(src)).replace("\\", "/").encode())
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return {"code_revision": rev, "code_dirty": bool(diff.strip() or untracked),
            "dirty_sha256": _sha((diff + untracked).encode())[:16] if (diff.strip() or untracked) else None,
            "source_sha256": h.hexdigest()[:16]}


def machine_identity() -> dict:
    cpu = platform.processor() or "unknown"
    if os.name == "nt":
        try:
            import winreg  # noqa: PLC0415

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    mem = None
    if os.name == "nt":
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = MS()
        ms.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            mem = round(ms.ullTotalPhys / 2**30)
    return {"python": sys.version.split()[0], "os": f"{platform.system()} {platform.release()} {platform.version()}",
            "cpu": cpu, "logical_cores": os.cpu_count(), "memory_gb": mem}


def attempt_id(rec: dict) -> str:
    return _sha(json.dumps({k: rec.get(k) for k in IDENTITY}, sort_keys=True).encode())[:20]


class DuplicateAttempt(Exception):
    pass


class Ledger:
    """Append-only JSON lines under this experiment's results folder."""

    def __init__(self, path: Path) -> None:
        path = Path(path).resolve()
        if RESULTS.resolve() not in path.parents:
            raise PermissionError(f"refusing to write outside {RESULTS}: {path} (historic records are read-only)")
        self.path = path
        self.ids: set[str] = set()
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                if rec["attempt_id"] in self.ids:
                    raise DuplicateAttempt(f"{path} already holds attempt {rec['attempt_id']} twice")
                self.ids.add(rec["attempt_id"])

    def has(self, rec: dict) -> bool:
        return attempt_id(rec) in self.ids

    def append(self, rec: dict) -> dict:
        rec = {**rec, "attempt_id": attempt_id(rec)}
        if rec["attempt_id"] in self.ids:
            raise DuplicateAttempt(f"attempt {rec['attempt_id']} ({rec.get('label')}, {rec.get('group')}) exists")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        self.ids.add(rec["attempt_id"])
        return rec


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


class Incomparable(Exception):
    pass


def pair(a: dict, b: dict, vary: tuple[str, ...] = ()) -> None:
    """Raise unless `a` and `b` share every controlled field except those named in `vary`."""
    diff = [k for k in CONTROLLED if k not in vary and a.get(k) != b.get(k)]
    if diff:
        raise Incomparable(", ".join(f"{k}: {a.get(k)!r} != {b.get(k)!r}" for k in diff))


# --- projections ---------------------------------------------------------------------------


def actions(journey) -> list[list]:
    """Each person's dated actions, in order: what they physically do, independent of how the
    planner represented it. A stay-aboard link is its own action, never an alight and board."""
    from unison.models import RideLeg  # noqa: PLC0415

    out: list[list] = []
    for s in journey.steps:
        if isinstance(s, RideLeg):
            if s.in_seat_from_previous:
                out.append(["stay", s.trip_id, s.from_seq, s.from_stop_id, s.departure_sec])
            else:
                out.append(["board", s.trip_id, s.from_seq, s.from_stop_id, s.departure_sec])
            out.append(["ride_to", s.trip_id, s.to_seq, s.to_stop_id, s.arrival_sec])
        else:
            out.append([s.kind, s.from_stop_id, s.to_stop_id, s.start_sec, s.end_sec])
    # a ride followed by a stay-aboard leg is not an alighting
    return out


def action_projection(plan) -> dict:
    return {t: actions(j) for t, j in sorted(plan.journeys.items())}


def outcome_projection(plan) -> dict:
    from unison.models import decision_fare  # noqa: PLC0415

    people = {}
    for t, j in sorted(plan.journeys.items()):
        comp = plan.comparison.get(t)
        people[t] = {
            "arrive": j.arrival_sec, "delay": j.arrival_sec - plan.baselines[t].arrival_sec,
            "fare": decision_fare(j.fare), "fare_shown": j.fare.amount_pence if j.fare else None,
            "fare_grade": j.fare.confidence if j.fare else None, "changes": j.vehicle_changes,
            "walk": j.walking_sec,
            "spares": [list(c) for c in comp.connections] if comp is not None else None,
            "saving": comp.saving_pence if comp is not None else None,
        }
    return {"people": people, "accompanied": plan.accompanied_person_moving_sec,
            "full_party": plan.full_party_moving_sec,
            "continuous": getattr(plan, "longest_continuous_shared_sec", None),
            "total_delay": plan.total_delay_sec, "max_delay": plan.max_delay_sec}


def ride_signature(plan) -> dict:
    """The Experiment 12/14 signature (trip:from-to per ride), for comparison with legacy rows."""
    from unison.models import RideLeg  # noqa: PLC0415

    return {t: [f"{s.trip_id}:{s.from_seq}-{s.to_seq}" for s in j.steps if isinstance(s, RideLeg)]
            for t, j in sorted(plan.journeys.items())}


def censored_quantile(values: list[float | None], q: float, budget: float | None) -> str:
    """Nearest-rank quantile (rank ceil(q*n)) over attempts; a stopped attempt (None) is
    censored above the budget and a quantile landing on one is reported as '> budget'."""
    xs = sorted(float("inf") if v is None else v for v in values)
    if not xs:
        return "-"
    k = max(1, -(-int(q * 1000) * len(xs) // 1000))  # ceil(q * n) without float drift
    v = xs[min(len(xs), k) - 1]
    return f"> {budget:g} s" if v == float("inf") else f"{v:.2f} s"
