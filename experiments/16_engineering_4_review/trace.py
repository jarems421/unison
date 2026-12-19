"""Review-only in-memory taps on the pinned planner. No production or registry edits."""
from pathlib import Path
import json, gc, sys, runpy, time, inspect, ctypes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
runner = runpy.run_path(str(ROOT/'experiments/14_performance/run.py'))
from unison.routing import collective as c, exact as e
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.ingestion.snapshot import load_or_build_base_graph
from unison.ingestion.london import apply_transfer_policy, CALIBRATED_POLICY, boardable_grid
from unison.models import RideLeg, decision_fare
from unison.validation import replay_journey, replay_plan

def mem():
    k = ctypes.windll.kernel32
    buf = (ctypes.c_uint64 * 12)()
    buf[0] = ctypes.sizeof(buf)
    k.GetCurrentProcess.restype = ctypes.c_void_p
    assert k.K32GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(buf), ctypes.sizeof(buf))
    return [round(buf[i]/2**20,1) for i in (2,1,9)]  # resident, peak resident, private
stamps = []
def stamp(label):
    stamps.append([label,round(time.perf_counter()-start,3),*mem()])
    print(stamps[-1],flush=True)

def rides(j):
    return [f"{s.trip_id}:{s.from_seq}-{s.to_seq}" for s in j.steps if isinstance(s,RideLeg)]

def item(j):
    return [rides(j),j.arrival_sec,j.leave_origin_sec,decision_fare(j.fare),j.fare.amount_pence if j.fare else None,
            c.revisits_station(graph,j)]

def plan(p):
    return [p.accompanied_person_moving_sec,[p.delay_vs_earliest_sec(t) for t in sorted(p.journeys)],
            {t:rides(j) for t,j in sorted(p.journeys.items())}]

def peer(menus, loc):
    # Offer common-origin peers the prefix through any feasible intermediate call,
    # then their own earliest onward journey. Only solo arrival ties, never a new weight.
    all_j = [(t,j) for t in menus for j in menus[t]]
    for t, options in menus.items():
        r = loc['req_by_id'][t]
        b = loc['bounds'][t]
        dest = {d.stop_id:d.walk_seconds for d in r.destinations}
        seen = {e.ride_key(j) for j in options}
        suffix = {}
        for u,j in all_j:
            if u==t or r.onboard or r.origins!=loc['req_by_id'][u].origins or j.ready_time_sec!=r.ready_time_sec:
                continue
            for i,s in enumerate(j.steps):
                if not isinstance(s,RideLeg):
                    continue
                tr=graph.trips[s.trip_id]
                a=next(k for k,p in enumerate(tr.calls) if p.seq==s.from_seq)
                for k,p in enumerate(tr.calls):
                    if not s.from_seq<p.seq<=s.to_seq or not p.dropoff_allowed or p.arrival_sec>b.earliest_arrival:
                        continue
                    key=p.stop_id,p.arrival_sec
                    if key not in suffix:
                        suffix[key]=e.forward_earliest(index,t,[e.Alighted(*key)],dest,p.arrival_sec,
                            ready_time_sec=r.ready_time_sec,positions=b.viable_sorted,cutoff_sec=b.earliest_arrival).journey
                    tail=suffix[key]
                    if not tail or tail.arrival_sec!=b.earliest_arrival:
                        continue
                    path=j.steps[:i]+(build_ride_leg(graph,tr,a,k,s.in_seat_from_previous),)+tail.steps
                    x=e.finalise_journey(t,r.ready_time_sec,tail.arrival_sec,path)
                    if e.ride_key(x) in seen or c.revisits_station(graph,x):
                        continue
                    if replay_journey(graph,r,x,b.deadline).ok:
                        seen.add(e.ride_key(x))
                        options.append(c._priced(graph,x,r))

def tap(stage,L):
    t=L.get("tid")
    if stage=="raw":
        rec['raw'][t] = {k:[item(j) for j in L[k]] for k in ("base_candidates","guided_candidates","anchored_candidates")}
        rec["anchors"][t]=L["candidate_shared_runs_by_traveller"][t]
    elif stage=="menus":
        m=L["menus"]
        if mode in ("peer","safe"):
            peer(m,L)
        if mode.startswith("add"):
            for who in mode[3:]:
                if e.ride_key(old[who]) not in {e.ride_key(j) for j in m[who]}:
                    m[who].append(old[who])
        if mode in ("clean","safe"):
            for who in m:
                if not c.revisits_station(graph,L["baselines"][who]):
                    m[who]=[j for j in m[who] if not c.revisits_station(graph,j)]
        rec["menus"]={k:[item(j) for j in v] for k,v in m.items()}
        rec["baseline"]={k:item(j) for k,j in L["baselines"].items()}
        stamp(mode+" menus")
    elif stage=="pre":
        if mode=="witness":
            L["candidate_plans"].append(c._plan(graph,old,L["baselines"],"menu"))
        rec["before_filter"]=[plan(p) for p in L["candidate_plans"]]
    elif stage=="dp":
        rec["dp"][L["objective"]]=[L["truncated"],plan(c._plan(graph,L["sol"],L["baselines"],"trace"))] if L["sol"] else None
    elif stage=="export" and L["objective"]=="balanced" and mode=="runs":
        with (folder/(gid+".in")).open("w") as out:
            print(len(L["all_rows"]),len(L["dur_u"]),c.DP_BEAM,file=out)
            for d,last in zip(L["dur_u"],L["last_layer"]):
                print(d,last,file=out)
            for rows in L["all_rows"]:
                print(len(rows),file=out)
                for oi,sig,local,delay,fare in rows:
                    print(oi,local,delay,fare,len(sig),*(v for pair in sig for v in pair),file=out)
        rec["kernel_start"]=time.perf_counter()
    elif stage=="done" and L["objective"]=="balanced" and mode=="runs":
        rec["kernel"]=[time.perf_counter()-rec.pop("kernel_start"),L["_"],L["choices"]]
    elif stage=="valid":
        rec["valid"]=[plan(p) for p in L["valid"]]
    elif stage=="layer":
        rec.setdefault("layers",[]).append([L["objective"],L["li"],len(L["states"]),len(L["rows"]),len(L["nxt"])])
        if L['objective']=='balanced':
            stamp('layer '+str(L['li']))

def instrument():
    # Compile only isolated copies of two functions. Hooks retain records, and
    # experimental modes extend only the ephemeral menu before combination.
    ns={**vars(c),"tap":tap}
    for fn,hooks in [(c._combine_layers_dp,[("        if len(nxt) > DP_BEAM:",'layer'),("    truncated = False","export"),("    out: dict[str, IndividualJourney]","done")]),
                     (c._plan_collective_journey,[("            merged: dict[tuple, IndividualJourney]",'raw'),
                      ("        menu_product = 1",'menus'),("                    truncated_any |= truncated",'dp'),
                      ("    backtracking_base =",'pre'),('    diagnostics["replay_checked"]','valid')])]:
        if fn is c._combine_layers_dp and "--src" in sys.argv:
            continue
        code=inspect.getsource(fn)
        for marker,stage in hooks:
            assert code.count(marker)==1,marker
            code=code.replace(marker,' '*(len(marker)-len(marker.lstrip()))+'tap("'+stage+'",locals())\n'+marker)
        exec("from __future__ import annotations\n"+code,ns)
    c._plan_collective_journey=ns['_plan_collective_journey']

if __name__=='__main__':
    start=time.perf_counter()
    stamp("start")
    graph=load_or_build_base_graph(verbose=False)
    stamp("base")
    apply_transfer_policy(graph,CALIBRATED_POLICY)
    grid=boardable_grid(graph)
    stamp("wired")
    index=CompiledTimetableIndex.build(graph)
    stamp("indexed")
    gc.collect()
    gc.freeze()
    instrument()
    reg=json.loads(runner["REGISTRY"].read_text())
    folder=ROOT/"data/cache/review16"
    folder.mkdir(parents=True,exist_ok=True)
    for arg in sys.argv[1:sys.argv.index("--src") if "--src" in sys.argv else None]:
        gid,*modes=arg.split(":")
        sc=next(g for g in reg["groups"] if g["id"]==gid)
        trav,locks=runner["g12"].travellers(graph,CALIBRATED_POLICY,grid,sc)
        for mode in modes or (["auto","runs","addA","addC","addAC","peer","clean","safe","witness"] if gid=="G21" else ["runs"]):
            rec=dict(group=gid,mode=mode,raw={},anchors={},dp={},graph=graph.graph_version)
            res=c.plan_collective_journey(index,trav,locks,menu_search="auto" if mode in ("auto","baseline") else "runs",budget_sec=180)
            stamp(gid+" "+mode+" end")
            rec.update(status=res.status,stamps=stamps,diag=res.search_diagnostics,
                       frontier=[plan(p) for p in res.frontier],
                       cats={k:plan(p) for k,p in res.recommended_by_category.items()})
            if mode=="auto" and 'Balanced' in res.recommended_by_category:
                old=res.recommended_by_category["Balanced"].journeys
            for p in res.recommended_by_category.values():
                assert replay_plan(graph,{r.traveller_id:r for r in trav},p,locks,
                    {r.traveller_id:res.baselines[r.traveller_id].arrival_sec+r.max_detour_sec for r in trav}).ok
            print(mode,rec['status'],rec['cats'].get('Balanced',[])[:2],flush=True)
            (folder/(gid+'_'+mode+'.json')).write_text(json.dumps(rec),encoding='utf8')
