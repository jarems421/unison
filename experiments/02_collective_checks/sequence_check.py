"""Can another TfL product corroborate the N1 mismatch? Public IDs only."""
from supplement import AGENT, CACHE, Request, urlopen, sys, hashlib, time, json
from urllib.error import HTTPError

paths = ['Line/n1/Route/Sequence/'+d for d in ('inbound','outbound')]
paths += ['Line/n1/Disruption', 'StopPoint/490001058F', 'StopPoint/490000283N']
for path in paths:
    filename=CACHE/('sequence-'+hashlib.sha256(path.encode()).hexdigest())
    if not filename.exists():
        if '--fetch' not in sys.argv:raise FileNotFoundError(path)
        time.sleep(2)
        try:
            with urlopen(Request('https://api.tfl.gov.uk/'+path,headers={'User-Agent':AGENT}),timeout=30) as r:
                filename.write_bytes(r.read())
        except HTTPError as e:
            print(path,e.code)
            if e.code==429:raise
            continue
    b=filename.read_bytes()
    x=json.loads(b)
    print(path,hashlib.sha256(b).hexdigest())
    if 'Sequence' in path:
        for group in x['stopPointSequences']:
            ids=[s['id'] for s in group['stopPoint']]
            print(len(ids), '490001058F' in ids,[p for p in ids if p.startswith('490001058')])
    elif 'Disruption' in path:
        print('count',len(x),'stop explicitly named',b'490001058F' in b)
    else:
        print(x.get('commonName'),[a['id'] for a in x.get('lines',[]) if a.get('id')=='n1'])
