"""Inspect local snapshots. Read-only. Output counts and station times, never raw vehicles."""
from pathlib import Path
from collections import Counter, defaultdict
from zipfile import ZipFile
from io import BytesIO, TextIOWrapper
from datetime import datetime, date
import csv, hashlib, json, re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
RAW, CACHE = ROOT/'data/raw', ROOT/'data/cache'
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def table(z, name):
    with z.open(name) as f:
        yield from csv.DictReader(TextIOWrapper(f, encoding='utf-8-sig',newline=''))

def transit():
    travel = '20261218'
    weekday = date.fromisoformat(travel).strftime('%A').lower()
    with ZipFile(RAW/'gb.zip') as z:
        services={r['service_id'] for r in table(z,'calendar.txt') if
                  r[weekday]=='1' and r['start_date']<=travel<=r['end_date']}
        for row in table(z,'calendar_dates.txt'):
            if row['date']==travel:
                (services.add if row['exception_type']=='1' else services.discard)(row['service_id'])
        routes={t['trip_id']:t['route_id'] for t in table(z,'trips.txt') if t['service_id'] in services}
        stations={s['stop_id']:s['stop_code'] for s in table(z,'stops.txt')}
        counts=Counter(routes.values())
        calls=defaultdict(list)
        timed=0
        for t in table(z,'stop_times.txt'):
            tid=t['trip_id']
            if tid not in routes: continue
            timed+=1
            if routes[tid]=='WIN':
                calls[tid].append((int(t['stop_sequence']),stations[t['stop_id']],t['arrival_time'],
                                   t['departure_time'],t['pickup_type'],t['drop_off_type']))
        pairs=[]
        for trip in calls.values():
            tt=sorted(trip)
            for i,(_,code,_,dep,pu,_) in enumerate(tt):
                if code=='ZCW' and pu in ('','0') and '19:55'<=dep<'20:16':
                    pairs.append([dep,[(s,a,drop) for _,s,a,_,_,drop in tt[i+1:] if s in ('SQE','QRP','PMR','NWX','NXG')]])
        return dict(gb_active_trips=len(routes),gb_active_calls=timed,windrush=counts['WIN'],
                    elizabeth=counts['XR'],windrush_window=sorted(pairs))

def snapshots():
    files=['gb.zip','naptan.csv','station.zip','stationsgtfs.zip','synd.zip','jp.zip']
    print('SHA256', {f:digest(RAW/f) for f in files if (RAW/f).exists()})
    with (RAW/'naptan.csv').open(encoding='utf-8-sig') as f:
        stops={s['ATCOCode']:s['Status'] for s in csv.DictReader(f)}
    print('NaPTAN 490', Counter(stops.values()))
    for f in ['station.zip','stationsgtfs.zip']:
        with ZipFile(RAW/f) as z:
            print(f,{n:sum(1 for _ in table(z,n)) for n in z.namelist()})
            print('temporal columns',[(n,x) for n in z.namelist() for x in next(table(z,n)) if
                                      re.search('second|time|duration|traversal|minute',x,re.I)])
    route_stops=defaultdict(set)
    codes=defaultdict(set)
    with ZipFile(RAW/'synd.zip') as outer:
        for name in outer.namelist():
            with ZipFile(BytesIO(outer.read(name))) as z:
                print(name,len(z.namelist()))
                if not name.startswith('BUSES'):continue
                for entry in z.namelist():
                    line=entry.split('-')[1]
                    if line not in ['24','47','N1','196']: continue
                    root=ET.fromstring(z.read(entry))
                    for e in root.iter():
                        tag=e.tag.split('}')[-1]
                        if tag=='StopPointRef':route_stops[line].add(e.text)
                        if tag in ('JourneyCode','VehicleJourneyCode','PrivateCode'):codes[line].add(e.text)
    for route,keys in sorted(route_stops.items()):
        print('TXC union',route,len(keys),'matched 490',Counter(stops.get(k,'outside/missing') for k in keys))
    print(transit())
    for row in map(json.loads,(RAW/'obs.jsonl').read_text().splitlines()):
        if not row.get('rows') or 'Status' in row['path']:continue
        data=json.loads((CACHE/'observations'/row['sha256']).read_bytes())
        line=row['path'].split('/')[1].upper()
        k={p.get('naptanId') for p in data}
        v={p['tripId'] for p in data if p.get('tripId')}
        print(row['iteration'],line,row['rows'],row['ages_min_median_max_sec'],row['past_eta'],row['expired'],
              row['present']['currentLocation'],row['present']['tripId'],row['vehicle_zero'],
              ('distinct stops',len(k),len(k & route_stops[line]),'distinct trip strings',len(v),len(v & codes[line]))
              if line in route_stops else '')
if __name__=='__main__':
    snapshots()
