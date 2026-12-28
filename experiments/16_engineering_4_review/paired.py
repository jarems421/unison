"""Run the *existing* fb1bca1 prepared-row loop vs kernel.rs. No timetable required after trace."""
import inspect,json,subprocess,sys,time
from pathlib import Path
from unison.routing import collective as c
folder=Path(__file__).resolve().parent/'fixtures'
src=inspect.getsource(c._combine_layers_dp)
code=src[src.index('    states: dict[int'):src.index('    out: dict[str, IndividualJourney]')]
code=code.replace('        if len(nxt) > DP_BEAM:', '        sizes.append(len(nxt))\n        if len(nxt) > DP_BEAM:')
exec('def python_loop(layers,all_rows,dur_u,last_layer,DP_BEAM,objective="balanced",budget=None):\n    sizes=[]\n'+code+'    return sizes,_,list(choices)')
if __name__ == "__main__":
    for gid in sys.argv[2:]:
        buf=(folder/(gid+'.in')).read_bytes()
        it=iter(map(int,buf.split()))
        n,k,beam=next(it),next(it),next(it)
        d,last=zip(*[(next(it),next(it)) for i in range(k)])
        rows=[]
        for i in range(n):
            opts=[]
            for j in range(next(it)):
                oi,local,delay,fare,count=(next(it) for _ in range(5))
                opts.append((oi,tuple((next(it),next(it)) for _ in range(count)),local,delay,fare))
            rows.append(opts)
        saved=json.loads((folder/(gid+'_runs.json')).read_text())
        expect=([v[-1] for v in saved['layers'] if v[0]=='balanced'],*saved['kernel'][1:])
        for kind in ('py','rs','rs','py'):
            wall,cpu=time.perf_counter(),time.process_time()
            if kind=='py':
                got=python_loop([(None,None)]*n,rows,d,last,beam)
                inner=None
            else:
                x,y=subprocess.check_output([sys.argv[1]],input=buf).decode().split('|')
                score,tail=y.strip().split(' ',1)
                choices,inner=tail.rsplit(' ',1)
                got=list(map(int,x.split())),float(score),json.loads(choices)
            assert got==expect,(got,expect)
            print(gid,kind,len(buf),k,round(time.perf_counter()-wall,4),
                  round(time.process_time()-cpu,4) if kind=='py' else inner,flush=True)
