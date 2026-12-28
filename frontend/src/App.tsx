import { useEffect, useRef, useState } from "react";
import { Bookmark, ChevronRight, Moon, Plus, Sun, Users, X } from "lucide-react";
import { NAV_SCENARIOS, PlanOption } from "./data/navigationData";
import type { AppExperience } from "./components/LondonLeafletMap";
import { UnisonApp } from "./components/UnisonApp";
import { GroupEditor, GroupPreview, GroupTrip } from "./components/GroupTrip";
import "./styles/trips.css";

const options = NAV_SCENARIOS.flatMap(s => s.options);
function readSaved() {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem("unison-saved") ?? "[]");
    return options.filter(o => Array.isArray(ids) && ids.includes(o.id));
  } catch { return []; }
}

export default function App() {
  const [experience, setExperience] = useState<AppExperience>("plan");
  const [option, setOption] = useState(options[0]);
  const scenario = NAV_SCENARIOS.find(s => s.options.includes(option))!;
  const [saved, setSaved] = useState(readSaved);
  const [temporary, setTemporary] = useState(false);
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const [dialog, setDialog] = useState<"trips" | "new" | "edit" | null>(null);
  const [draft, setDraft] = useState<GroupTrip | null>(null);
  const [preview, setPreview] = useState(false);
  const [version, setVersion] = useState(0);
  const modal = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (dialog) modal.current?.showModal();
    else modal.current?.close();
  }, [dialog]);

  function toggleTheme() {
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#f6f4f1" : "#17151d");
    try { localStorage.setItem("unison-theme", next); } catch { /* In-memory preference */ }
    setDark(!dark);
  }

  function openDemo(route: PlanOption) {
    setOption(route);
    setPreview(false);
    setExperience("plan");
    setVersion(v => v + 1);
    setDialog(null);
  }

  function bookmark() {
    const next = saved.includes(option) ? saved.filter(o => o !== option) : [...saved,option];
    setSaved(next);
    try { localStorage.setItem("unison-saved", JSON.stringify(next.map(o => o.id))); }
    catch { setTemporary(true); }
  }

  return (
    <main className="trip">
      <header className="trip-header">
        <strong><img src="/unison.svg" width="44" height="38" alt="" />unison</strong>
        <nav aria-label="Trip tools">
          <button onClick={() => setDialog("trips")} aria-label="Trips"><Users size={18}/><span>Trips</span></button>
          <button className="new-trip" onClick={() => setDialog("new")} aria-label="New trip"><Plus size={18}/><span>New trip</span></button>
          <button onClick={toggleTheme} aria-label={dark ? "Use light mode" : "Use dark mode"}>{dark ? <Sun size={19}/> : <Moon size={19}/>}</button>
        </nav>
      </header>
      {preview && draft ?
        <GroupPreview trip={draft} edit={() => setDialog("edit")} examples={() => setDialog("trips")}/> :
        <UnisonApp key={version} scenario={scenario} option={option} selectOption={setOption}
          saved={saved.includes(option)} bookmark={bookmark}
          direction="warm-charcoal" experience={experience} onExperienceChange={setExperience} />}
      <dialog ref={modal} className="trip-dialog" aria-labelledby="dialog-title" onCancel={() => setDialog(null)}>
        <div className="dialog-head">
          <h2 id="dialog-title">{dialog === "trips" ? "Your trips" : dialog === "edit" ? "Edit trip" : "Plan together"}</h2>
          <button className="round" aria-label="Close" onClick={() => setDialog(null)}><X size={20}/></button>
        </div>
        {dialog === "trips" ? <div className="trip-library">
          {draft && <>
            <h3>Current draft</h3>
            <button onClick={() => {setPreview(true); setDialog(null);}}>
              <Users/><span>{draft.people.length} travellers · {draft.time}<small>Kept in this tab until you reload or replace it</small></span><ChevronRight/>
            </button>
          </>}
          <h3>Saved routes</h3>
          {!saved.length && <p>Tap the bookmark beside a route to find it here.</p>}
          {temporary && <p>Storage is unavailable. Bookmarks last until reload.</p>}
          {saved.map(o => <button key={o.id} onClick={() => openDemo(o)}>
            <Bookmark/><span>{o.displayLabel} · {o.togetherMin} min together<small>{o.visualStops[0].stop} → {o.visualStops[o.visualStops.length-1].stop} · Demo</small></span><ChevronRight/>
          </button>)}
          <h3>London demos</h3>
          {NAV_SCENARIOS.map(s => <button key={s.id} onClick={() => openDemo(s.options[0])}>
            <Users/><span>{s.label}<small>{s.routeTitle}</small></span><ChevronRight/>
          </button>)}
        </div> : dialog && <GroupEditor initial={dialog === "edit" ? draft : null} replacing={!!draft && dialog === "new"} onPreview={trip => {setDraft(trip); setPreview(true); setDialog(null);}}/>}
      </dialog>
    </main>
  );
}
