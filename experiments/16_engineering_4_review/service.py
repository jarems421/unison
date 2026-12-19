"""Windows x64 process-cold then warmed snapshot, no production instrumentation."""
import gc,json,time,sys,threading,concurrent.futures as pool
from trace import (mem,runner,c,e,CompiledTimetableIndex,load_or_build_base_graph,apply_transfer_policy,
                   CALIBRATED_POLICY,boardable_grid,plan,replay_plan)
start=time.perf_counter()
def log(tag,*stuff):
    print(tag,round(time.perf_counter()-start,3),mem(),*stuff,flush=True)
log('imports')
g=load_or_build_base_graph(verbose=False)
log('base')
apply_transfer_policy(g,CALIBRATED_POLICY)
grid=boardable_grid(g)
log('policy/grid')
index=CompiledTimetableIndex.build(g)
log('indexed')
ct=e.compact(index)
log('compact',len(ct.dep),len(g.trips),len(g.stops))
for name in e.FARE_CLASSES:e.fare_class_mask(index,name)
log('masks')
print('zero connections',sum(a==d for a,d in zip(ct.arr,ct.dep)),
      'compact shallow buffers',sum(map(sys.getsizeof,vars(ct).values()))/2**20 if hasattr(ct,'__dict__') else 'slots')
gc.collect()
gc.freeze()
log('freeze')
scenarios=json.loads(runner['REGISTRY'].read_text())['groups']
reqs={x['id']:runner['g12'].travellers(g,CALIBRATED_POLICY,grid,x) for x in scenarios if x['id'] in ('G02','G17','G20')}
def query(gid,limit=None,gate=None):
    trav,cs=reqs[gid]
    if gate:gate.wait()
    t=time.perf_counter()
    r=c.plan_collective_journey(index,trav,cs,budget_sec=limit)
    duration=time.perf_counter()-t
    print(gid,round(duration,4),r.status,r.search_diagnostics.get('stopped_in_stage'),len(r.frontier),mem(),flush=True)
    for p in r.recommended_by_category.values():
        assert replay_plan(g,{a.traveller_id:a for a in trav},p,cs,
                           {a.traveller_id:r.baselines[a.traveller_id].arrival_sec+a.max_detour_sec for a in trav}).ok
    return r.status,{k:plan(p) for k,p in r.recommended_by_category.items()}
for gid in ['G02','G17','G20']:
    ref=query(gid)
    query(gid,.001)
    t=time.perf_counter(),time.process_time()
    for _ in range(2): assert query(gid)==ref
    log('serial x2',round(time.perf_counter()-t[0],3),time.process_time()-t[1])
    gate=threading.Barrier(2)
    t=time.perf_counter(),time.process_time()
    with pool.ThreadPoolExecutor(2) as ex:
        futures=[ex.submit(query,gid,None,gate) for _ in range(2)]
        assert all(f.result()==ref for f in futures)
    log('threads x2',round(time.perf_counter()-t[0],3),time.process_time()-t[1])
    gc.collect()
    log('collected')
