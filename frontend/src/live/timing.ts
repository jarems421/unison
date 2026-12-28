/** Timing your own changes, only if you ask to: from "I’m off" to "I’m there". The phone works out the seconds. */
import type { Action } from "./api";

const KEY = "unison-timing", LEFT = "unison-left";
const get = (store: "localStorage" | "sessionStorage", key: string) => { try { return window[store].getItem(key); } catch { return null; } };
export const timingOn = () => get("localStorage", KEY) === "on";
export function setTiming(on: boolean) { try { if (on) localStorage.setItem(KEY, "on"); else { localStorage.removeItem(KEY); sessionStorage.removeItem(LEFT); } } catch { /* Not kept */ } }

/** The steps that can be timed: a change straight after getting off. */
export const isChange = (steps: Action[], i: number) => i > 0 && ["change", "walk"].includes(steps[i]?.action) && steps[i - 1].action === "get_off";

/** Seconds a change took when this tap ends one that was started, otherwise null. `i` is the step just finished. */
export function tapped(steps: Action[], trip: string, i: number, now: number): number | null {
  const started = get("sessionStorage", LEFT)?.split("|");
  try { if (isChange(steps, i + 1)) sessionStorage.setItem(LEFT, `${trip}|${i + 1}|${now}`); else sessionStorage.removeItem(LEFT); } catch { /* Not timed */ }
  return started && started[0] === trip && Number(started[1]) === i ? Math.round((now - Number(started[2])) / 1000) : null;
}
