"""Collect public station comparisons into data/cache, or summarise a local capture."""
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import sys, time, json, hashlib
from observe import ROOT, AGENT
CACHE=ROOT/'data/cache'

def queries():
    yield 'StopPoint/Search/Herne%20Hill'
    yield 'StopPoint/910GHERNEH/Arrivals'
    for a,b in [('940GZZLUWCY','910GPCKHMRY'),('940GZZLUWCY','910GDEPTFD'),
                ('940GZZLUWCY','940GZZLUBND'),('940GZZLUCWR','910GPCKHMRY')]:
        yield f'StopPoint/{a}/FareTo/{b}'
    for src,t0 in [('1000229',2007),('1000037',2002)]:
        for dest in ['1001084','1002029']:
            for dt in [0,3,5,8,10]:
                yield journey(src,dest,t0+dt)
            yield journey('1000269',dest,1930,src)
    for dest in ['1001035','1001112']:
        for t in [1828,1830,1930]:
            for via in ['','1000229']:
                yield journey('1001069',dest,t,via)

def journey(a,b,t,via=''):
    params={'date':'20261218','time':t,'timeIs':'Departing'}
    if via:params['via']=via
    return f'Journey/JourneyResults/{a}/to/{b}?'+urlencode(params)

def capture(path):
    key=hashlib.sha256(path.encode()).hexdigest()
    local=CACHE/('probe-'+key)
    if not local.exists():
        if '--fetch' not in sys.argv:raise FileNotFoundError(path)
        req=Request('https://api.tfl.gov.uk/'+path,headers={'User-Agent':AGENT})
        time.sleep(2)
        try:
            with urlopen(req, timeout=40) as response:
                body=response.read()
                json.loads(body)
                local.write_bytes(body)
        except HTTPError as e:
            if e.code==429:raise
            print(path,'HTTP',e.code)
            return
    result=json.loads(local.read_bytes())
    if 'FareTo' in path:
        for family in result:
            for row in family['rows']:
                if row['passengerType']!='Adult':continue
                print(path,row['startDate'][:10],row['routeDescription'],
                      [(t['ticketTime']['type'].strip(),t['cost']) for t in row['ticketsAvailable']
                        if t['ticketType']['type']=='Pay as you go'])
    elif path.startswith('Journey'):
        options=sorted(result['journeys'],key=lambda j:j['arrivalDateTime'])
        if not options:print(path,'empty')
        for j in options[:3 if '1001069' in path else 1]:
            print(path,j['startDateTime'][11:16],j['arrivalDateTime'][11:16],
                  (j.get('fare') or {}).get('totalCost'),
                  [(l['mode']['id'],(l.get('routeOptions') or [{}])[0].get('name'),
                    l['departureTime'][11:16],l['arrivalTime'][11:16]) for l in j['legs']])
    elif '/Search/' in path:
        print(path,result['matches'][0]['id'])
    else:
        print(path,len(result))

if __name__=='__main__':
    CACHE.mkdir(parents=True,exist_ok=True)
    for path in queries():capture(path)
