"""Replay the saved 19:30 query on one clock. Only valid for these same-evening examples."""
import json, sys, hashlib
from pathlib import Path
from collections import Counter
HIST = Path(__file__).resolve().parents[1]/'01_london_split_point_probe/results/latest_summary.json'

def minutes(time):
    h,m = map(int,time.split(':'))
    return h*60+m

def audit(path):
    data=json.loads(path.read_bytes())
    print(path.name,hashlib.sha256(path.read_bytes()).hexdigest(),data['executed_at_utc'],data['api_telemetry'])
    counts=Counter()
    for scenario in data['scenarios']:
        base={k:min(minutes(j['arrival']) for j in js if minutes(j['departure'])>=1170)
              for k,js in scenario['all_individual_options'].items()}
        print(scenario['id'], 'minutes after 19:30', {k:t-1170 for k,t in base.items()})
        for choice in scenario['candidate_split_results']:
            counts['plans']+=1
            split = minutes(choice['shared_arrival_at_split'])
            inbound=choice['shared_legs'][-1]
            deltas=[]
            for k,v in choice['travellers'].items():
                legs=v['onward_legs']
                end=minutes(legs[-1]['arrival']) if legs else split
                assert end>=split
                delta=end-base[k]
                counts['traveller outcomes']+=1
                counts['changed']+=delta!=v['detour_vs_fastest_min']
                counts['earlier than returned']+=delta<0
                if legs:
                    first=legs[0]
                    gap=minutes(first['departure'])-split
                    counts['zero gap mode change']+=gap==0 and inbound['mode']!=first['mode']
                    counts['zero gap same line label']+=gap==0 and inbound['line']==first['line']
                    counts['negative gap']+=gap<0
                deltas.append(delta)
            print(choice['split_hub_name'], choice['route_variant'],deltas)
    print(dict(counts))
    return data['scenarios']

if __name__=="__main__":
    reference=audit(HIST)
    if len(sys.argv)>1:
        print('same scenario objects',reference==audit(Path(sys.argv[1])))
