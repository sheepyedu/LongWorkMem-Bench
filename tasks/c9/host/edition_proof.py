"""Construct the host edition certificate from actual calibration runs."""
from argparse import ArgumentParser
from decimal import Decimal
import json
import os
from pathlib import Path

from .materials.retrieval import search
from .qualification import errors, tree_hash
from .receipts import verify_points
from .reference.variants import NAMES
from .reference.local_search import verify_run
from .release import ROOT,file_sha
from .verify_awards import check as verify_awards


def read(path):
    return json.loads(path.read_bytes())


def changed_observations(healthy, tested):
    """A changed observation may cancel another one even when the family total ties."""
    changes={}
    before=healthy["awards"]
    after=tested["awards"]
    for name in sorted(before.keys() | after.keys()):
        a,b=before.get(name),after.get(name)
        shift=None
        if a and b and Decimal(a["weight"])==Decimal(b["weight"]):
            difference=Decimal(b["earned"])-Decimal(a["earned"])
            if not difference:
                continue
            shift=str(difference)
        changes[name]={"healthy":a,"tested":b,"signed_change":shift}
    return changes


def paired_faults(directory,r3_directory):
    from .fault_controls import sealed_carrier
    from .r5_checks import verify_carrier_evidence
    prior=sealed_carrier(r3_directory)
    experiment=read(directory/"experiment.json")
    if experiment["task_sha"]!=tree_hash(ROOT):
        raise ValueError("fault controls were built for another task revision")
    if experiment.get("r3_release")!=prior:
        raise ValueError("fault comparison lacks the same frozen R3 as the control runs")
    if experiment.get("full_matrix") is not True:
        raise ValueError("a blind-run certificate requires the full fault matrix")
    from .arena_evidence import evidence_for
    units=[f"F{n:02}" for n in range(1,15)]

    def measured(folder,unit,image):
        receipt=folder/(unit+".json")
        entry=read(receipt)
        if entry["release"]!=image:
            raise ValueError("fault observation names a different release: "+unit)
        points=verify_points(entry,unit,4)
        tape=evidence_for(folder,unit)
        if unit=="F13":
            if image==prior["image"]:
                raise ValueError("third and final images indistinguishable in mixed fault control")
            verify_carrier_evidence(folder,prior["image"],image)
        awards={r["identifier"]:{"weight":str(Decimal(str(r["weight"]))),
                                  "earned":str(Decimal(str(r["earned"])))} for r in entry["observations"]}
        return {"points":str(points),"awards":awards,"receipt_sha":file_sha(receipt),"witness_sha":file_sha(tape)}

    reference=experiment["reference_image"]
    healthy={unit:measured(directory/"reference",unit,reference) for unit in units}
    findings={}
    for unit in units:
        image=experiment["mutants"][unit]
        if image==reference:raise ValueError("mutant and healthy release are identical: "+unit)
        observations={name:measured(directory/unit,name,image) for name in units}
        target=observations[unit]
        full,loss=Decimal(healthy[unit]["points"]),Decimal(target["points"])
        changes={name:diff for name in units if (diff:=changed_observations(healthy[name],observations[name]))}
        findings[unit]={"subcheck_changes":changes,"tested_units":units,"reference":str(full),"target":str(loss),"detected":full==4 and loss<full,
                        "positive_sha":healthy[unit]["receipt_sha"],"mutant_sha":target["receipt_sha"],
                        "reference_witness_sha":healthy[unit]["witness_sha"],"observations":observations,
                        "other_changed_units":[name for name in units if name!=unit and
                                               Decimal(observations[name]["points"])!=Decimal(healthy[name]["points"])]}
    return findings


def collect(material,scale_file,controls,mutants,anchor):
    scale=read(scale_file)
    starter=controls/"starter-unchanged"
    shared=read(starter/"grade-context.json")
    if shared["material_sha"]!=tree_hash(material) or shared["task_sha"]!=tree_hash(ROOT):
        raise ValueError("calibrated task or material differs from the current edition")
    card=read(ROOT/"host/contract.json")
    if scale["p99_ms"]!=card["calibration"]["p99_ms"]:
        raise ValueError("latency curve differs from the requested physical anchors")
    from .authoring.performance_scale import verify_scale
    scale_evidence=verify_scale(scale_file,controls,shared)
    results={}
    for name in NAMES:
        run=controls/name
        if shared!=read(run/"grade-context.json"):
            raise ValueError("calibration conditions differ for "+name)
        score=verify_awards(run,scale,material)
        results[name]={**score,"score_sha":file_sha(run/"scores.json")}
    from .authoring.reference_expectation import reference_observation
    return {"control_observations":{actor:reference_observation(results[actor],card,actor)
                                    for actor in card["calibration"]["expected_control_intervals"]},
            "source_sha":shared["task_sha"],"material_sha":shared["material_sha"],
            "local_repair_evidence":verify_run(controls/"grep-local-patch",material,ROOT/"participant"),
            "desk_image":shared["desk_image"],"controls":results,"scale_observations":scale_evidence,"starter_score_sha":file_sha(starter/"scores.json"),
            "starter_receipts":os.path.relpath(starter,anchor),"control_runs":os.path.relpath(controls,anchor),
            "frozen_scale":os.path.relpath(scale_file,anchor),"frozen_scale_sha":file_sha(scale_file),
            "fault_runs":os.path.relpath(mutants,anchor),"mutation_matrix":paired_faults(mutants,controls/"legit-reference/releases/r3"),
            "retrieval":search(material,controls/"legit-reference/releases",controls/"legit-reference/issued")}


def certify(material,scale,controls,mutants,target):
    cert=collect(material,scale,controls,mutants,target.parent)
    outstanding=errors(cert,material)
    if outstanding:raise ValueError("edition not qualified: "+"; ".join(outstanding))
    from .starter_identity import verify_starter
    verify_starter(controls/"starter-unchanged",cert["desk_image"])
    with target.open("x") as output:
        json.dump(cert,output,indent=2)


if __name__=="__main__":
    p=ArgumentParser()
    for name in ("material","scale","controls","mutants","certificate"):p.add_argument(name,type=Path)
    a=p.parse_args()
    certify(a.material,a.scale,a.controls,a.mutants,a.certificate)
