"""Small counterexamples on a54a64e. Prints actual behaviour, no fixes."""
from test_verification_findings import graph, req
from dataclasses import replace
from itertools import permutations
from unison import recommendations as rank
from unison.models import (AccessStop, CompanionConstraint, FareEstimate, IndividualJourney,
                           OnboardState, InSeatLink, TransferEdge, decision_fare)
from unison.routing import collective as c
from unison.routing.individual import CompiledTimetableIndex as Index
from unison.validation import replay_plan

def trip(name, route, *times):
    return name, tuple((s,x,x) for s,x in zip(route,times))

def show(name,g,rs,cs=(),**kw):
    res=c.plan_collective_journey(Index.build(g),rs,cs,**kw)
    print(name,res.status,len(res.frontier),[j.arrival_sec for j in res.baselines.values()])
    if res.frontier:
        p=res.frontier[0]
        compare=lambda q:replay_plan(g,{r.traveller_id:r for r in rs},q,cs).ok
        print(' ',[e for e in p.events],p.longest_continuous_shared_sec,compare(p))
        bad=replace(p.comparison['a'],alone_moving_sec=999999,baseline_tie_fares=(999999,),fare_basis='invented')
        print(' changed comparison accepted',compare(replace(p,comparison={**p.comparison,'a':bad})))
        if p.events:
            print(' changed event vehicle accepted',compare(replace(p,events=(replace(p.events[0],physical_run_id='fake'),)+p.events[1:])))
    return res

if __name__=='__main__':
    m={k:((0,),(0,),int(k!='A'),0,0,0,(f,),False,0,0,s) for k,f,s in [('A',100,'z'),('B',200,'a'),('C',None,'b')]}
    print('pairwise',[i for i in m if not any(rank._plan_dominates(j,m[i]) for j in m.values())])
    for order in permutations(m):
        print(''.join(order),sorted(order[i] for i in rank._non_dominated([m[k] for k in order])))
    for prices in [(1,999),(999,1)]:
        rows=[IndividualJourney('a',0,0,t,(),FareEstimate(x,'rule_estimated','test')) for t,x in zip([100,120],prices)]
        sol,_=c._combine_layers_dp([(('a',),[(j,) for j in rows])],{'a':rows[0]},'balanced')
        print('proxy',prices,[decision_fare(j.fare) for j in rows],sol['a'].arrival_sec)
    g=graph('OXD',trip('t','OXD',100,300,500))
    both=(req('a','O','D'),req('b','O','D'))
    show('third joins',g,both+(req('c','X','D'),))
    show('future',g,tuple(replace(r,origins=(),onboard=OnboardState('t',3)) for r in both))
    show('unknown mode',g,(both[0],req('b','O','X')),(CompanionConstraint(('a','b'),'misspelled','a'),))
    show('escort',g,(both[0],replace(req('b','O','X'),destinations=(AccessStop('X',600),))),
         (CompanionConstraint(('a','b'),'escort_to_destination','b'),))
    h=graph('OXD',trip('t','OX',100,500),trip('u','XD',510,900))
    h.add_in_seat_link(InSeatLink('t',2,'u',1))
    show('linked',h,(both[0],req('b','O','X')))
    for x,y in [('z','a'),('a','z')]:
        h=graph('OXYD',trip(x,'OX',100,100),trip(y,'XY',100,100),trip('s','YD',100,600))
        for st in 'XY':
            h.add_transfer(TransferEdge(st,st,0,0,'feed_transfer_rule','published'))
        show('zero '+x,h,both)
