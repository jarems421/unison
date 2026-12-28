"""A bounded planning service for a supervised London trial (Engineering 4.6, review C5).

One long-lived process holds one pinned timetable generation and plans group requests one or a few
at a time. The boundary is deliberately small:

* **Dated requests only.** A request names its service date and local London clock times
  (`YYYY-MM-DDTHH:MM[:SS]`, no offset). The service converts them to the snapshot's service-day
  seconds and refuses any date or time the snapshot does not cover, and any date before today
  (`allow_past_dates` is for evaluation runs only). Times after midnight belong to the previous
  service day when the snapshot window runs past 24:00.
* **Server-owned knobs.** A request carries travellers and companion requirements, nothing else;
  unknown fields are refused. Search settings are fixed here. Delivery to the door is refused
  (C1) and active-plan changes are switched off (C3).
* **Bounded work.** Submission answers at once: pending, or refused for overload before any work
  starts (queue full, or process memory above its limit less a per-request reserve). Each request
  has one deadline counted from submission, so time spent queued counts; a request whose deadline
  passed in the queue expires without starting. A running request can be cancelled; a stopped or
  expired request publishes nothing. Finished answers are kept for a limited time and number, then
  forgotten (Engineering 4.6 review, S4).
* **Pinned generation.** Each response names the timetable generation it used. Swapping in a new
  snapshot affects only requests submitted afterwards.
* **Startup.** After loading, the service collects and freezes the loaded objects (`gc.freeze`),
  so full collections do not pause requests for seconds (Experiment 17), and runs the native
  kernel's parity check; on any difference the kernel is switched off and Python is used.

Responses are plain JSON-serialisable dictionaries; the contract is in
docs/engineering/16-frontend-integration-contract.md.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import datetime as dt
import gc
import itertools
from pathlib import Path
import threading
import time
from typing import Callable

from unison.models import AccessStop, CompanionConstraint, OnboardState, TimetableGraph, TravellerRequest, format_clock_hhmm
from unison.projection import SCHEMA, organiser_view, traveller_view
from unison.reliability import if_missed
from unison.routing import native_dp
from unison.routing.budget import Budget, process_private_mb
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex

REQUEST_KEYS = {"request_id", "service_date", "travellers", "requirements", "deadline_sec"}
TRAVELLER_KEYS = {"id", "origins", "destinations", "ready_at", "max_detour_sec", "onboard"}
STOP_KEYS = {"stop", "walk_sec"}
EXPLANATION_MARGIN_SEC = 0.5  # explanations stop this long before the deadline
REQUIREMENT_KEYS = {"travellers", "mode", "min_shared_sec", "measure", "recipient"}
MAX_NAME = 64
TRIAL_MODES = ("shared_segment", "final_ride", "station_handoff")  # delivery refused (C1)


class RequestError(ValueError):
    """A request the service refuses as stated, with a stable code for the consumer."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Generation:
    """One loaded timetable: what every response is pinned to."""

    graph: TimetableGraph
    index: CompiledTimetableIndex
    version: str
    service_date: dt.date
    window: tuple[int, int] | None  # service-day seconds a ready time may take

    @classmethod
    def load(cls, graph: TimetableGraph) -> "Generation":
        index = CompiledTimetableIndex.build(graph)
        if hasattr(index, "prewarm"):
            index.prewarm()
        return cls(graph, index, graph.graph_version, dt.date.fromisoformat(graph.service_date),
                   graph.time_window_sec)


@dataclass
class Ticket:
    request_id: str
    submitted: float
    deadline: float
    generation: Generation
    travellers: tuple = ()
    constraints: tuple = ()
    state: str = "pending"  # pending | running | done | expired | cancelled | error
    started: float | None = None
    response: dict | None = None
    budget: Budget | None = None
    finished: float | None = None
    done: threading.Event = field(default_factory=threading.Event)


def _list(value, what: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RequestError("invalid_request", f"{what} must be a list")
    return value


def _name(value, what: str) -> str:
    """A JSON string naming something. Checked here because answers are keyed by these names: a list as
    a traveller id once ended the worker thread (Engineering 4.6 review, S1)."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_NAME:
        raise RequestError("invalid_request", f"{what} must be a string of 1 to {MAX_NAME} characters")
    return value


def _clock_seconds(value: str, gen: Generation) -> int:
    """Service-day seconds of a local London time `YYYY-MM-DDTHH:MM[:SS]` on this snapshot."""
    if not isinstance(value, str):
        raise RequestError("invalid_time", "ready_at must be a local London time YYYY-MM-DDTHH:MM[:SS]")
    try:
        when = dt.datetime.fromisoformat(value)
    except ValueError:
        raise RequestError("invalid_time", f"cannot read the time {value!r}") from None
    if when.tzinfo is not None:
        raise RequestError("invalid_time", "give local London time without an offset")
    day = (when.date() - gen.service_date).days
    sec = day * 86400 + when.hour * 3600 + when.minute * 60 + when.second
    lo, hi = gen.window if gen.window else (0, 48 * 3600)
    if day not in (0, 1) or not lo <= sec <= hi:
        raise RequestError("outside_snapshot", f"{value} is outside this timetable ({gen.service_date}, "
                                               f"{lo // 3600:02d}:{lo % 3600 // 60:02d}-{hi // 3600:02d}:{hi % 3600 // 60:02d})")
    return sec


def _stops(items, who: str, side: str) -> tuple[AccessStop, ...]:
    if not isinstance(items, list):
        raise RequestError("invalid_request", f"{who}: {side} must be a list")
    out = []
    for x in items:
        if not isinstance(x, dict) or set(x) - STOP_KEYS or "stop" not in x:
            raise RequestError("invalid_request", f"{who}: each {side} entry has 'stop' and optional 'walk_sec'")
        out.append(AccessStop(_name(x["stop"], f"{who}: a stop"), x.get("walk_sec", 0)))
    return tuple(out)


def parse_request(raw: dict, gen: Generation, today: dt.date, allow_past_dates: bool = False
                  ) -> tuple[tuple[TravellerRequest, ...], tuple[CompanionConstraint, ...]]:
    """The planner's inputs for a consumer request, or a RequestError. Values the planner validates
    itself (bounds, duplicates, unknown stops) are left to it, so there is one rule for each."""
    if not isinstance(raw, dict) or set(raw) - REQUEST_KEYS:
        raise RequestError("invalid_request", f"unknown fields {sorted(set(raw) - REQUEST_KEYS) if isinstance(raw, dict) else raw!r}")
    try:
        day = dt.date.fromisoformat(raw.get("service_date", ""))
    except (TypeError, ValueError):
        raise RequestError("invalid_request", "service_date must be YYYY-MM-DD") from None
    if day != gen.service_date:
        raise RequestError("outside_snapshot", f"this timetable is for {gen.service_date}, not {day}")
    if day < today and not allow_past_dates:
        raise RequestError("stale_snapshot", f"{day} has passed; this timetable cannot plan today's travel")
    travellers = []
    for t in _list(raw.get("travellers"), "travellers"):
        if not isinstance(t, dict) or set(t) - TRAVELLER_KEYS or "id" not in t:
            raise RequestError("invalid_request", "each traveller has id, origins or onboard, destinations, ready_at")
        _name(t["id"], "a traveller id")
        on = t.get("onboard")
        onboard = None
        if on is not None:
            if not isinstance(on, dict) or set(on) != {"trip_id", "next_call_seq"}:
                raise RequestError("invalid_request", f"{t['id']}: onboard has trip_id and next_call_seq")
            onboard = OnboardState(_name(on["trip_id"], f"{t['id']}: trip_id"), on["next_call_seq"])
        travellers.append(TravellerRequest(
            t["id"], _stops(t.get("origins", []), t["id"], "origins"), _stops(t.get("destinations"), t["id"], "destinations"),
            _clock_seconds(t.get("ready_at"), gen), t.get("max_detour_sec", 900), onboard=onboard))
    constraints = []
    for c in _list(raw.get("requirements"), "requirements"):
        if not isinstance(c, dict) or set(c) - REQUIREMENT_KEYS or not isinstance(c.get("travellers"), list):
            raise RequestError("invalid_request", "each requirement has travellers, mode, min_shared_sec, measure, recipient")
        for u in c["travellers"]:
            _name(u, "a traveller named in a requirement")
        if c.get("recipient") is not None:
            _name(c["recipient"], "a recipient")
        mode = c.get("mode", "shared_segment")
        if mode not in TRIAL_MODES:
            raise RequestError("unsupported_requirement", f"{mode!r} is not offered in this trial; use one of {TRIAL_MODES}")
        constraints.append(CompanionConstraint(tuple(c["travellers"]), mode=mode, escorted_traveller_id=c.get("recipient"),
                                               min_shared_sec=c.get("min_shared_sec", 120),
                                               measure=c.get("measure", "total")))
    return tuple(travellers), tuple(constraints)


def load_trial_graph(service_date: str, window: tuple[int, int] = (17 * 3600, 24 * 3600),
                     raw_dir: Path = Path("data/raw")) -> TimetableGraph:
    """The trial's timetable: the snapshot for `service_date`, wired for slower walkers
    (`RELIABLE_POLICY`, Experiment 19). Change times shown to people also carry the typical-walker time."""
    from unison.ingestion.london import RELIABLE_POLICY  # noqa: PLC0415
    from unison.ingestion.snapshot import load_london_graph  # noqa: PLC0415

    return load_london_graph(RELIABLE_POLICY, raw_dir, service_date, window, verbose=False)


class TrialService:
    """The bounded service. `plan` is injectable for tests; it receives (index, travellers,
    constraints, budget) and returns a CollectiveResult."""

    def __init__(self, graph: TimetableGraph, *, max_queue: int = 8, workers: int = 1,
                 default_deadline_sec: float = 60.0, max_deadline_sec: float = 120.0,
                 memory_limit_mb: float | None = None, reserve_mb: float = 400.0,
                 allow_past_dates: bool = False, freeze_gc: bool = True, check_native: bool = True,
                 plan: Callable | None = None, today: Callable[[], dt.date] | None = None,
                 consequence_scans: int = 24, keep_answers_sec: float = 1800.0, keep_answers: int = 200) -> None:
        self.generation = Generation.load(graph)
        self.startup: dict = {"generation": self.generation.version, "service_date": str(self.generation.service_date)}
        if check_native:
            ok = native_dp._load() is not None and native_dp.self_test()
            if not ok:
                native_dp.FORCE = False  # Python reference only
            self.startup["native_kernel"] = "in use" if ok else f"off ({native_dp.load_error or 'parity check failed'})"
            self.startup["native_kernel_sha256"] = native_dp.library_digest() if ok else None
        if freeze_gc:
            gc.collect()
            gc.freeze()
            self.startup["gc_frozen_objects"] = gc.get_freeze_count()
        self.max_queue, self.default_deadline, self.max_deadline = max_queue, default_deadline_sec, max_deadline_sec
        self.memory_limit_mb, self.reserve_mb = memory_limit_mb, reserve_mb
        self.allow_past_dates = allow_past_dates
        self.consequence_scans = consequence_scans
        self.keep_answers_sec, self.keep_answers = keep_answers_sec, keep_answers
        self._plan = plan or (lambda index, t, c, budget: plan_collective_journey(index, t, c, budget=budget))
        self._today = today or dt.date.today
        self._queue: deque[Ticket] = deque()
        self._tickets: dict[str, Ticket] = {}
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._ids = itertools.count(1)
        self._stopping = False
        self._workers = [threading.Thread(target=self._work, daemon=True) for _ in range(workers)]
        for w in self._workers:
            w.start()

    # -- consumer interface -------------------------------------------------------------------

    def submit(self, raw: dict) -> dict:
        """Answer at once: pending (with a ticket) or refused, before any planning work."""
        now = time.monotonic()
        gen = self.generation  # pinned for this request
        rid = str(raw.get("request_id") or f"r{next(self._ids)}") if isinstance(raw, dict) else f"r{next(self._ids)}"
        try:
            travellers, constraints = parse_request(raw, gen, self._today(), self.allow_past_dates)
            deadline = raw.get("deadline_sec", self.default_deadline)
            if not isinstance(deadline, (int, float)) or isinstance(deadline, bool) or not 0 < deadline <= self.max_deadline:
                raise RequestError("invalid_request", f"deadline_sec must be in (0, {self.max_deadline}]")
        except RequestError as exc:
            return self._refused(rid, gen, exc.code, str(exc))
        with self._lock:
            self._forget(now)
            if rid in self._tickets:
                return self._refused(rid, gen, "duplicate_request", "this request id is already in use")
            if len(self._queue) >= self.max_queue:
                return self._refused(rid, gen, "overloaded", "the service is busy; try again shortly")
            used = process_private_mb()
            if self.memory_limit_mb is not None and used is not None and used + self.reserve_mb > self.memory_limit_mb:
                return self._refused(rid, gen, "overloaded", "the service is at its memory limit; try again shortly")
            ticket = Ticket(rid, now, now + deadline, gen, travellers, constraints)
            self._tickets[rid] = ticket
            self._queue.append(ticket)
            self._wake.notify()
        return {"schema": SCHEMA, "request_id": rid, "state": "pending", "generation": gen.version,
                "deadline_sec": deadline}

    def poll(self, request_id: str) -> dict:
        with self._lock:
            ticket = self._tickets.get(request_id)
        if ticket is None:
            return {"schema": SCHEMA, "request_id": request_id, "state": "unknown"}
        if ticket.response is not None:
            return ticket.response
        return {"schema": SCHEMA, "request_id": request_id, "state": ticket.state,
                "generation": ticket.generation.version}

    def wait(self, request_id: str, timeout: float | None = None) -> dict:
        with self._lock:
            ticket = self._tickets.get(request_id)
        if ticket is not None:
            ticket.done.wait(timeout)
        return self.poll(request_id)

    def cancel(self, request_id: str) -> dict:
        with self._lock:
            ticket = self._tickets.get(request_id)
            if ticket is None:
                return {"schema": SCHEMA, "request_id": request_id, "state": "unknown"}
            if ticket.state == "pending":
                self._queue.remove(ticket)
                self._finish(ticket, "cancelled", None, ("cancelled before it started",))
            elif ticket.state == "running" and ticket.budget is not None:
                ticket.budget.cancel()
        return self.poll(request_id)

    def propose_change(self, *_args, **_kw) -> dict:
        """Active-plan changes are switched off for the trial (review C3)."""
        return {"schema": SCHEMA, "state": "disabled",
                "message": "Changing an agreed plan is not available in this trial; plan again if needed."}

    def swap_generation(self, graph: TimetableGraph) -> dict:
        """Load a new snapshot; requests already submitted keep the generation they were pinned to."""
        new = Generation.load(graph)
        if self.startup.get("gc_frozen_objects") is not None:
            gc.collect()
            gc.freeze()
        with self._lock:
            old, self.generation = self.generation, new
        return {"previous": old.version, "current": new.version}

    def health(self) -> dict:
        with self._lock:
            queued = len(self._queue)
            running = sum(t.state == "running" for t in self._tickets.values())
        gen = self.generation
        return {"generation": gen.version, "service_date": str(gen.service_date),
                "stale": gen.service_date < self._today(), "queued": queued, "running": running,
                "max_queue": self.max_queue, "memory_mb": process_private_mb(), **self.startup}

    def close(self) -> None:
        with self._lock:
            self._stopping = True
            self._wake.notify_all()
        for w in self._workers:
            w.join(timeout=5)

    # -- internals ----------------------------------------------------------------------------

    def _forget(self, now: float) -> None:
        """Drop finished answers past their time or number, oldest first. Called under the lock."""
        done = [t for t in self._tickets.values() if t.finished is not None]
        done.sort(key=lambda t: t.finished)
        surplus = len(done) - self.keep_answers
        for i, t in enumerate(done):
            if i < surplus or now - t.finished > self.keep_answers_sec:
                del self._tickets[t.request_id]

    def _refused(self, rid: str, gen: Generation, code: str, message: str) -> dict:
        return {"schema": SCHEMA, "request_id": rid, "state": "refused", "generation": gen.version,
                "error": {"code": code, "message": message}}

    def _consequences(self, ticket: Ticket, result) -> dict:
        """For each recommended plan, Balanced first, what missing each change would cost: exact scans
        of the timetable, at most `consequence_scans` a plan and only while the request's deadline
        allows. {category: {traveller: [consequence]}}; plans shared by categories are scanned once."""
        reqs = {r.traveller_id: r for r in ticket.travellers}
        stop_at = ticket.deadline - EXPLANATION_MARGIN_SEC
        by_plan: dict[int, dict] = {}
        out = {}
        for cat, plan in sorted(result.recommended_by_category.items(), key=lambda x: x[0] != "Balanced"):
            if self.consequence_scans > 0 and time.monotonic() < stop_at:
                if id(plan) not in by_plan:
                    by_plan[id(plan)] = self._plan_consequences(ticket, plan, reqs, stop_at)
                out[cat] = by_plan[id(plan)]
        return out

    def _plan_consequences(self, ticket: Ticket, plan, reqs: dict, stop_at: float) -> dict:
        out = {}
        for t, items in if_missed(ticket.generation.index, plan, reqs, max_scans=self.consequence_scans,
                                  out_of_time=lambda: ticket.budget.cancelled or time.monotonic() >= stop_at).items():
            out[t] = [{"at": m.stop_id, "departs": format_clock_hhmm(m.departure_sec), "spare_sec": m.spare_sec,
                       "evidence": m.evidence,
                       "next_arrival": None if m.next_arrival_sec is None else format_clock_hhmm(m.next_arrival_sec),
                       "delay_sec": m.delay_sec, "company_lost": list(m.lost_company),
                       "exact": m.exact,
                       "basis": "exact timetable scan (not a probability)" if m.exact else
                                "not known: a later service may run that this timetable does not hold"} for m in items]
        return out

    def _finish(self, ticket: Ticket, state: str, result, messages: tuple = (), consequences: dict | None = None) -> None:
        resp = {"schema": SCHEMA, "request_id": ticket.request_id, "state": state,
                "generation": ticket.generation.version,
                "queued_sec": round((ticket.started or time.monotonic()) - ticket.submitted, 3)}
        if result is not None:
            resp["status"] = result.status
            resp["organiser"] = organiser_view(result)
            resp["travellers"] = {r.traveller_id: traveller_view(result, r.traveller_id) for r in ticket.travellers}
            for cat, people in (consequences or {}).items():
                shown = resp["organiser"]["categories"].get(cat, {}).get("travellers", {})
                for t, items in people.items():
                    if t in shown:
                        shown[t]["if_missed"] = items
                    if cat == "Balanced" and "plan" in resp["travellers"].get(t, {}):
                        resp["travellers"][t]["plan"]["if_missed"] = items
        if messages:
            resp["messages"] = list(messages)
        ticket.state, ticket.response, ticket.finished = state, resp, time.monotonic()
        ticket.done.set()

    def _work(self) -> None:
        while True:
            with self._lock:
                while not self._queue and not self._stopping:
                    self._wake.wait()
                if self._stopping:
                    return
                ticket = self._queue.popleft()
                remaining = ticket.deadline - time.monotonic()
                if remaining <= 0:
                    self._finish(ticket, "expired", None, ("waited past its deadline in the queue; nothing was planned",))
                    continue
                ticket.state = "running"
                ticket.budget = Budget(remaining, memory_mb=self.memory_limit_mb)
                ticket.started = time.monotonic()
            try:
                result = self._plan(ticket.generation.index, ticket.travellers, ticket.constraints, ticket.budget)
            except Exception as exc:  # noqa: BLE001 - a failure is reported, never a partial plan
                with self._lock:
                    self._finish(ticket, "error", None, (f"internal error: {type(exc).__name__}",))
                continue
            # Late or not is decided when the plan is ready: the optional explanation below can
            # never turn a finished plan into an expired one (review S3).
            late = time.monotonic() > ticket.deadline
            consequences = {}
            if result.status == "ok" and not ticket.budget.cancelled and not late:
                try:
                    consequences = self._consequences(ticket, result)
                except Exception:  # noqa: BLE001 - an optional explanation never fails the request
                    consequences = {}
            with self._lock:
                if ticket.budget.cancelled:
                    self._finish(ticket, "cancelled", None, ("cancelled while planning; nothing is claimed",))
                elif result.status == "search_incomplete" or late:
                    self._finish(ticket, "expired", None, ("the deadline passed before the search finished; "
                                                           "nothing is claimed",))
                else:
                    try:
                        self._finish(ticket, "done", result, consequences=consequences)
                    except Exception as exc:  # noqa: BLE001 - one unshowable answer never stops the worker (S1)
                        self._finish(ticket, "error", None, (f"internal error: {type(exc).__name__}",))
