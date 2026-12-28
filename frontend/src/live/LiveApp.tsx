import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiProblem, Health, PlanAnswer, Station, TripAnswer } from "./api";
import { Builder, Draft, emptyDraft, endsOf, namesOf, toRequest } from "./Builder";
import { strands } from "./company";
import { PlanMap } from "./PlanMap";
import { Choice, choices, NoPlan, Results, Waiting } from "./Results";
import { Trip } from "./Trip";
import { day, people } from "./words";
import "../styles/live.css";

export type KnownTrip = { token: string; title: string; date: string };
const TRIPS = "unison-trips", DRAFT = "unison-draft";
export function knownTrips(): KnownTrip[] {
  try {
    const list: unknown = JSON.parse(localStorage.getItem(TRIPS) ?? "[]");
    return Array.isArray(list) ? list.filter(t => typeof t?.token === "string" && typeof t.title === "string" && typeof t.date === "string") : [];
  } catch { return []; }
}
function remember(trip: KnownTrip | null, token: string) {
  try { localStorage.setItem(TRIPS, JSON.stringify([...(trip ? [trip] : []), ...knownTrips().filter(t => t.token !== token)].slice(0, 20))); } catch { /* Not kept on this device */ }
}
function savedDraft(): Draft {
  try {
    const d = JSON.parse(sessionStorage.getItem(DRAFT) ?? "null");
    if (d?.version === 1 && Array.isArray(d.draft?.people) && Array.isArray(d.draft?.promises)) return d.draft;
  } catch { /* Start afresh */ }
  return emptyDraft();
}
const wait = (ms: number) => new Promise(r => setTimeout(r, ms));

export function LiveApp({ token, onDemo }: { token: string | null; onDemo: () => void }) {
  const [health, setHealth] = useState<Health | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [offline, setOffline] = useState<string | null>(null);
  const [draft, setDraft] = useState(savedDraft);
  const [phase, setPhase] = useState<"build" | "waiting" | "answer">("build");
  const [answer, setAnswer] = useState<PlanAnswer | null>(null);
  const [selected, setSelected] = useState<Choice | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = useRef(0), pending = useRef<string | null>(null);

  useEffect(() => {
    let live = true;
    (async () => {
      for (;;) {
        try {
          const h = await api.health();
          if (!live) return;
          if (h.state === "ready") {
            const list = await api.stations();
            if (live) { setStations(list); setHealth(h); setOffline(null); }
            return;
          }
          setHealth(h); setOffline(null);
          if (h.state === "failed") return;
        } catch (e) { if (live) setOffline((e as Error).message); }
        await wait(3000);
        if (!live) return;
      }
    })();
    return () => { live = false; };
  }, []);
  useEffect(() => { try { sessionStorage.setItem(DRAFT, JSON.stringify({ version: 1, draft })); } catch { /* Kept in memory */ } }, [draft]);
  // Leaving this screen stops a search nobody is waiting for.
  const stop = useCallback(() => {
    run.current++;
    if (pending.current) api.cancel(pending.current).catch(() => {});
    pending.current = null;
  }, []);
  useEffect(() => stop, [stop]);

  const names = useMemo(() => namesOf(draft), [draft]);
  const ends = useMemo(() => {
    const name = (id: string) => stations.find(s => s.id === id)?.name ?? "";
    return Object.fromEntries(draft.people.map(p => { const e = endsOf(draft, p); return [p.id, { from: name(e.from), to: name(e.to) }]; }));
  }, [draft, stations]);
  const chosen = useMemo(() => {
    const at = new Map<string, { station: Station; ids: string[]; start: boolean }>();
    for (const p of draft.people) for (const [k, id] of Object.entries(endsOf(draft, p))) {
      const station = stations.find(s => s.id === id);
      if (!station) continue;
      const spot = at.get(k + id) ?? { station, ids: [], start: k === "from" };
      spot.ids.push(p.id);
      at.set(k + id, spot);
    }
    return [...at.values()];
  }, [draft, stations]);
  const shown = useMemo(() => (phase === "answer" && selected ? strands(names.you, selected.parts[names.you], selected.parts) : []), [phase, selected, names]);

  async function plan(draft: Draft) {
    if (health?.state !== "ready") return;
    setDraft(draft);
    stop();
    const mine = ++run.current;
    setProblem(null); setPhase("waiting");
    try {
      const { request_id } = await api.plan(toRequest(draft, health));
      if (mine !== run.current) { api.cancel(request_id).catch(() => {}); return; }
      pending.current = request_id;
      for (let tries = 0, lost = 0; ; tries++) {
        await wait(tries < 6 ? 500 : 1000);
        if (mine !== run.current) return;
        let a: PlanAnswer;
        try { a = await api.poll(request_id); lost = 0; } catch (e) {
          if ((e as ApiProblem).code === "offline" && ++lost < 5) continue;
          throw e;
        }
        if (mine !== run.current) return;
        if (a.state === "pending" || a.state === "running") continue;
        pending.current = null;
        const c = a.state === "done" && a.status === "ok" ? choices(a) : [];
        setAnswer(a); setSelected(c[0] ?? null); setPhase("answer");
        return;
      }
    } catch (e) {
      if (mine === run.current) { pending.current = null; setProblem((e as Error).message); setPhase("build"); }
    }
  }
  async function choose() {
    setBusy(true); setProblem(null);
    try {
      const t = await api.share(answer!.request_id, { category: selected!.key, you: names.you, names: names.of });
      location.hash = "trip=" + t.token;
    } catch (e) { setProblem((e as Error).message); } finally { setBusy(false); }
  }
  const seen = useCallback((t: TripAnswer) => remember({
    token: token!, date: t.service_date, title: "With " + people(t.people.map(p => p.id).filter(i => i !== t.you), { you: t.you, of: Object.fromEntries(t.people.map(p => [p.id, p.name])) }, false),
  }, token!), [token]);
  const ended = useCallback(() => remember(null, token!), [token]);
  const edit = () => { setPhase("build"); setProblem(null); };

  const ready = health?.state === "ready" ? health : null;
  const banner = ready?.practice && <p className="practice"><b>Practice only.</b> Please don’t travel on these times.</p>;
  if (token) return <>{banner}<Trip key={token} token={token} onNew={() => { location.hash = ""; }} onSeen={seen} onEnded={ended} /></>;
  return <>{banner}<div className="ua-shell live">
    <div className="ua-map-stage stage-plan"><PlanMap all={shown} names={names} places={answer?.places ?? {}} ends={phase === "answer" && selected ? undefined : chosen} /></div>
    <section className="ua-sheet">
      {!ready || (ready.stale && !ready.practice) ? <><div className="ua-sheet-scroll waiting">
        {offline ? <><h1>Can’t reach the planner</h1><p>We’ll keep trying. You can look at an example trip while you wait.</p></>
          : health?.state === "failed" ? <><h1>The planner didn’t start</h1><p>Whoever runs it will need to take a look.</p></>
            : ready ? <><h1>This timetable has ended</h1><p>It covered {day(ready.service_date)}. New trips need a new timetable.</p></>
              : <><h1>Getting tonight’s timetable</h1><p role="status">This takes about half a minute after a restart.</p></>}
      </div><div className="ua-sticky-footer"><button className="ua-btn-details" onClick={onDemo}>See an example trip</button></div></>
        : phase === "waiting" ? <Waiting names={names} ids={draft.people.map(p => p.id)} onCancel={() => { stop(); edit(); }} />
          : phase === "answer" && answer && selected ? <Results answer={answer} names={names} ends={ends} selected={selected} onSelect={setSelected} onChoose={choose} onEdit={edit} busy={busy} problem={problem} />
            : phase === "answer" && answer ? <NoPlan maxExtra={ready.max_extra_min} answer={answer} names={names} ends={ends} onEdit={edit} />
              : <Builder draft={draft} setDraft={setDraft} stations={stations} health={ready} onPlan={plan} problem={problem} />}
    </section>
  </div></>;
}
