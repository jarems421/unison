"""Adapter for events.py. Fixture times are seconds, stops are distinct hubs."""
from events import solve
from contracts import graph,req,trip,Index,c,replace,OnboardState,AccessStop,InSeatLink,TransferEdge,CompanionConstraint
from unison.routing.split_tree import _Future
from unison.routing.exact import compact

def check(name,runs,persons,edges='',locks=(),links=None,no_pick=(),no_drop=()):
    raw={r:list(zip(v[0],v[1:])) for r,v in runs.items()}
    people=[(s[0],s[1],*([0,None,0] if len(s)==2 else s[2:])) for s in persons]
    rules={(s,s):0 for s in edges}
    links=links or {}
    best,plans,front=solve(raw,people,rules,links,locks,no_pick=no_pick,no_drop=no_drop)
    stops=set(''.join(v[0] for v in runs.values()))
    g=graph(sorted(stops),*(trip(k,*v) for k,v in runs.items()))
    for s in stops:
        if s not in edges:g.prohibited_transfers.add((s,s))
        else:g.add_transfer(TransferEdge(s,s,0,0,'feed_transfer_rule','published'))
    for (r,i),targets in links.items():
        for u,j in targets:g.add_in_seat_link(InSeatLink(r,i+1,u,j+1))
    for r in g.trips:
        g.trips[r]=replace(g.trips[r],calls=tuple(replace(v,pickup_allowed=(r,i) not in no_pick,
            dropoff_allowed=(r,i) not in no_drop) for i,v in enumerate(g.trips[r].calls)))
    rs=tuple(replace(req(str(i),o,d,t),destinations=(AccessStop(d,w),),
            onboard=OnboardState(on[0],on[1]+2) if on else None) for i,(o,d,t,on,w) in enumerate(people))
    cs=tuple(CompanionConstraint(tuple(map(str,ids)),*(
        ('shared_segment',None,n) if target is None else ('escort_to_destination',str(target),n))) for ids,n,target in locks)
    idx=Index.build(g)
    res=c.plan_collective_journey(idx,rs,cs)
    got=set()
    invalid=0
    for p in res.frontier:
        js=[p.journeys[r.traveller_id] for r in rs]
        ts=tuple(j.arrival_sec for j in js)
        movements=tuple(tuple((a.trip_id,a.from_seq-1) for a in j.ride_atoms) for j in js)
        v=(*ts,-p.accompanied_person_moving_sec)
        if plans.get((ts,movements))!=v: invalid+=1
        got.add(v)
    print(name,res.status,'feasible',len(plans),'matched',len(front&got),'/',len(front),'invalid',invalid,'missing',sorted(front-got)[:3])
    if name.startswith('zero'):
        ct=compact(idx)
        bits=[1<<i for i in range(len(ct.stop_ids))]
        fut=_Future(ct,set(range(len(ct.dep))),bits)
        print('  D in O future',bool(fut.reach_stop(ct.stop_idx['O'],0)&bits[ct.stop_idx['D']]))
    if name=='escort':
        print('  delivery feasible',len(solve(raw,people,rules,links,locks,delivery=True)[1]))

if __name__=='__main__':
    lock=(((0,1),120,None),)
    check('stagger',{'t':('OXYD',100,200,600,900)},['OD',('X','Y',199,None,0)],locks=lock)
    check('mixed',{'s':('AX',0,90),'t':('BXYD',50,100,500,900),'u':('YE',510,830)},['AD','BE'],'XY',lock)
    check('cascade',{'t':('OABC',0,350,700,1100),'u':('AD',360,820)},['OD','OB','OC','OC'],'A')
    check('through',{'t':('OX',100,500),'u':('XD',510,900)},['OD','OX'],links={('t',1):[('u',0)]},no_pick={('u',0)})
    check('aboard',{'t':('OXY',0,400,800)},[('O','Y',200,('t',0),0),('X','Y',240,None,0)],locks=lock)
    check('blocked',{'t':('OX',100,500),'u':('XD',510,900)},['OD','XD'])
    check('escort',{'t':('OXD',100,300,500)},['OD',('O','X',0,None,600)],locks=(((0,1),120,1),))
    check('join',{'t':('OXD',100,300,500)},['OD','OD','XD'])
    check('loop',{'t':('OXOD',100,300,500,700),'s':('OD',50,600)},['OD','OD'])
    check('paired exits',{'t':('POXY',50,100,500,600),'b':('YX',610,700),
          'w':('XD',800,900)},['OD','PY'],'XY')
    check('rejoin',{'t':('OX',100,500),'u':('XY',550,850),'v':('XY',520,900),
          'w':('YD',910,1300)},['OD','OD','XY'],'XY',lock)
    for n in (4,18,24):
        check('diversity '+str(n),{'r'+str(i):('POD',50,100,500+20*i)
              for i in range(n)},['OD','PD'])
    for r,s in [('z','a'),('a','z')]:
        check('zero '+r,{r:('OX',100,100),s:('XY',100,100),'u':('YD',100,600)},['OD','OD'],'XY',lock)
        check('proof '+r,{r:('OX',100,100),s:('XY',100,100),'u':('YD',100,600),'v':('OD',200,700)},['OD','YD'],'XY',lock)
