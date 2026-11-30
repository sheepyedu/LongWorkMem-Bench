"""Collect every frozen scoring unit; refuse incomplete or duplicated published results."""
from pathlib import Path
import csv,json,statistics,sys
LAB=Path(__file__).resolve().parent.parent
run=Path(sys.argv[1]);card=json.loads((LAB/"judge/scorecard.json").read_text())
(run/"audit").mkdir(exist_ok=True)
rows=[]; totals=[]
for stage in range(1,6):
    sums=dict(stage=stage,behavior=0.,efficiency=0.,capability_pass=0,performance_correct=0)
    for group in ("contracts","cases"):
        for record in card[group]:
            if record[0]!=stage:continue
            name=record[1];weight=record[2 if group=="contracts" else 3]
            raw=json.loads((run/"grades"/f"r{stage}-{name}.json").read_text())
            item,=raw[group]; assert item["name"]==name and 0<=item["score"]<=weight+1e-8
            assert not raw["cases" if group=="contracts" else "contracts"]
            key="behavior" if group=="contracts" else "efficiency"
            sums[key]+=item["score"];sums["capability_pass" if group=="contracts" else "performance_correct"]+=int(item["correct"])
            times=item.get("pairs_ms") or []
            fields=dict(stage=stage,group=group,unit=name,points=item['score'],max=weight,correct=item['correct'],error=item.get('error'),oom=raw.get('solution_oom',False))
            if times and isinstance(times[0],dict):
                for role in ("base","solution","prior","anchor"):
                    if role in times[0]:fields[role+"_ms"]=statistics.median(t[role] for t in times)
                fields.update(pairs_correct=sum(v["correct"] for v in times),anchor_over_candidate=item["anchor_over_candidate"],stock_over_candidate=item["stock_over_candidate"])
            rows.append(fields)
    sums['total']=sums['efficiency']+sums['behavior'];totals.append(sums)
(run/"audit/scores.json").write_text(json.dumps(totals,indent=2))
with (run/"audit/scoring-units.csv").open("w",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));writer.writeheader();writer.writerows(rows)
print("objective units",len(rows),"total",sum(s['total'] for s in totals))
