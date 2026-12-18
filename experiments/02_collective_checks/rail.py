"""Bounded London scheduled train experiment. No street, fares or live corrections."""
from collections import defaultdict,Counter
from itertools import combinations, product
from zipfile import ZipFile
from snapshots import RAW, table, digest

HUBS=set('BAK BFR BRX BCY CST CLJ ZCW CYP DLJ DMK DEP ECR FOH GNW HNH HHY HPA LEW LBG NWD NWX NXG PMR SDE SQE VIC ZLW WAE QRP'.split())
ORIGINS='LBG VIC ZCW ZLW CLJ'.split()
TARGETS='BRX BCY DMK DEP FOH GNW HNH LEW NWX NXG PMR SQE CYP'.split()
def sec(t):
    h,m,s=map(int,t.split(':'))
    return 3600*h+60*m+s

def network():
    with ZipFile(RAW/'gb.zip') as z:
        active={x['service_id'] for x in table(z,'calendar.txt') if
                x['friday']=='1' and x['start_date']<='20261218'<=x['end_date']}
        for x in table(z,'calendar_dates.txt'):
            if x['date']=='20261218':
                (active.add if x['exception_type']=='1' else active.discard)(x['service_id'])
        rail={x['route_id'] for x in table(z,'routes.txt') if x['route_type']=='2'}
        ids={x['trip_id'] for x in table(z,'trips.txt') if x['service_id'] in active and x['route_id'] in rail}
        codes={x['stop_id']:x['stop_code'] for x in table(z,'stops.txt')}
        calls=defaultdict(list)
        for t in table(z,'stop_times.txt'):
            if t['trip_id'] not in ids:continue
            a,b=t['arrival_time'],t['departure_time']
            if not a or not b:continue
            if not ('18:20:00'<=b and a<='21:35:00'):continue
            calls[t['trip_id']].append((int(t['stop_sequence']),codes[t['stop_id']],sec(a),sec(b),
                t['pickup_type'] in ('','0'), t['drop_off_type'] in ('','0')))
    rides=defaultdict(list)
    for tid,seq in calls.items():
        seq.sort()
        for i,(_,src,_,start,board,_) in enumerate(seq):
            if not board or src not in HUBS:continue
            move={}
            for j in range(i+1,len(seq)):
                n,to,arrival,_,_,alight=seq[j]
                if arrival<seq[j-1][3]:break
                move[tid,n]=arrival-seq[j-1][3]
                if to in HUBS and alight and to!=src:
                    visits=frozenset(x[1] for x in seq[i:j+1] if x[1] in HUBS)
                    if len(visits)==sum(x[1] in HUBS for x in seq[i:j+1]):
                        rides[src].append((start,arrival,to,tid,visits,move.copy()))
    return rides

def paths(rides,src,t,buf):
    options=defaultdict(list)
    end=t+65*60
    for dep,arr,stop,trip,visited,edges in rides[src]:
        if dep<t or arr>end:continue
        if stop in TARGETS:options[stop].append((arr,1,(trip,),edges,'direct',dep,arr,arr))
        for d,a,s,tr,v,e in rides[stop]:
            if s not in TARGETS or d<arr+60*buf or a>end or trip==tr or visited & v!={stop}:continue
            options[s].append((a,2,(trip,tr),edges|e,stop,dep,arr,d))
    for o in options.values():o.sort(key=lambda x:(x[0],x[1],x[2],x[4]))
    return options

def shared(a,b):
    return sum(a[3][i] for i in a[3].keys() & b[3].keys())

def check(rides,buf,allowance):
    totals=Counter()
    examples=[]
    for start,src in product(['18:30:00','19:30:00','20:30:00'],ORIGINS):
        paths_by_end=paths(rides,src,sec(start),buf)
        for a,b in combinations(TARGETS,2):
            totals['pairs']+=1
            A,B=paths_by_end[a],paths_by_end[b]
            if not A or not B:continue
            totals['reachable']+=1
            def eligible(P):return [p for p in P if p[0]<=P[0][0]+60*allowance]
            L,R=eligible(A),eligible(B)
            scores=[(shared(l,r),-(l[0]+r[0]),-i,-j) for i,l in enumerate(L) for j,r in enumerate(R)]
            best,_,i,j=max(scores)
            # Independent check of the set-intersection objective for the same menus.
            # A common event must have an admissible path on both sides.
            common=set().union(*(p[3] for p in L)) & set().union(*(p[3] for p in R))
            assert bool(best)==any(max([p[3].get(event,0) for p in L])>0 for event in common)
            if best==0:continue
            totals['some']+=1
            tied=max(s for s,_,u,v in scores if L[-u][0]==L[0][0] and R[-v][0]==R[0][0])
            totals['earliest_has_share']+=tied>0
            totals['improves_on_tied']+=best>tied
            def modes(P):
                # Differentiate first departures and prefer less exposed wait on ties.
                by_train={}
                for p in sorted(P,key=lambda x:(x[0],x[1],-x[5],x[2],x[4])):
                    by_train.setdefault(p[2][0],p)
                return list(by_train.values())[:3]
            diverse=max(shared(l,r) for l in modes(L) for r in modes(R))
            totals['loss_distinct3']+=diverse<best
            totals['zero_distinct3']+=diverse==0
            if tied==0 and best>=600 and buf==5 and allowance==5:
                print('counterexample',start,src,a,b,best,[(p[0]-q[0],p[4:],p[0],q[1],p[1]) for p,q in [(L[-i],A[0]),(R[-j],B[0])]])
            for k in (1,3,5):
                found=max(s for s,_,u,v in scores if -u<k and -v<k)
                totals['loss_top'+str(k)]+=found<best
                totals['zero_top'+str(k)]+=found==0
                if k==3 and found==0:
                    examples.append((best,src,start,a,b,[(p[0]-q[0],p[4],p[0],p[1]) for p,q in [(L[-i],A[0]),(R[-j],B[0])]]))
    print(buf,allowance,dict(totals),'largest top3 zero example',max(examples,default=None))
if __name__=='__main__':
    print(digest(RAW/'gb.zip'))
    net=network()
    for buf in [5,8]:
        for allowance in [0,3,5,10]:check(net,buf,allowance)
