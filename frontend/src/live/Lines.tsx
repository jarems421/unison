import { AlertTriangle, ChevronDown } from "lucide-react";
import type { LineStatus } from "./api";
import { ago } from "./words";

/** TfL's word on the lines you use. It informs; it never changes the plan or claims which train is late. */
export function Lines({ status }: { status: LineStatus | null | undefined }) {
  if (!status?.notices.length) return null;
  return <div className="lines">
    {status.notices.map((n, i) => <details key={i} className={n.closed_on_route ? "is-closed" : ""}>
      <summary><AlertTriangle size={16} /><b>{n.closed_on_route ? `TfL lists the ${name(n.line)} as closed on part of this route` : `${cap(name(n.line))}: ${n.status.toLowerCase()}`}</b><ChevronDown size={16} /></summary>
      <p>{n.reason || "TfL gives no more detail."}</p></details>)}
  </div>;
}
/** What was checked, how long ago, and what nobody checked: no warning is not the same as no problem. */
export function checked(status: LineStatus | null | undefined): string {
  if (!status) return "Nobody checked for closures or delays.";
  const lines = status.live_checked_sec !== null ? `TfL line status checked ${ago(status.live_checked_sec)}.`
    : status.planned_checked_sec !== null ? "Checked against TfL’s planned closures, not live delays."
      : "We couldn’t check for closures or delays.";
  return lines + (status.not_checked.length ? ` Not checked: ${status.not_checked.join(", ")}.` : "");
}
const name = (line: string) => (["DLR", "Tram"].includes(line) || line.endsWith("line") ? line : line + " line");
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
