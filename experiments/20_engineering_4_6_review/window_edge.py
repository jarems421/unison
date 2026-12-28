"""Review of Engineering 4.6, S5: `if_missed` near the end of the snapshot window.

The snapshot keeps trips overlapping 17:00-24:00, so later departures are missing. A scan that runs past
the window end cannot say "exact" about what it did not find.

    PYTHONPATH="src;tests" python experiments/20_engineering_4_6_review/window_edge.py
"""

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.models import AccessStop, TravellerRequest
from unison.reliability import if_missed
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex

# O -> X at 100-400, then X -> D at 900; the next X -> D service leaves after the window and is not loaded.
g, _, _ = to_production(fx({"t": ("OX", 100, 400), "u": ("XD", 900, 1200)}, ["OD", "OD"], "X"))
g.time_window_sec = (0, 1000)
index = CompiledTimetableIndex.build(g)
reqs = tuple(TravellerRequest(t, (AccessStop("O", 0),), (AccessStop("D", 0),), 0, 900) for t in "AB")
res = plan_collective_journey(index, reqs)
plan = next(iter(res.recommended_by_category.values()))
for m in if_missed(index, plan, {r.traveller_id: r for r in reqs})["A"]:
    print("departs", m.departure_sec, "| next arrival", m.next_arrival_sec, "| timetable complete to", g.time_window_sec[1],
          "| says anything about the window:", getattr(m, "beyond_window", "no such field"))
