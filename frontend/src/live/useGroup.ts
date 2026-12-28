import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { api, ApiProblem, Do, GroupView } from "./api";
import { forget, keep, kept, remember, Tap } from "./device";
import { people } from "./words";

/** One private link: its latest view, kept on the phone so that the trip still opens with no signal.
 *  Progress taps are saved here first and sent when they can be. An answer is never saved for later:
 *  nobody should think they have said yes when the others have not heard it. */
export function useGroup(token: string) {
  const first = useRef(kept(token));
  const [view, setView] = useState<GroupView | null>(first.current?.view ?? null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [lost, setLost] = useState(false);
  const [busy, setBusy] = useState(false);
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const at = useRef(first.current?.at ?? 0), tap = useRef<Tap | null>(first.current?.tapped ?? null);
  const changes = useRef(0), loading = useRef(false), sending = useRef(false), latest = useRef(view);

  const store = useCallback(() => { if (latest.current) keep(token, { view: latest.current, at: at.current, tapped: tap.current }); }, [token]);
  const take = useCallback((v: GroupView) => {
    latest.current = v;
    at.current = Date.now();
    setView(v); setLost(false);
    const others = v.people.filter(p => p.id !== v.you).map(p => p.id);
    remember({ token, date: v.service_date, invite: v.invite, title: others.length
      ? "With " + people(others, { you: v.you, of: Object.fromEntries(v.people.map(p => [p.id, p.name])) }, false) : "Waiting for friends" });
    store();
  }, [token, store]);
  const failed = useCallback((e: ApiProblem) => {
    if (e.code === "offline" && latest.current) { setLost(true); return; }
    if (e.code === "unknown_trip") { forget(token); latest.current = null; setView(null); }
    setProblem(e);
  }, [token]);

  const send = useCallback(async () => {
    if (sending.current) return;
    sending.current = true;
    try {
      while (tap.current) {
        const t: Tap = tap.current;
        changes.current++;
        const v = await api.change(token, { do: "done", ...t });
        if (tap.current === t) tap.current = null;
        take(v);
      }
    } catch (e) {
      if ((e as ApiProblem).code !== "offline") tap.current = null;
      failed(e as ApiProblem);
    } finally { changes.current++; sending.current = false; store(); redraw(); }
  }, [token, take, failed, store]);

  const load = useCallback(async () => {
    if (loading.current) return;
    loading.current = true;
    const before = changes.current;
    try {
      const v = await api.trip(token);
      if (before !== changes.current) return; // a change since then has a newer view
      take(v);
      if (tap.current && tap.current.trip === v.trip?.id) void send();
      else if (tap.current) { tap.current = null; store(); }
    } catch (e) { failed(e as ApiProblem); } finally { loading.current = false; }
  }, [token, take, failed, send, store]);

  useEffect(() => {
    void load();
    const again = () => { if (!document.hidden) void load(); };
    const poll = setInterval(again, 5000);
    document.addEventListener("visibilitychange", again);
    addEventListener("online", again);
    return () => { clearInterval(poll); document.removeEventListener("visibilitychange", again); removeEventListener("online", again); };
  }, [load]);

  /** Make a change now, or say why not. True when it was made. */
  const change = useCallback(async (c: Do): Promise<boolean> => {
    setBusy(true); setProblem(null);
    changes.current++;
    try {
      const v = await api.change(token, c);
      if (c.do === "end" || c.do === "leave") forget(token);
      else take(v);
      return true;
    } catch (e) {
      const p = e as ApiProblem;
      if (p.code === "offline") setProblem(new ApiProblem("offline", "That wasn’t sent: there’s no connection. Try again when you have signal."));
      else { failed(p); if (p.code === "plan_changed") void load(); }
      return false;
    } finally { changes.current++; setBusy(false); }
  }, [token, take, failed, load]);

  const done = view?.trip ? (tap.current?.trip === view.trip.id ? tap.current.steps : view.trip.done) : 0;
  const step = useCallback((steps: number) => {
    if (!latest.current?.trip) return;
    tap.current = { trip: latest.current.trip.id, steps };
    setProblem(null); store(); redraw();
    void send();
  }, [send, store]);

  return { view, problem, setProblem, busy, change, done, step, lost, at: at.current, unsent: lost && tap.current !== null };
}
export type Group = ReturnType<typeof useGroup>;
