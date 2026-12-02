"""Local operations desk: inspect a raw plan or mission with stable business keys."""
import argparse, json
from collections import Counter
from wire import load as mission
from plan import load as plan
from features import summarize

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("features","custody","timeline","value","solar","incumbent","closure","stereo","network","attitude"))
    p.add_argument("mission");p.add_argument("plan",nargs="?");p.add_argument("--object",type=int,default=0);a=p.parse_args()
    m=mission(a.mission);ops=plan(a.plan) if a.plan else {};i=a.object
    if a.mode=="features":out=summarize(m)
    elif a.mode=="timeline":out=sorted((m.arcs[k][3:5],k) for k in ops if m.arcs[k][1]==i or (m.arcs[k][0]==1 and m.arcs[k][2]==i))
    elif a.mode=="solar":out=[s for s in m.solar if s[0]==i]
    elif a.mode=="custody":out=[(k,m.arcs[k][:5],v) for k,lot in ops.items() for look,v in lot if look==i]
    elif a.mode=="network":out=Counter(m.stations[m.arcs[k][2]][1] for k in ops if m.arcs[k][0]==2)
    elif a.mode=="value":out=dict(nominal_value=m.jobs[i][2],unit_size=m.jobs[i][3],due=m.jobs[i][4])
    elif a.mode=="incumbent":out=dict(committed=len(m.locked),previous=len(m.prior),incident=m.incident)
    elif a.mode=="closure":out=[x for x in m.closures if x[0]==i]
    elif a.mode=="stereo":out=[(k,m.fleet[v[1]][2],v[3]) for k,v in enumerate(m.arcs) if v[0]==0 and v[2]==i]
    else:out=dict(transmit=m.arcs[i][5:8],receive=m.arcs[i][8:11])
    print(json.dumps(out))
if __name__=="__main__":main()
