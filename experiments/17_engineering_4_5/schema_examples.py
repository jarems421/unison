"""Result schema examples (P10): what a consumer application receives, on synthetic fixtures.

Writes results/schema_examples.json with `unison.projection` views (schema "unison-result/1") for
an organiser, a traveller who joins a vehicle already carrying a companion, a rider told to stay
seated through a linked service, an escort who sees a companion off at their station (delivery to the door is refused in the trial), and a separate
fallback when the group requirement cannot be met. Stops are synthetic letters; no real place or
person appears.

Usage (repository root):  python experiments/17_engineering_4_5/schema_examples.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from oracle_fixtures import fx  # noqa: E402
from scenario_adapter import to_production  # noqa: E402
from unison.projection import SCHEMA, fallback_view, organiser_view, traveller_view  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402


def plan(raw):
    g, travellers, cons = to_production(raw)
    return plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons), cons


def main() -> None:
    join = fx({"t": ("XYD", 100, 300, 700)}, [("X", "D", 0, None, 0), ("Y", "D", 150, None, 0)])
    join["people"][0]["access"], join["people"][1]["access"] = 60, 90
    res_join, cons_join = plan(join)
    res_link, _ = plan(fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]}))
    res_escort, cons_escort = plan(fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)},
                                      ["OD", ("O", "X", 0, None, 120)], "X", locks=(((0, 1), 120, 1, "station_handoff"),)))
    res_conflict, cons_conflict = plan(fx({"t": ("OX", 100, 500), "u": ("YD", 600, 900)}, ["OX", "YD"],
                                          locks=(((0, 1), 120, None),)))
    out = {
        "schema": SCHEMA,
        "organiser": organiser_view(res_join),
        "joiner": traveller_view(res_join, "1"),
        "already_aboard_when_a_companion_joins": traveller_view(res_join, "0"),
        "stays_seated_through_a_linked_service": traveller_view(res_link, "0"),
        "station_handoff_escort": traveller_view(res_escort, "0"),
        "requirement_cannot_be_met": traveller_view(res_conflict, "0"),
        "fallback": fallback_view(res_conflict),
    }
    text = json.dumps(out, indent=1, sort_keys=True)
    json.loads(text)  # every view survives serialisation
    path = HERE / "results" / "schema_examples.json"
    path.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
