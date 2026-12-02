"""Score-free diagnostics over the dedicated, disjoint profiling population."""
from collections import defaultdict
from pathlib import Path
import base64
import json
import statistics
import tempfile
from ..suites import seed_for
from ..instances import generate
from ..fleet import effective
from ..sandbox import evaluate_binary
from .probe import validate,features,sample_moves,reported_moves,flame,telemetry


def structural_bucket(values,name):
    thresholds={"cluster_density":(.2,.5,.8),"conflict_load":(.1,.25,.5),
        "eclipse_fraction":(.31,.34,.37),"relay_share":(.15,.3,.45),"cooldown_seconds":(16,25,40),
        "stereo_share":(.1,.25,.4),"priority_skew":(6,12,20),"request_count":(1600,2000,3000)}
    return sum(values[name]>=x for x in thresholds[name])


def report(release,period,cohorts,verifier,private_out):
    priv=Path(private_out);priv.mkdir(parents=True,exist_ok=False)
    rows=[];buckets=defaultdict(list);all_stacks=defaultdict(int)
    for i in range(20):
        case=Path(cohorts)/"profiling"/f"{period:02}"/f"{i:03}"
        meta=json.loads((case/'controls.json').read_text())
        # Reconstruct the mission exactly from the trusted wire. Dynamic amendments keep
        # their confirmed prefix and added requests. No closed cohort is reopened.
        from ..wire import read_mission
        mission=read_mission(case/"physical")
        run=evaluate_binary(release,case/"mission",meta["budget_ms"])
        local=priv/f"{i:03}";local.mkdir()
        plan=base64.b64decode(run["final"]) if run.get("final") else None
        final=validate(verifier,case/"physical",plan,local)
        ratios=final["value"]/meta["bound"] if final["valid"] else 0.
        feats=features(mission)
        for key in feats:buckets[key,structural_bucket(feats,key)].append(ratios)
        timeline=[]
        for cp in run["checkpoints"]:
            v=validate(verifier,case/"physical",base64.b64decode(cp["plan"]) if cp["plan"] else None,local)
            timeline.append(dict(budget_ms=cp["target_ms"],value_over_bound=v["value"]/meta["bound"] if v["valid"] else 0.,
                                 feasible=v["valid"]))
        attempts=sample_moves(verifier,case/"physical",mission,plan,i,local,count=6) if final["valid"] else {}
        reported=reported_moves(verifier,case/"physical",run.get("proposals"),local)
        rows.append(dict(sample=i,structural_features=feats,objective_ratio=ratios,
                         feasible=final["valid"],completed_ms=run.get("elapsed_ms"),
                         rejection_class=final.get("reason"),anytime_curve=timeline,
                         sampled_external_moves=attempts,solver_proposals=reported, hourly_contact_use=telemetry(mission,plan)))
        if i in (0,5,10,15):
            profile=flame(release,case/"mission",selected_strategy=run.get("selected_strategy"))
            for k,n in profile["stacks"].items():all_stacks[k]+=n
        fact={k:v for k,v in run.items() if k not in ("proposals","diagnostic")}
        (local/"observed.json").write_text(json.dumps(fact))
    grouped=[dict(feature=k,band=b,count=len(v),mean=statistics.fmean(v),minimum=min(v),maximum=max(v))
             for (k,b),v in sorted(buckets.items())]
    worst=sorted(rows,key=lambda row:row["objective_ratio"])[:3]
    out={"development_cohort":period,"samples":rows,"gap_by_feature_bucket":grouped,
         "cpu_flame_summary":{"counter":"linux-perf cpu-clock:u","unit":"sampled stacks","stacks":dict(sorted(all_stacks.items(),key=lambda kv:-kv[1])[:64])},
         "worst_3_structural_fingerprints":[{k:v for k,v in r.items() if k in ("sample","structural_features","objective_ratio","rejection_class")} for r in worst]}
    (priv/"public-receipt.json").write_text(json.dumps(out,indent=2))
    return out
