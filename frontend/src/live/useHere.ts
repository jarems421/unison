import { useEffect, useState } from "react";
import type { Fix } from "./near";

const KEY = "unison-here";
/** Browsers only give a location to a secure page (HTTPS, or this computer itself). */
export const canLocate = () => window.isSecureContext && "geolocation" in navigator;

/** This phone's location while the page is open and the person has turned it on. Held in memory only:
 * never stored, never sent. Asked again every 15 seconds, so a lost signal shows as lost. */
export function useHere() {
  const [on, setOn] = useState(() => { try { return canLocate() && localStorage.getItem(KEY) === "on"; } catch { return false; } });
  const [fix, setFix] = useState<Fix | null>(null);
  const [state, setState] = useState<"looking" | "found" | "lost" | "refused">("looking");
  const turn = (next: boolean) => {
    try { if (next) localStorage.setItem(KEY, "on"); else localStorage.removeItem(KEY); } catch { /* Not kept on this device */ }
    setFix(null); setState("looking"); setOn(next);
  };
  useEffect(() => {
    if (!on) return;
    let live = true, timer: ReturnType<typeof setTimeout>;
    const again = () => { if (live) timer = setTimeout(ask, 15000); };
    const ask = () => {
      if (document.hidden) return again();
      navigator.geolocation.getCurrentPosition(p => {
        if (!live) return;
        setFix({ lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy }); setState("found"); again();
      }, e => {
        if (!live) return;
        setFix(null);
        if (e.code === e.PERMISSION_DENIED) { turn(false); setState("refused"); } else { setState("lost"); again(); }
      }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 12000 });
    };
    ask();
    return () => { live = false; clearTimeout(timer); };
  }, [on]);
  return { on, fix, state, turn };
}
