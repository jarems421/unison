import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Bookmark, ChevronRight, Moon, Plus, Sun, Users, X } from "lucide-react";
import { NAV_SCENARIOS, PlanOption } from "./data/navigationData";
import type { AppExperience } from "./components/LondonLeafletMap";
import { knownTrips } from "./live/device";
import { LiveApp, Route } from "./live/LiveApp";
import { day } from "./live/words";
import "./styles/app.css";
import "./styles/trips.css";

// Most people arrive from a friend’s link and never open the example.
const UnisonApp = lazy(() => import("./components/UnisonApp").then(m => ({ default: m.UnisonApp })));

const options = NAV_SCENARIOS.flatMap(s => s.options);
function readSaved() {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem("unison-saved") ?? "[]");
    return options.filter(o => Array.isArray(ids) && ids.includes(o.id));
  } catch { return []; }
}

const routeIn = (): Route => {
  const m = /^#(trip|join)=([\w-]+)$/.exec(location.hash);
  return m && { kind: m[1] as "trip" | "join", code: m[2] };
};

export default function App() {
  const [route, setRoute] = useState(routeIn);
  const [demo, setDemo] = useState(false);
  const [experience, setExperience] = useState<AppExperience>("plan");
  const [option, setOption] = useState(options[0]);
  const scenario = NAV_SCENARIOS.find(s => s.options.includes(option))!;
  const [saved, setSaved] = useState(readSaved);
  const [temporary, setTemporary] = useState(false);
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const [dialog, setDialog] = useState(false);
  const [version, setVersion] = useState(0);
  const modal = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const moved = () => { setRoute(routeIn()); setDemo(false); setDialog(false); };
    addEventListener("hashchange", moved);
    return () => removeEventListener("hashchange", moved);
  }, []);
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
    setDemo(true);
    setExperience("plan");
    setVersion(v => v + 1);
    setDialog(false);
  }
  function newTrip() {
    if (route) location.hash = "";
    setDemo(false);
    setVersion(v => v + 1);
  }

  function bookmark() {
    const next = saved.includes(option) ? saved.filter(o => o !== option) : [...saved,option];
    setSaved(next);
    try { localStorage.setItem("unison-saved", JSON.stringify(next.map(o => o.id))); }
    catch { setTemporary(true); }
  }

  const trips = dialog ? knownTrips() : [];
  return (
    <main className="trip">
      <header className="trip-header">
        <strong><img src="/unison.svg" width="44" height="38" alt="" />unison</strong>
        <nav aria-label="Trip tools">
          <button onClick={() => setDialog(true)} aria-label="Trips"><Users size={18}/><span>Trips</span></button>
          <button className="new-trip" onClick={newTrip} aria-label="New trip"><Plus size={18}/><span>New trip</span></button>
          <button onClick={toggleTheme} aria-label={dark ? "Use light mode" : "Use dark mode"}>{dark ? <Sun size={19}/> : <Moon size={19}/>}</button>
        </nav>
      </header>
      {demo ? <>
        <p className="practice"><b>Example trip.</b> Made-up friends and times, to show how Unison works.</p>
        <Suspense><UnisonApp key={version} scenario={scenario} option={option} selectOption={setOption}
          saved={saved.includes(option)} bookmark={bookmark}
          direction="warm-charcoal" experience={experience} onExperienceChange={setExperience} /></Suspense>
      </> : <LiveApp key={version} route={route} onDemo={() => openDemo(options[0])} />}
      <dialog ref={modal} className="trip-dialog" aria-labelledby="dialog-title" onCancel={() => setDialog(false)}>
        <div className="dialog-head">
          <h2 id="dialog-title">Your trips</h2>
          <button className="round" aria-label="Close" onClick={() => setDialog(false)}><X size={20}/></button>
        </div>
        {dialog && <div className="trip-library">
          {trips.length === 0 && <p>Trips you start or join appear here, on this device only.</p>}
          {trips.map(t => <button key={t.token} onClick={() => {location.hash = "trip=" + t.token; setDemo(false); setDialog(false);}}>
            <Users/><span>{t.title}<small>{day(t.date)}</small></span><ChevronRight/>
          </button>)}
          {saved.length > 0 && <h3>Saved examples</h3>}
          {temporary && <p>Storage is unavailable. Bookmarks last until reload.</p>}
          {saved.map(o => <button key={o.id} onClick={() => openDemo(o)}>
            <Bookmark/><span>{o.displayLabel} · {o.togetherMin} min together<small>{o.visualStops[0].stop} → {o.visualStops[o.visualStops.length-1].stop}</small></span><ChevronRight/>
          </button>)}
          <h3>Example trips</h3>
          {NAV_SCENARIOS.map(s => <button key={s.id} onClick={() => openDemo(s.options[0])}>
            <Users/><span>{s.label}<small>{s.routeTitle}</small></span><ChevronRight/>
          </button>)}
        </div>}
      </dialog>
    </main>
  );
}
