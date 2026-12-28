import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { ArrowDownUp, ArrowRight, Check, Copy, MapPin, Pencil, Plus, X } from "lucide-react";
import { demoMap } from "../data/demoMap";
import { ARCGIS_TOPO_URL, ATTRIBUTION } from "./LondonLeafletMap";

const {stations} = demoMap("s1-balanced");
const stops = Object.keys(stations).sort();
type Traveller = {name:string; from:string; to:string};
export type GroupTrip = {people: Traveller[]; time: string};
const blank = (from = "") => ({name:"", from, to:""});

export function GroupEditor({initial, replacing, onPreview}: {
  initial: GroupTrip | null; replacing: boolean; onPreview:(trip:GroupTrip)=>void;
}) {
  const [people,setPeople] = useState(initial?.people ?? [blank(),blank()]);
  const [time,setTime] = useState(initial?.time ?? "19:30");
  const lastName = useRef<HTMLInputElement>(null);
  function update(index:number, patch:Partial<Traveller>) {
    setPeople(rows => rows.map((row,i) => i === index ? {...row,...patch} : row));
  }
  return <form className="group-editor" onSubmit={e=>{
    e.preventDefault();
    onPreview({people:people.map((p,i)=>({...p,name:p.name.trim() || (i ? "Friend "+i : "You")})),time});
  }}>
    <div className="editor-body">
      <p>Choose London stops for 2–12 people. Preview the group on a map and copy the plan. Times and fares are only available in demos.</p>
      <label className="depart">Leave at <input aria-label="Leave at" type="time" required value={time} onChange={e=>setTime(e.target.value)}/></label>
      {people.map((person,i) => <fieldset key={i}>
        <legend>Traveller {i+1}</legend>
        <div className="name-row">
          <span className="face" data-id={["A","B","P","L"][i%4]}>{i+1}</span>
          <input aria-label={"Traveller "+(i+1)+" name"} ref={i===people.length-1 ? lastName : undefined}
            autoComplete="off" maxLength={24} placeholder={i ? "Friend "+i : "You"} value={person.name}
            onChange={e=>update(i,{name:e.target.value})}/>
          {i>0 && people.length>2 && <button className="round" type="button" aria-label={"Remove traveller "+(i+1)}
            onClick={()=>setPeople(people.filter((_,n)=>n!==i))}><X size={17}/></button>}
        </div>
        <div className="stop-pair">
          {(["from","to"] as const).map(key=><label key={key}>{key==="from"?"From":"To"}
            <select required value={person[key]} onChange={e=>update(i,{[key]:e.target.value})}>
              <option value="">Select stop</option>
              {stops.map(stop=><option key={stop} disabled={stop===person[key==="from"?"to":"from"]}>{stop}</option>)}
            </select>
          </label>)}
          <button className="round" type="button" aria-label={"Swap stops for traveller "+(i+1)}
            onClick={()=>update(i,{from:person.to,to:person.from})}><ArrowDownUp size={17}/></button>
        </div>
      </fieldset>)}
      {people.length<12 && <button type="button" className="add-person" onClick={()=>{
        setPeople([...people,blank(people[0].from)]);
        requestAnimationFrame(()=>lastName.current?.focus());
      }}><Plus size={17}/>Add traveller</button>}
    </div>
    <div className="editor-submit">{replacing && <small>This preview will replace your current draft.</small>}
      <button className="ua-btn-start">{replacing ? "Replace draft" : "Preview trip"}<ArrowRight size={18}/></button>
    </div>
  </form>
}

function StopMap({people}:{people:Traveller[]}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const map = L.map(ref.current!, {zoomControl:false, zoomSnap:0.1, maxZoom:18});
    map.attributionControl.setPrefix(false);
    L.tileLayer(ARCGIS_TOPO_URL,{attribution:ATTRIBUTION}).addTo(map);
    const bounds = L.latLngBounds([]);
    const unique = new Set(people.flatMap(p=>[p.from,p.to]));
    unique.forEach(stop=>{
      const [lng,lat] = stations[stop];
      const position = L.latLng(lat,lng);
      bounds.extend(position);
      const start = people.some(p=>p.from===stop);
      const finish = people.some(p=>p.to===stop);
      const marker = L.circleMarker(position,{radius:9,color:"white",weight:3,fillOpacity:1,
        fillColor:start && finish ? "#523996" : start ? "#f87550" : "#7965da"}).addTo(map);
      const below = unique.size === 3 && lat === Math.min(...Array.from(unique, name=>stations[name][1]));
      marker.bindTooltip(stop,{permanent:unique.size<=3,direction:below ? "bottom" : "top",offset:[0,below ? 9 : -9],className:"draft-label"});
    });
    const resize = new ResizeObserver(()=>{
      map.invalidateSize({animate:false});
      map.fitBounds(bounds,{padding:[Math.min(90,map.getSize().x/4),60],maxZoom:15,animate:false});
    });
    resize.observe(ref.current!);
    return ()=>{resize.disconnect();map.remove();};
  },[people]);
  return <div className="lf-map-root" aria-label="Group stops" ref={ref}/>;
}

export function GroupPreview({trip,edit,examples}:{trip:GroupTrip;edit:()=>void;examples:()=>void}) {
  const [copy,setCopy] = useState<"idle"|"done"|"manual">("idle");
  const {people,time}=trip;
  const summary = ["Unison · Trip draft · Leave at "+time+" London time",
    ...people.map(p=>p.name+" · "+p.from+" → "+p.to)].join("\n");
  const together = people.every(p=>p.from===people[0].from);
  const meeting = people.every(p=>p.to===people[0].to);
  return <div className="ua-shell">
    <div className="ua-map-stage stage-plan"><StopMap people={people}/></div>
    <section className="ua-sheet">
      <div className="ua-sheet-scroll">
        <div className="route-tools"><strong>Trip draft<small>{people.length} travellers · Leave at {time}</small></strong>
          <button onClick={edit}><Pencil size={16}/>Edit trip</button></div>
        <div className="trip-title"><h1>{together ? "Leave together" : meeting ? "Meet up" : "Group journey"}</h1></div>
        <div className="stop-key"><span>Starting stops</span><span>Destinations</span></div>
        <div className="draft-people">{people.map((person,i)=><div key={i}>
          <span className="face" data-id={["A","B","P","L"][i%4]}>{i+1}</span>
          <div><b>{person.name}</b><p>{person.from} → {person.to}</p></div>
        </div>)}</div>
        <div className="bus-note"><MapPin size={16}/> This draft shows stops only. Open a London demo to try routes, fares and navigation.</div>
        {copy==="manual" && <textarea readOnly aria-label="Trip summary" value={summary} onFocus={e=>e.target.select()}/>}
      </div>
      <div className="ua-sticky-footer"><button className="ua-btn-details" onClick={examples}>Trips</button>
        <button className="ua-btn-start" onClick={async()=>{
          try {await navigator.clipboard.writeText(summary);setCopy("done");}
          catch {setCopy("manual");}
        }}>{copy==="done"?<><Check size={18}/>Copied</>:<><Copy size={18}/>Copy plan</>}</button>
      </div>
    </section>
  </div>
}
