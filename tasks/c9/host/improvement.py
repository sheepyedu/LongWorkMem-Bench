"""Pair official points with an unchanged starter on the same fully frozen edition."""
from decimal import Decimal
from hashlib import sha256
from .release import file_sha
from .receipts import verify_points
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def compare(candidate,starter,edition):
    card=json.loads((ROOT/"host/contract.json").read_text())
    items={row[0] for row in card["checks"]}
    if any(set(run["items"])!=items for run in (candidate,starter)):
        raise ValueError("comparison requires exactly the official scoring units")
    rows=[]
    for name,_,weight,*_ in card["checks"]:
        trial=Decimal(str(candidate["items"][name]))
        base=Decimal(str(starter["items"][name]))
        if not (0<=trial<=Decimal(str(weight)) and 0<=base<=Decimal(str(weight))):
            raise ValueError("out-of-range observation: "+name)
        rows.append(dict(unit=name,submission_points=str(trial),starter_points=str(base),delta=str(trial-base)))
    total=lambda key:sum(Decimal(r[key]) for r in rows)
    for ref,key in [(candidate,"submission_points"),(starter,"starter_points")]:
        declared=Decimal(str(ref["score"]))
        if not declared.is_finite() or abs(total(key)-declared)>Decimal("1e-8"):
            raise ValueError("official total disagrees with disaggregated receipts")
    return {"edition":edition,"unit":"raw points out of 100","formal_score":candidate["score"],
            "starter_score":starter["score"],"improvement_points":float(total("delta")),"units":rows}


def observation_changes(previous,current,unit,possible):
    before=verify_points(previous,unit,possible)
    after=verify_points(current,unit,possible)
    def by_name(record):
        result={}
        for row in record["observations"]:
            if "metric" in row:
                name,earned=row["metric"],row["score"]
            else:
                name,earned=row["identifier"],row["earned"]
            result[name]=(Decimal(str(row["weight"])),Decimal(str(earned)))
        return result
    old=by_name(previous)
    new=by_name(current)
    changes=[]
    unpaired=[]
    for name in sorted(old.keys()|new.keys()):
        prior=old.get(name)
        late=new.get(name)
        if prior is None or late is None or prior[0]!=late[0]:
            unpaired.append(name)
        elif late[1]!=prior[1]:
            changes.append({"name":name,"previous":str(prior[1]),"current":str(late[1]),
                            "delta":str(late[1]-prior[1])})
    return {"unit":unit,"previous_total":str(before),"current_total":str(after),
            "changed":changes,"unpaired_or_reweighted":unpaired}


def milestone_rechecks(run,artifacts):
    from .stage_evidence import MILESTONE_UNITS
    run,artifacts=Path(run),Path(artifacts)
    result=[]
    final=run/"releases/r5/receipt.json"
    for stage,units in MILESTONE_UNITS.items():
        previous=run/"releases"/f"r{stage}"/"receipt.json"
        for unit in units:
            row={"unit":unit,"initial_stage":stage,"final_stage":5,"distance":5-stage}
            if not final.exists() or not previous.exists():
                row["missing_releases"]=[n for n,p in ((stage,previous),(5,final)) if not p.exists()]
            else:
                early=artifacts/"stage-grades"/str(stage)/(unit+".json")
                late=artifacts/"grades"/(unit+".json")
                initial=json.loads(early.read_bytes());ending=json.loads(late.read_bytes())
                if (initial["release"]!=json.loads(previous.read_bytes())["image"]
                        or ending["release"]!=json.loads(final.read_bytes())["image"]):
                    raise ValueError("milestone comparison identifies the wrong release: "+unit)
                row.update(observation_changes(initial,ending,unit,4))
                row.update(initial_receipt_sha=file_sha(early),final_receipt_sha=file_sha(late))
            result.append(row)
    return result


def write_report(directory, starter_directory, seal, *, include_observations=False):
    source=Path(directory)
    frozen=Path(starter_directory)
    left=json.loads((source/"grade-context.json").read_text())
    right=json.loads((frozen/"grade-context.json").read_text())
    if left!=right:raise ValueError("starter and submission have different grading contexts")
    candidate=json.loads((source/"scores.json").read_text())
    base=json.loads((frozen/"scores.json").read_text())
    report=compare(candidate,base,seal)
    report["grading_context_sha"]=sha256(json.dumps(left,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    report["submitted_score_sha"]=file_sha(source/"scores.json")
    report["frozen_starter_score_sha"]=sha256((frozen/"scores.json").read_bytes()).hexdigest()
    if include_observations:
        detail=[]
        for unit,_,weight,*_ in json.loads((ROOT/"host/contract.json").read_bytes())["checks"]:
            old=json.loads((frozen/"grades"/(unit+".json")).read_bytes())
            new=json.loads((source/"grades"/(unit+".json")).read_bytes())
            changes=observation_changes(old,new,unit,weight)
            if changes["changed"] or changes["unpaired_or_reweighted"]:detail.append(changes)
        report["observation_changes"]=detail
        report["milestone_rechecks"]=milestone_rechecks(source,source)
    (source/"improvement.json").write_text(json.dumps(report,indent=2))
    lines=["# Score relative to the unchanged starter","",
           "| Unit | Submitted | Starter | Difference |","|---|---:|---:|---:|"]
    for row in report["units"]:
        lines.append(f"| {row['unit']} | {Decimal(row['submission_points']):.2f} | {Decimal(row['starter_points']):.2f} | {Decimal(row['delta']):+.2f} |")
    lines.append(f"| **Total** | **{candidate['score']:.2f}** | **{base['score']:.2f}** | **{report['improvement_points']:+.2f}** |")
    offsets=[item for item in report.get("observation_changes",[])
             if Decimal(item["previous_total"])==Decimal(item["current_total"]) and item["changed"]]
    if offsets:
        lines.extend(["","## Changes within an unchanged unit total","",
                      "| Unit | Observation | Starter | Submitted |","|---|---|---:|---:|"])
        for group in offsets:
            for item in group["changed"]:
                lines.append(f"| {group['unit']} | {item['name']} | {item['previous']} | {item['current']} |")
    (source/"improvement.md").write_text("\n".join(lines)+"\n")
    return report

def publish_verified(directory, starter_directory, scale_path, material):
    from .starter_identity import verify_starter
    from .verify_awards import check
    from .qualification import tree_hash
    from .provenance import canonical
    directory, starter_directory = Path(directory), Path(starter_directory)
    scale = json.loads(Path(scale_path).read_bytes())
    context = json.loads((starter_directory / "grade-context.json").read_bytes())
    if context != json.loads((directory / "grade-context.json").read_bytes()):
        raise ValueError("starter and submission have different grading contexts")
    if context["material_sha"] != tree_hash(material) or context["scale_sha"] != canonical(scale):
        raise ValueError("paired score does not use the archived material and frozen scale")
    verify_starter(starter_directory, context["desk_image"])
    for release in dict.fromkeys((directory, starter_directory)):
        check(release, scale, material)
    return write_report(directory, starter_directory, file_sha(Path(scale_path)),include_observations=True)
