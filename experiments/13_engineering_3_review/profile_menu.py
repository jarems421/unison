"""Fixed synthetic strict pair. Isolate fan-out, holding the number of rides fixed."""
import cProfile
from pathlib import Path
import pstats
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from unison.models import AccessStop, CompanionConstraint, Stop, StopCall, TimetableGraph, TransferEdge, TravellerRequest, Trip
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.collective import plan_collective_journey


def scenario(width):
    g = TimetableGraph("review", "2026-12-18")
    targets = [f"D{i}" for i in range(width)]
    for s in ["O", "X", *targets]:
        g.add_stop(Stop(s, s, fare_zones=(2,)))
    for i in range(24):
        calls = (StopCall(1, "O", 10*i, 10*i), StopCall(2, "X", 400+10*i, 400+10*i))
        g.add_trip(Trip(f"T{i}", g.service_date, "L", "L", "underground", "t", calls))
    for d in targets:
        g.add_transfer(TransferEdge("X", d, 120, 120, "street_walk_estimate", "uncertain"))
    reqs = tuple(TravellerRequest(t, (AccessStop("O"),), tuple(AccessStop(d, 60) for d in targets), 0)
                 for t in "AB")
    return CompiledTimetableIndex.build(g), reqs, (CompanionConstraint(("A", "B"), min_shared_sec=300),)


if __name__ == "__main__":
    for width in (1, 10, 50):
        args = scenario(width)
        start = perf_counter()
        result = plan_collective_journey(*args)
        print(width, round(perf_counter() - start, 4), result.status, result.search_diagnostics)
        prof = cProfile.Profile()
        prof.runcall(plan_collective_journey, *args)
        pstats.Stats(prof).strip_dirs().sort_stats("cumulative").print_stats(12)
