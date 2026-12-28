import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { api, ApiProblem, Invitation, Station } from "./api";
import { forgetMe, joined, keepMe, myName } from "./device";
import { blank, Fields, ownStop, PersonFields, Ready, Remembered, remembered, toMe, what, when, wrong } from "./Fields";
import { Face } from "./Story";
import { crowd } from "./words";

/** One invitation, opened by a friend: who is coming, and the only things Unison needs from you. */
export function Join({ code, stations, health, onNew }: { code: string; stations: Station[]; health: Ready; onNew: () => void }) {
  const [invite, setInvite] = useState<Invitation | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [mine, setMine] = useState(joined(code));
  const [typed, setMe] = useState<Fields | null>(null), [known, setKnown] = useState(() => myName() !== "");
  const [asked, setAsked] = useState(false), [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    const load = () => api.invitation(code).then(i => { if (live) { setInvite(i); setProblem(p => (p?.code === "offline" ? null : p)); } }, e => { if (live) setProblem(e); });
    void load();
    const poll = setInterval(() => { if (!document.hidden) void load(); }, 5000);
    return () => { live = false; clearInterval(poll); };
  }, [code]);
  if (!invite || problem?.code === "unknown_trip") return <><div className="ua-sheet-scroll waiting">
    {problem ? <><h1>{problem.code === "unknown_trip" ? "This invitation has ended" : "Can’t open this invitation"}</h1><p>{problem.message}</p></> : <p role="status">Opening the invitation…</p>}
  </div>{problem && <div className="ua-sticky-footer"><button className="ua-btn-start" onClick={onNew}>Start your own trip</button></div>}</>;

  const me = typed ?? remembered(invite.shape, stations);
  const names = { you: "", of: Object.fromEntries(invite.people.map(p => [p.id, p.name])) }, host = names.of[invite.organiser];
  const ids = invite.people.map(p => p.id), missing = wrong(invite.shape, invite.place?.id ?? "", me, "your");
  const about = <><div className="gathered">{ids.map(i => <div key={i}><Face id={i} names={names} /><small>{names.of[i]}</small></div>)}</div>
    <div><h1>{mine ? "You’re already in" : `Join ${crowd(ids, names, false)}`}</h1>
      <p>{what(invite.shape, invite.place)}. {when(invite.service_date, invite.time)}.</p></div></>;
  if (mine) return <><div className="ua-sheet-scroll">{about}<button className="quiet" onClick={() => { setMine(undefined); setMe(blank()); setKnown(false); }}>Join as someone else on this phone</button></div>
    <div className="ua-sticky-footer"><button className="ua-btn-start" onClick={() => location.replace("#trip=" + mine)}>Open your trip<ArrowRight size={18} /></button></div></>;
  async function join() {
    setAsked(true);
    if (missing || busy) return;
    setBusy(true); setProblem(null);
    try {
      const { token } = await api.join(code, toMe(invite!.shape, me));
      if (known || !myName()) keepMe(me.name.trim(), ownStop(invite!.shape, me)); // not when joining as someone else
      location.replace("#trip=" + token);
    } catch (e) { setProblem(e as ApiProblem); setBusy(false); }
  }
  return <form className="builder" onSubmit={e => { e.preventDefault(); void join(); }}>
    <div className="ua-sheet-scroll">{about}
      {invite.full ? <p className="problem">This group is full: Unison plans for up to twelve people.</p> : <>
        {invite.planned && <p className="problem">They already have a plan. Add yourself and {host} can plan again with you in it.</p>}
        <div className="setting"><PersonFields shape={invite.shape} value={me} onChange={setMe} stations={stations} health={health} time={invite.time} whose="your" />
          {known && <Remembered onForget={() => { forgetMe(); setKnown(false); setMe(blank()); }} />}</div>
        <p className="fine">{host} will see your station and your whole route. Everyone else sees your name, the parts you travel together and what you tap. You can use your location on the way, but it stays on your phone. The trip is deleted when the day ends.</p></>}
    </div>
    <div className="ua-sticky-footer stack">
      {(problem || (asked && missing)) && <p role="alert" className="problem">{(asked && missing) || problem?.message}</p>}
      <button className="ua-btn-start" disabled={busy || invite.full}>{busy ? "Joining…" : "I’m coming"}<ArrowRight size={18} /></button>
    </div>
  </form>;
}
