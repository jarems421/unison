"""Review of Engineering 4.6: each finding as an observable behaviour of the service, on a tiny graph.

    PYTHONPATH="src;tests" python experiments/20_engineering_4_6_review/audit.py

Prints what happens; fixes nothing. The matching regression tests are in tests/test_service_robustness.py.
"""

from __future__ import annotations

import datetime as dt
import threading
import time

from test_service import graph, request, service
from unison.routing.collective import plan_collective_journey
from unison import service as service_module

threading.excepthook = lambda a: print(f"   worker thread died: {a.exc_type.__name__}: {a.exc_value}")


def s1_malformed_id_stops_the_service() -> None:
    svc = service()
    bad = request(request_id="bad")
    bad["travellers"][0]["id"] = ["A"]
    print("S1 list as traveller id ->", svc.submit(bad)["state"], "->", svc.wait("bad", 2)["state"])
    svc.submit(request(request_id="good"))
    print("   next valid request ->", svc.wait("good", 2)["state"], "| workers alive:", [w.is_alive() for w in svc._workers])


def s2_wrong_types_escape_submit() -> None:
    svc = service()
    for name, raw in (("travellers: 5", request(travellers=5)), ("requirements: 5", request(requirements=5)),
                      ("traveller without destinations", request(travellers=[{"id": "A", "origins": [{"stop": "O"}],
                                                                              "ready_at": "2026-12-21T00:00"}])),
                      ("requirement naming a list", request(requirements=[{"travellers": [["A"], "B"]}]))):
        try:
            r = svc.submit(raw)
            print("S2", name, "->", r["state"], r.get("error", {}).get("code"))
        except Exception as exc:  # noqa: BLE001
            print("S2", name, "-> escaped as", type(exc).__name__)
    svc.close()


def s3_an_optional_explanation_expires_a_finished_plan() -> None:
    real = service_module.if_missed

    def slow(*a, **k):
        time.sleep(0.6)  # what 24 London scans can take
        return real(*a, **k)
    service_module.if_missed = slow
    svc = service(plan=lambda i, t, c, b: (time.sleep(0.2), plan_collective_journey(i, t, c, budget=b))[1])
    svc.submit(request(request_id="q", deadline_sec=0.6))
    print("S3 plan ready at ~0.2 s of 0.6 s, explanation takes 0.6 s ->", svc.wait("q", 5)["state"])
    svc.close()
    service_module.if_missed = real


def s4_results_are_kept_for_ever() -> None:
    svc = service(max_queue=300)
    for i in range(200):
        svc.submit(request(request_id=f"q{i}"))
    svc.wait("q199", 60)
    print("S4 finished requests still held after 200:", len(svc._tickets))
    svc.close()


if __name__ == "__main__":
    s1_malformed_id_stops_the_service()
    s2_wrong_types_escape_submit()
    s3_an_optional_explanation_expires_a_finished_plan()
    s4_results_are_kept_for_ever()
