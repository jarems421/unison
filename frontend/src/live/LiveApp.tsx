import { useEffect, useState } from "react";
import { api, Health, Station } from "./api";
import { tidy } from "./device";
import { Join } from "./Join";
import { PlanMap } from "./PlanMap";
import { Start } from "./Start";
import { Trip } from "./Trip";
import { day, londonToday } from "./words";
import "../styles/live.css";

export type Route = { kind: "trip" | "join"; code: string } | null;
const NOBODY = { you: "", of: {} }, NONE: never[] = [], NOWHERE = {};
const wait = (ms: number) => new Promise(r => setTimeout(r, ms));

export function LiveApp({ route, onDemo }: { route: Route; onDemo: () => void }) {
  const [health, setHealth] = useState<Health | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [offline, setOffline] = useState(false);
  useEffect(() => { tidy(londonToday()); }, []);
  useEffect(() => {
    let live = true;
    (async () => {
      while (live) {
        try {
          const h = await api.health();
          const list = h.state === "ready" ? await api.stations() : [];
          if (!live) return;
          setStations(list); setHealth(h); setOffline(false);
          if (h.state !== "loading") return;
        } catch { if (live) setOffline(true); }
        await wait(3000);
      }
    })();
    return () => { live = false; };
  }, []);

  const ready = health?.state === "ready" ? health : null, onNew = () => { location.hash = ""; };
  // A trip opens on its own: it must not wait for the planner, or for a connection.
  if (route?.kind === "trip") return <Trip key={route.code} token={route.code} stations={stations} ready={ready} onNew={onNew} />;
  return <>
    {ready?.practice && <p className="practice"><b>Practice only.</b> Please don’t travel on these times.</p>}
    <div className="ua-shell live">
      <div className="ua-map-stage stage-plan is-low"><PlanMap all={NONE} names={NOBODY} places={NOWHERE} /></div>
      <section className="ua-sheet">
        {ready && route ? <Join key={route.code} code={route.code} stations={stations} health={ready} onNew={onNew} />
          : ready && !(ready.stale && !ready.practice) ? <Start stations={stations} health={ready} onDemo={onDemo} />
            : <><div className="ua-sheet-scroll waiting">
              {offline ? <><h1>Can’t reach the planner</h1><p>We’ll keep trying. You can look at an example trip while you wait.</p></>
                : health?.state === "failed" ? <><h1>The planner didn’t start</h1><p>Whoever runs it will need to take a look.</p></>
                  : ready ? <><h1>This timetable has ended</h1><p>It covered {day(ready.service_date)}. New trips need a new timetable.</p></>
                    : <><h1>Getting the timetable</h1><p role="status">This takes about half a minute after a restart.</p></>}
            </div><div className="ua-sticky-footer"><button className="ua-btn-details" onClick={onDemo}>See an example trip</button></div></>}
      </section>
    </div></>;
}
