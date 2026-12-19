"""Run at repository root. Recount E4 and compare every recorded ride signature."""
import collections, json, statistics as stats, time, sys, subprocess
from pathlib import Path
folder=Path('data/cache/review16')
a=[json.loads(l) for l in Path('experiments/14_performance/results/attempts.jsonl').read_text().splitlines()]
def run(name,variant='default'):
    rows=[x for x in a if x['label']=='final-'+name and x['variant']==variant]
    assert len(rows)==len({x['group'] for x in rows})==30
    return {x['group']:x for x in rows}
def sig(x):
    return json.dumps(x,sort_keys=True)
def report(r):
    w=sorted(x['wall_ms'] for x in r.values())
    cats=[c for x in r.values() for c in x['categories'].values()]
    print(collections.Counter(x['status'] for x in r.values()),'observed ms incl stops, median/p90/max/total',stats.median(w),w[26],w[-1],sum(w),
          'peak',max(x['peak_working_set_mb'] for x in r.values()),'replay',sum(c['replay_ok'] for c in cats),len(cats),
          'distinct rides',len({sig(c['signature']) for c in cats}))
def compare(r,s):
    paired=[k for k in r if r[k]['ended']==s[k]['ended']=='completed']
    print('paired',len(paired),stats.median(r[k]['cpu_ms']/s[k]['cpu_ms'] for k in paired))
    for k in paired:
        u,v=r[k]['categories'],s[k]['categories']
        diff=[cat for cat in sorted(u.keys()|v.keys()) if u.get(cat,{}).get('signature')!=v.get(cat,{}).get('signature')]
        if diff or r[k]['status']!=s[k]['status']:print(k,diff)
def passes(xs,d):
    return all(x>=d for x,certainty in xs)
def sets(x,field):
    if field in ('menus','raw'):
        return {sig([t,j[0],j[1]]) for t,rows in x[field].items() for j in
                (rows if field=='menus' else sum(rows.values(),[]))}
    return {sig(p) for p in x[field]}
def read(path):
    return json.loads(path.read_text(encoding='utf8'))
if __name__=='__main__':
    b=run('baseline')
    r=run('optimised')
    rep=run('optimised','repeat-2')
    lab=run('optimised-labelmenus')
    for x in [b,r,rep,lab,run('optimised-gcfreeze')]:
        report(x)
        if x!=r:compare(x,r)
    for d in (60,120):
        rows=[[(passes(x['baseline_spares'][t],d),passes(v['spares'],d))
            for t,v in x['categories']['Balanced']['people'].items()] for x in r.values() if 'Balanced' in x['categories']]
        print(d,collections.Counter(sum(rows,[])),[sum(all(pair[i] for pair in row) for row in rows) for i in range(2)])
    fields=['raw','menus','before_filter','valid','frontier']
    print('old only, common, new only',fields)
    out={}
    for path in sorted(folder.glob('G*_runs.json')):
        x=read(path)
        gid=x['group']
        for alt in sorted(folder.glob(gid+'_*.json')):
            if path==alt:continue
            y=read(alt)
            if 'frontier' not in y or not all(k in y for k in fields): continue
            assert x['graph']==y['graph']
            left,right=(y,x) if y['mode'] in ('auto','baseline') else (x,y)
            if y['mode']=='baseline' and path.with_name(gid+'_auto.json').exists():
                control=read(path.with_name(gid+'_auto.json'))
                print('baseline == auto', {k:y[k]==control[k] for k in fields+['cats']})
            diff={}
            for f in fields:
                u,v=sets(left,f),sets(right,f)
                diff[f]=[sorted(u-v),sorted(u&v),sorted(v-u)]
            out[alt.stem]=diff
            print(alt.stem,[tuple(map(len,v)) for v in diff.values()],y['cats'].get('Balanced',[])[:2])
        if 'kernel' in x and len(sys.argv)>1:
            print(gid,x['kernel'])
            buf=path.with_name(gid+'.in').read_bytes()
            for _ in range(3):
                t=time.perf_counter()
                raw=subprocess.check_output([sys.argv[1]],input=buf).decode()
                elapsed=time.perf_counter()-t
                sizes,res=raw.split('|')
                score,rest=res.strip().split(' ',1)
                choices,ms=rest.rsplit(' ',1)
                assert [int(k) for k in sizes.split()]==[l[-1] for l in x['layers'] if l[0]=='balanced']
                assert (float(score),json.loads(choices))==tuple(x['kernel'][1:])
                print('matched',len(buf),ms,round(elapsed,4))
    if out:(folder/'diff.json').write_text(json.dumps(out))
