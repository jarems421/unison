"""Tiny finite event oracle. No planner imports. Calls (stop,time), dwell zero.
One origin/destination per person. Explicit inter-trip rules only, closed world.
No access walks. Simple movement paths. See validation protocol for scope."""
from itertools import product
from collections import Counter

def paths(trips, rules, links, person, no_pick=(), no_drop=(), simple=True):
    origin,dest,ready,on,egress=person
    answers=set()
    def ride(run,i,path,visited):
        calls=trips[run]
        if i+1>=len(calls) or (run,i) in path:return
        u,d=calls[i]
        v,a=calls[i+1]
        assert a>=d
        if simple and v!=u and v in visited:return
        path=path+((run,i),)
        visited=visited|{v}
        ride(run,i+1,path,visited)
        for r,j in links.get((run,i+1),()):
            assert trips[r][j][0]==v and trips[r][j][1]>=a
            ride(r,j,path,visited)
        if (run,i+1) in no_drop:return
        if v==dest:answers.add((a+egress,path))
        for (s,w),m in rules.items():
            if s==v and (not simple or w==s or w not in visited):
                board(w,a+m,path,visited|{w})
    def board(s,t,path,visited):
        for run,calls in trips.items():
            for i,(stop,d) in enumerate(calls[:-1]):
                if stop==s and d>=t and (run,i) not in no_pick:
                    ride(run,i,path,visited)
    if on:
        run,i=on
        assert trips[run][i][1]<=ready<=trips[run][i+1][1]
        ride(run,i,(),{trips[run][i][0]})
    else:
        board(origin,ready,(),{origin})
    return answers

def solve(trips,people,rules,links,locks,slack=900,delivery=False,**opts):
    menus=[paths(trips,rules,links,p,**opts) for p in people]
    best=[min((t for t,_ in m),default=None) for m in menus]
    feasible={}
    for combo in product(*menus):
        times,routes=zip(*combo)
        if any(t>b+slack for t,b in zip(times,best)):continue
        def duration(atom,group):
            r,j=atom
            return max(0,trips[r][j+1][1]-max(trips[r][j][1],*(people[a][2] for a in group)))
        for group,minimum,target in locks:
            common=set.intersection(*(set(routes[a]) for a in group))
            if sum(duration(x,group) for x in common)<minimum:break
            if target is not None:
                end=routes[target][-1]
                if end not in common:break
                # Strict test domain requires actual exit here, no egress and no through ride.
                if delivery and (people[target][4] or any(
                        (k:=routes[i].index(end)+1)<len(routes[i]) and
                        (routes[i][k]==(end[0],end[1]+1) or
                         routes[i][k] in links.get((end[0],end[1]+1),())) for i in group)):break
        else:
            counts=Counter(x for route in routes for x in route)
            shared=sum(n*duration(x,[i for i,p in enumerate(routes) if x in p])
                       for x,n in counts.items() if n>=2)
            feasible[(times,routes)]=(*times,-shared)
    values=set(feasible.values())
    return best,feasible,{v for v in values if not any(w!=v and all(a<=b for a,b in zip(w,v)) for w in values)}
