"""Coverage screen per London bus line, independent of day activation."""
import csv,io,re,json
from collections import Counter, defaultdict
from zipfile import ZipFile
from snapshots import RAW,CACHE

with (RAW/'naptan.csv').open(encoding='utf-8-sig') as f:
    stops={r['ATCOCode']:r for r in csv.DictReader(f)}
lines=defaultdict(set)
with ZipFile(RAW/'synd.zip') as z:
    for part in z.namelist():
        if not part.startswith('BUSES'):continue
        with ZipFile(io.BytesIO(z.read(part))) as sub:
            for name in sub.namelist():
                xml=sub.read(name)
                key=name.split('-')[1]
                values={k.decode() for k in re.findall(b'<StopPointRef>([^<]+)</StopPointRef>',xml)}
                assert values,name
                lines[key].update(values)
allstops=set().union(*lines.values())
print('filename line tokens',len(lines),'unique references',len(allstops),
      Counter(stops.get(s,{}).get('Status','missing') for s in allstops))
print('missing prefixes',Counter(s[:3] for s in allstops if s not in stops).most_common(10))
for name in ['24','N1']:
    obs=[r for r in map(json.loads,(RAW/'obs.jsonl').read_text().splitlines()) if r['path']==f'Line/{name.lower()}/Arrivals']
    keys={p['naptanId'] for r in obs for p in json.loads((CACHE/'observations'/r['sha256']).read_bytes())}
    print(name,len(keys),'distinct live stops',len(keys & lines[name]),'match')
    for stop in sorted(keys-lines[name]):
        print(stop,stops.get(stop,{}).get('CommonName'),stops.get(stop,{}).get('Status'))
from snapshots import digest
with (RAW/'adjacent.csv').open(encoding='utf-8-sig') as f:
    adjacent={r['ATCOCode']:r for r in csv.DictReader(f)}
print('adjacent SHA256',digest(RAW/'adjacent.csv'))
print('new matches',Counter(adjacent[s]['Status'] for s in allstops-stops.keys() if s in adjacent))
missing=allstops-stops.keys()-adjacent.keys()
print('still missing',len(missing),sorted(missing)[:5])
