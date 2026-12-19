"""Inspect equal-clock dependencies and G21 profile on E4 inputs."""
from trace import (runner,c,e,CompiledTimetableIndex,load_or_build_base_graph,apply_transfer_policy,
                   CALIBRATED_POLICY,boardable_grid)
import collections,json,sys
g=load_or_build_base_graph(verbose=False)
apply_transfer_policy(g,CALIBRATED_POLICY)
idx=CompiledTimetableIndex.build(g)
ct=e.compact(idx)
zero=collections.defaultdict(list)
for p,d in enumerate(ct.dep):
    if d==ct.arr[p]:zero[ct.frm[p],d].append(p)
bad=collections.Counter()
for ps in zero.values():
    for p in ps:
        v,a=ct.to[p],ct.arr[p]
        t,i=ct.trip[p],ct.call[p]
        if i+1<len(ct.trip_conn_pos[t]) and ct.trip_conn_pos[t][i+1]<p:bad['stay']+=1
        for u,j in ct.links.get((t,i+1),()):
            if j<len(ct.trip_conn_pos[u]) and ct.trip_conn_pos[u][j]<p:bad['link']+=1
        if ct.drop[p]:
            for w,m,_ in ct.out_edges[v]:
                if m==0:
                    for q in zero.get((w,a),()):
                        if ct.pick[q] and q<=p:bad['transfer']+=1
print('zero',sum(map(len,zero.values())),'reverse dependencies',bad)
print('edges',collections.Counter((x.provenance,x.certainty) for es in g.transfers_from.values() for x in es))
print('exceptions',str(g.ingestion_exceptions)[:600])
sc=next(x for x in json.loads(runner['REGISTRY'].read_text())['groups'] if x['id']=='G21')
rs,cs=runner['g12'].travellers(g,CALIBRATED_POLICY,boardable_grid(g),sc)
r=rs[0]
d={s.stop_id:s.walk_seconds for s in r.destinations}
b=e.traveller_bounds(idx,r.traveller_id,c._start_states(idx,r)[0],d,r.ready_time_sec,r.max_detour_sec)
for k in ['VJ_1-JUB-_-y05-190200-153-T6','VJ_25-DLR-_-y05-266-560-T0','W40274_20261214_20270514']:
    ti=ct.trip_idx[k]
    print(k,'earliest board',g.trips[k].calls[b.reach.boarded_call[ti]].seq)
    for j,a in enumerate(g.trips[k].calls):
        if j>b.reach.boarded_call[ti] and a.dropoff_allowed:
            f=b.profile.after_alighting(ct.stop_idx[a.stop_id],a.arrival_sec)
            if f<=b.deadline:print(a.seq,g.stop_label(a.stop_id),a.arrival_sec,f)
print('forward/backward list slots',sum(sys.getsizeof(a) for a in (idx.connections_fwd,idx.connections_bwd)))
print('connection shallow bytes',sys.getsizeof(idx.connections_fwd[0]))
