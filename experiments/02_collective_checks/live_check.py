"""Cross-snapshot checks, including revision of the same predicted visit."""
from observe import ROOT, CACHE
from datetime import datetime
from collections import Counter
from statistics import median
import json
rows=list(map(json.loads,(ROOT/'data/raw/obs.jsonl').read_text().splitlines()))
allrows=[]
for obs in rows:
    if not obs.get('rows') or 'Arrivals' not in obs['path']:continue
    data=json.loads((CACHE/obs['sha256']).read_bytes())
    allrows.extend(data)
print('rows',len(allrows),'past',sum(x.get('past_eta',0) for x in rows),'expired',sum(x.get('expired',0) for x in rows))
for line in sorted({p['lineId'] for p in allrows}):
    records=[p for p in allrows if p['lineId']==line]
    print(line,len(records),'platform unknown',sum('unknown' in p.get('platformName','').lower() for p in records))
    if line not in ('24','n1'):continue
    def unique_visits(i):
        obs=next(r for r in rows if r['iteration']==i and r['path']==f'Line/{line}/Arrivals')
        data=json.loads((CACHE/obs['sha256']).read_bytes())
        keys=[(r.get('vehicleId'),r.get('tripId'),r.get('naptanId'),r.get('direction')) for r in data]
        freq=Counter(keys)
        return {k:datetime.fromisoformat(r['expectedArrival']) for k,r in zip(keys,data) if all(k) and freq[k]==1}
    for i in (0,1):
        a,b=unique_visits(i),unique_visits(i+1)
        diff=[abs((b[k]-a[k]).total_seconds()) for k in a.keys()&b.keys()]
        if diff:print(i,len(diff),'absolute ETA revision median/max sec',median(diff),max(diff))
