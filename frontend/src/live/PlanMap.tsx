import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LocateFixed } from "lucide-react";
import type { Places, Station } from "./api";
import { moments, Strand } from "./company";
import { decode } from "./path";
import type { Fix } from "./near";
import { colourOf, lineColour, Names, people } from "./words";

// A quiet base, so that the lines stand out, with its place names as a second layer.
const TILES = ["Base", "Reference"].map(l => `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_${l}/MapServer/tile/{z}/{y}/{x}`);
type Spot = { ids: string[]; at: [number, number]; label: string; strong?: boolean };

const escape = (s: string) => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const faces = (ids: string[], names: Names) => ids.slice(0, 5).map(i =>
  `<span class="who" style="--c:${colourOf(i)}">${escape((names.of[i] ?? i).trim().charAt(0).toUpperCase())}</span>`).join("")
  + (ids.length > 5 ? `<span class="more">+${ids.length - 5}</span>` : "");

/** Vehicles in their line colours: thick where people share, thin where someone is alone. */
export function PlanMap({ all, names, places, ends, here }: {
  all: Strand[]; names: Names; places: Places; ends?: { station: Station; ids: string[]; start: boolean }[]; here?: Fix | null;
}) {
  const box = useRef<HTMLDivElement>(null), refit = useRef(() => {}), button = useRef<HTMLButtonElement>(null), shown = useRef<L.Map>(null);
  useEffect(() => {
    const map = L.map(box.current!, { zoomControl: false, zoomSnap: 0.1, minZoom: 9, maxZoom: 17 }).setView([51.507, -0.118], 11.4);
    shown.current = map;
    map.attributionControl.setPrefix(false);
    for (const url of TILES) L.tileLayer(url, { attribution: "Map © Esri · Routes © OpenStreetMap", detectRetina: true, maxNativeZoom: 16 }).addTo(map);
    const bounds = L.latLngBounds([]);
    const onLine = new Map<string, [number, number]>(); // where the drawn line meets a stop, so its dot sits on the line
    const spot = (id: string): [number, number] | null => {
      const drawn = onLine.get(id);
      if (drawn) return drawn;
      const p = places[id];
      return p?.lat != null && p.lon != null ? [p.lat, p.lon] : null;
    };
    // Each stretch between calls once, with everyone on it.
    type Stretch = { points: [number, number][]; ids: string[]; colour: string; end: number };
    const vehicles = new Map<string, { calls: Map<number, [number, number]>; paths: Map<number, [number, number][]>; riders: Map<number, string[]>; colour: string }>();
    for (const s of all) for (const r of s.rides) {
      const v = vehicles.get(r.vehicle) ?? { calls: new Map(), paths: new Map(), riders: new Map(), colour: lineColour(r.line, r.mode) };
      vehicles.set(r.vehicle, v);
      r.calls.forEach((c, i) => {
        const after = r.calls[i + 1];
        if (c.path && after) {
          const path = decode(c.path);
          v.paths.set(c.seq, path);
          if (!onLine.has(c.stop)) onLine.set(c.stop, path[0]);
          if (!onLine.has(after.stop)) onLine.set(after.stop, path[path.length - 1]);
        }
        const at = spot(c.stop);
        if (at) v.calls.set(c.seq, at);
        if (i < r.calls.length - 1) v.riders.set(c.seq, [...(v.riders.get(c.seq) ?? []), s.id]);
      });
    }
    const stretches: Stretch[] = [];
    for (const v of vehicles.values()) {
      const seqs = [...v.calls.keys()].sort((a, b) => a - b);
      let run: Stretch | null = null;
      seqs.slice(0, -1).forEach((seq, i) => {
        const ids = v.riders.get(seq);
        const points = v.paths.get(seq) ?? [v.calls.get(seq)!, v.calls.get(seqs[i + 1])!];
        if (!ids) { run = null; return; }
        if (run && run.end === seq && run.ids.join() === ids.join()) run.points.push(...points);
        else stretches.push(run = { points: [...points], ids, colour: v.colour, end: 0 });
        run.end = seqs[i + 1];
      });
    }
    const rank = (s: Stretch) => (s.ids.length > 1 ? 2 : s.ids[0] === names.you ? 1 : 0);
    stretches.sort((a, b) => rank(a) - rank(b));
    for (const s of stretches) {
      const weight = [3, 4.5, 8][rank(s)];
      s.points.forEach(p => bounds.extend(p));
      L.polyline(s.points, { color: "#FFFFFF", weight: weight + 4, opacity: 0.95, interactive: false }).addTo(map);
      L.polyline(s.points, { color: s.colour, weight, opacity: rank(s) ? 1 : 0.8, dashArray: rank(s) ? undefined : "4 7", interactive: false }).addTo(map);
    }
    // On foot between one vehicle and the next.
    for (const s of all) s.rides.forEach((r, i) => {
      const a = spot(r.to), b = s.rides[i + 1] && spot(s.rides[i + 1].from);
      if (a && b && !s.partial) L.polyline([a, b], { color: "#6d6675", weight: 3, dashArray: "1 6", interactive: false }).addTo(map);
    });

    const spots: Spot[] = [];
    const put = (at: [number, number] | null, ids: string[], label: string, strong = false) => {
      if (!at) return;
      bounds.extend(at);
      const near = spots.find(p => map.distance(p.at, at) < 250 && Boolean(p.strong) === strong);
      if (near) near.ids = [...new Set([...near.ids, ...ids])];
      else spots.push({ at, ids, label, strong });
    };
    for (const e of ends ?? []) put([e.station.lat, e.station.lon], e.ids, e.station.name);
    for (const s of all) if (!s.partial && s.rides.length) {
      put(spot(s.rides[0].from), [s.id], places[s.rides[0].from]?.name ?? "");
      const last = s.rides[s.rides.length - 1];
      put(spot(last.to), [s.id], places[last.to]?.name ?? "");
    }
    for (const m of moments(all)) {
      const ids = [...m.movers, ...m.others];
      if (ids.length < 2 || !["join", "split", "part"].includes(m.kind)) continue;
      put(spot(m.stop), ids, `${m.kind === "join" ? "Meet" : "Split"} · ${places[m.stop]?.name ?? ""}`, true);
    }
    // "Split · Stockwell" already names the stop: a second label there would only cover the line.
    const labelled = spots.filter(p => p.strong || !spots.some(q => q.strong && q.label.endsWith(p.label) && map.distance(p.at, q.at) < 250));
    const pins: { el: HTMLElement; at: [number, number] }[] = [];
    labelled.sort((a, b) => Number(b.strong) - Number(a.strong) || b.ids.length - a.ids.length);
    for (const p of labelled) {
      const icon = L.divIcon({ className: "pin-wrap", iconSize: [0, 0], html:
        `<div class="pin${p.strong ? " is-moment" : ""}" title="${escape(p.label + ": " + people(p.ids, names))}"><span class="whos">${faces(p.ids, names)}</span><b>${escape(p.label)}</b></div>` });
      const marker = L.marker(p.at, { icon, interactive: false, zIndexOffset: p.strong ? 500 : 0 }).addTo(map);
      pins.push({ el: marker.getElement()!.firstElementChild as HTMLElement, at: p.at });
      L.circleMarker(p.at, { radius: 5, color: "#27232e", weight: 3, fillColor: "#fff", fillOpacity: 1, interactive: false }).addTo(map);
    }
    // The most important labels first. Each takes the place that covers the fewest stops and least line; it never
    // covers another label. The last resort hides a label; the stop itself always stays on the map.
    const settle = () => {
      if (!box.current || !button.current) return; // the page is being taken down
      const frame = box.current.getBoundingClientRect(), pixel = (p: [number, number]) => map.latLngToContainerPoint(p);
      type Box = { x: number; y: number; w: number; h: number };
      const placed: Box[] = [...box.current.parentElement!.querySelectorAll(".refit, .map-key, .leaflet-control-attribution")].map(e => {
        const r = e.getBoundingClientRect();
        return { x: r.left - frame.left, y: r.top - frame.top, w: r.width, h: r.height };
      });
      const holds = (r: Box, p: { x: number; y: number }, by: number) => p.x > r.x - by && p.x < r.x + r.w + by && p.y > r.y - by && p.y < r.y + r.h + by;
      const dots = spots.map(p => pixel(p.at));
      const inked = stretches.flatMap(s => s.points.slice(1).flatMap((q, i) => {
        const a = pixel(s.points[i]), b = pixel(q), n = Math.max(1, Math.ceil(a.distanceTo(b) / 8));
        return Array.from({ length: n }, (_, k) => ({ x: a.x + ((b.x - a.x) * k) / n, y: a.y + ((b.y - a.y) * k) / n }));
      }));
      for (const { el, at } of pins) {
        const c = pixel(at);
        let best = "is-gone", least = Infinity, where: Box | null = null;
        for (const short of ["", "is-short"]) {
          el.className = el.className.replace(/ is-(short|below|right|left|gone)/g, "") + (short && " " + short);
          const w = el.offsetWidth, h = el.offsetHeight;
          const options: [string, Box][] = [["", { x: c.x - w / 2, y: c.y - 11 - h, w, h }], ["is-below", { x: c.x - w / 2, y: c.y + 11, w, h }],
            ["is-right", { x: c.x + 13, y: c.y - h / 2, w, h }], ["is-left", { x: c.x - 13 - w, y: c.y - h / 2, w, h }]];
          options.forEach(([side, r], i) => {
            if (r.x < 4 || r.y < 4 || r.x + r.w > frame.width - 4 || r.y + r.h > frame.height - 18) return;
            if (placed.some(q => r.x < q.x + q.w + 3 && q.x < r.x + r.w + 3 && r.y < q.y + q.h + 3 && q.y < r.y + r.h + 3)) return;
            const cost = i * 0.5 + (short ? 12 : 0) + 15 * dots.filter(d => holds(r, d, 5)).length + inked.filter(d => holds(r, d, 2)).length;
            if (cost < least) { least = cost; best = `${short} ${side}`; where = r; }
          });
        }
        el.className = el.className.replace(/ is-(short|below|right|left|gone)/g, "") + " " + best;
        if (where) placed.push(where);
      }
    };
    map.on("zoomend", settle);
    refit.current = () => {
      map.invalidateSize({ animate: false });
      const { x, y } = map.getSize();
      if (bounds.isValid()) map.fitBounds(bounds, { paddingTopLeft: [Math.min(90, x / 6), Math.min(80, y / 4)], paddingBottomRight: [Math.min(100, x / 5), Math.min(70, y / 5)], maxZoom: 14, animate: false });
      settle();
    };
    const watch = new ResizeObserver(() => refit.current());
    watch.observe(box.current!);
    return () => { watch.disconnect(); map.remove(); };
  }, [all, names, places, ends]);
  // The map never moves to this phone's location: the tiles it would fetch would tell the map company where that is.
  useEffect(() => {
    if (!here || !shown.current) return;
    const dot = L.circleMarker([here.lat, here.lon], { radius: 8, color: "#fff", weight: 3, fillColor: "#1a73e8", fillOpacity: 1, interactive: false }).addTo(shown.current);
    return () => { dot.remove(); };
  }, [here, all, names, places, ends]);
  return <>
    <div className="lf-map-root" ref={box} role="img" aria-label="Map of the group’s journey" />
    <button ref={button} className="refit" aria-label="Fit the journey to the map" onClick={() => refit.current()}><LocateFixed size={18} /></button>
    {all.length > 0 && <div className="map-key"><span>Together</span><span>Alone</span></div>}
  </>;
}
