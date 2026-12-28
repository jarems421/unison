import { useId, useMemo, useState } from "react";
import type { Station } from "./api";
import { lineColour } from "./words";

/** A searchable list of real stations. The value is empty until one is chosen from it. */
export function StationField({ stations, value, onChange, label }: { stations: Station[]; value: string; onChange: (id: string) => void; label: string }) {
  const chosen = stations.find(s => s.id === value);
  const [text, setText] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const list = useId();
  const found = useMemo(() => {
    const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    const q = plain(text ?? "");
    if (!q) return [];
    const score = (s: Station) => Math.min(...[s.name, ...s.also].map(plain).map(n => (n === q ? 0 : n.startsWith(q) ? 1 : (" " + n).includes(" " + q) ? 2 : 9)));
    return stations.map(s => [score(s), s] as const).filter(([n]) => n < 9)
      .sort(([a, s], [b, t]) => a - b || t.lines.length - s.lines.length || s.name.localeCompare(t.name)).slice(0, 7).map(([, s]) => s);
  }, [text, stations]);
  const open = text !== null && text.trim() !== "";
  const pick = (s: Station) => { onChange(s.id); setText(null); };
  return <div className="station">
    <input role="combobox" aria-label={label} aria-expanded={open} aria-controls={list} aria-autocomplete="list" autoComplete="off" spellCheck={false}
      aria-activedescendant={open && found[active] ? `${list}-${active}` : undefined}
      placeholder={label} value={text ?? chosen?.name ?? ""}
      onFocus={e => e.target.select()}
      onChange={e => { setText(e.target.value); setActive(0); if (value) onChange(""); }}
      onBlur={() => { if (found.length === 1 && !value) pick(found[0]); else setText(value ? null : text); }}
      onKeyDown={e => {
        if (!open || !found.length) return;
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setActive((active + (e.key === "ArrowDown" ? 1 : found.length - 1)) % found.length); }
        else if (e.key === "Enter") { e.preventDefault(); pick(found[active]); }
        else if (e.key === "Escape") setText(null);
      }} />
    {open && !value && <ul id={list} role="listbox" aria-label={label}>
      {found.map((s, i) => <li key={s.id} id={`${list}-${i}`} role="option" aria-selected={i === active} onPointerDown={e => { e.preventDefault(); pick(s); }}>
        <span>{s.name}{s.also.length > 0 && <small>{s.also.join(", ")}</small>}</span>
        <span className="dots">{s.lines.slice(0, 6).map(l => <i key={l.line} title={l.line} style={{ background: lineColour(l.line, l.mode) }} />)}</span>
      </li>)}
      {!found.length && <li className="none">No station with that name</li>}
    </ul>}
  </div>;
}
