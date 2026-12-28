import { useEffect, useState } from "react";
import { ArrowRight, Clock } from "lucide-react";
import { api, Shape, Station } from "./api";
import { forgetMe, keepMe, myName } from "./device";
import { blank, Fields, firstTime, ownStop, PersonFields, Ready, Remembered, remembered, TimeInput, toMe, wrong } from "./Fields";
import { StationField } from "./StationField";
import { day } from "./words";

type Draft = { shape: Shape; place: string; time: string; me: Fields };
const DRAFT = "unison-start";
function saved(stations: Station[]): Draft {
  try {
    const d = JSON.parse(sessionStorage.getItem(DRAFT) ?? "null");
    if (["home", "meet", "mixed"].includes(d?.shape) && typeof d.me?.name === "string") return d;
  } catch { /* Start afresh */ }
  return { shape: "home", place: "", time: "", me: remembered("home", stations) };
}

/** Start a trip: only what one person knows. Everyone else adds themselves. */
export function Start({ stations, health, onDemo }: { stations: Station[]; health: Ready; onDemo: () => void }) {
  const [draft, setDraft] = useState(() => saved(stations)), [known, setKnown] = useState(() => myName() !== "");
  const [asked, setAsked] = useState(false), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { try { sessionStorage.setItem(DRAFT, JSON.stringify(draft)); } catch { /* Kept in memory */ } }, [draft]);
  const time = draft.time || firstTime(health), { shape } = draft;
  const place = shape === "mixed" ? "" : draft.place;
  const missing = shape !== "mixed" && !place ? "Choose the station you all share." : wrong(shape, place, draft.me, "your");
  async function start() {
    setAsked(true);
    if (missing || busy) return;
    setBusy(true); setProblem(null);
    try {
      const { token } = await api.start({ shape, place: place || null, time, you: toMe(shape, draft.me) });
      keepMe(draft.me.name.trim(), ownStop(shape, draft.me));
      try { sessionStorage.removeItem(DRAFT); } catch { /* Nothing kept */ }
      location.hash = "trip=" + token;
    } catch (e) { setProblem((e as Error).message); setBusy(false); }
  }
  return <form className="builder" onSubmit={e => { e.preventDefault(); void start(); }}>
    <div className="ua-sheet-scroll">
      <div><h1>Go together</h1><p>Start a trip and send one link. Everyone adds their own station, and Unison finds the way that keeps you together.</p></div>
      <div className="shape" role="radiogroup" aria-label="Kind of trip">
        {([["home", "Heading home", "Same start"], ["meet", "Meeting up", "Same finish"], ["mixed", "Mixed", "All different"]] as const).map(([k, a, b]) =>
          <button type="button" key={k} role="radio" aria-checked={shape === k} onClick={() => setDraft({ ...draft, shape: k, me: ownStop(k, draft.me) ? draft.me : { ...draft.me, ...(k === "meet" ? { from: ownStop(shape, draft.me), to: "" } : { to: ownStop(shape, draft.me), from: "" }) } })}>{a}<small>{b}</small></button>)}
      </div>
      <div className="setting">
        {shape !== "mixed" && <label className="field"><span>{shape === "home" ? "Everyone leaves from" : "Everyone’s going to"}</span>
          <StationField key={shape} stations={stations} value={draft.place} onChange={p => setDraft({ ...draft, place: p })} label="Search stations" /></label>}
        <label className="field when"><span><Clock size={14} />{day(health.service_date)}, from</span>
          <TimeInput health={health} value={time} onChange={t => setDraft({ ...draft, time: t })} label="Leave from" /></label>
      </div>
      <div className="setting mine"><h2>And you?</h2>
        <PersonFields key={shape} shape={shape} value={draft.me} onChange={me => setDraft({ ...draft, me })} stations={stations} health={health} time={time} whose="your" />
        {known && <Remembered onForget={() => { forgetMe(); setKnown(false); setDraft({ ...draft, me: blank() }); }} />}</div>
      <button type="button" className="quiet" onClick={onDemo}>See an example trip first</button>
    </div>
    <div className="ua-sticky-footer stack">
      {(problem || (asked && missing)) && <p role="alert" className="problem">{(asked && missing) || problem}</p>}
      <button className="ua-btn-start" disabled={busy}>{busy ? "Starting…" : "Invite friends"}<ArrowRight size={18} /></button>
    </div>
  </form>;
}
