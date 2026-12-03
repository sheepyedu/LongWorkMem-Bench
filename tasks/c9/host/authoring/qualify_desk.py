"""Qualify a completed five-stage author desk and its six controls before a blind run."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import mkdtemp
import fcntl
import json
import shutil

from .desk_trial import trial
from .performance_scale import ACTORS, dump, measure_controls, verify_scale
from ..edition_proof import certify
from ..fault_controls import verify as verify_faults
from ..grade_release import grade
from ..qualification import tree_hash, verify_certificate
from ..reference.variants import NAMES
from ..release import ROOT, file_sha
from ..submission import bind_submission, submission
from ..provenance import bind, context


@contextmanager
def author_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory/"campaign.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def prepare_control(name, controls, rehearsal, material, image):
    output=controls/name
    if output.exists():
        submission(output)
        return
    attempt=Path(mkdtemp(prefix=name+"-", dir=controls.parent/"attempts"))
    path=attempt/"session"
    if name=="legit-reference":
        # Preserve the five actual releases, including the R1 data volumes and issued packets.
        shutil.copytree(rehearsal/"reference",path)
    else:
        trial(path,material,name,image)
    evidence=submission(path)
    if any("missing" in stage for stage in evidence["releases"].values()):
        raise ValueError("incomplete author control: "+name)
    path.rename(output)
    attempt.rmdir()


def first_measurement(control, name, timing, verified):
    if name not in ACTORS:
        raise ValueError("only a calibration actor can use a control observation")
    path=timing/f"1-{name}.json"
    if file_sha(path)!=verified["observations"][path.name]:
        raise ValueError("calibration observation changed after verification")
    record=json.loads(path.read_bytes())
    sealed=json.loads((control/"releases/r5/receipt.json").read_bytes())
    if record["image"]!=sealed["image"]:
        raise ValueError("timed actor differs from its own final release")
    destination=control/"performance.json"
    provenance={"actor":name,"replicate":1,"observation_sha256":file_sha(path),"image":sealed["image"]}
    origin=control/"performance-source.json"
    if destination.exists():
        if (not origin.is_file() or json.loads(origin.read_bytes())!=provenance or
                json.loads(destination.read_bytes())!=record["run"]):
            raise ValueError("stored control measurement differs from its original observation")
        return
    if origin.exists() and json.loads(origin.read_bytes())!=provenance:
        raise ValueError("an interrupted measurement copy belongs to a different control")
    dump(origin,provenance)
    dump(destination,record["run"])


def run(rehearsal, directory, workers=2, repeats=2):
    rehearsal, directory=Path(rehearsal).resolve(),Path(directory).resolve()
    proof=json.loads((rehearsal/"proof.json").read_bytes())
    material=rehearsal/"materials"
    if proof["source"]!=tree_hash(ROOT) or proof["material"]!=tree_hash(material):
        raise ValueError("run this author command from the exact edition that issued the rehearsal")
    if workers<1 or repeats<1:
        raise ValueError("workers and repeats must be positive")
    minimum=json.loads((ROOT/"host/contract.json").read_bytes())["calibration"]["search_audit"]["minimum_outside_top_20"]
    retrieval=proof["retrieval"]
    if (retrieval["corpus_basis"]!="issued handoffs" or min(retrieval["outside_top_20_either_spelling"],
                                                           retrieval["outside_top_20_individual_terms"],
                                                           retrieval["outside_top_20_literal_lines"])<minimum):
        raise ValueError("issued source and work orders have not passed the lexical gate")
    with author_lock(directory):
        controls=directory/"controls";faults=directory/"faults";timing=directory/"timing"
        for path in (controls,faults,directory/"attempts"):
            path.mkdir(exist_ok=True)
        intent={"task":proof["source"],"material":proof["material"],"desk":proof["desk"],
                "proof":file_sha(rehearsal/"proof.json"),"repeats":repeats}
        pin=directory/"plan.json"
        if pin.is_file() and json.loads(pin.read_bytes())!=intent:
            raise ValueError("campaign directory belongs to another edition or measurement plan")
        dump(pin,intent)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda name:prepare_control(name,controls,rehearsal,material,proof["desk"]),NAMES))
        # The fault fleets and timing actors share a daemon. Finish the comparison
        # before reserving it for performance, with a separate receipt for every unit.
        verify_faults(faults,True,controls/"legit-reference/releases/r3",workers=workers)
        scale=measure_controls(controls,material,proof["desk"],timing,repeats)
        verified=verify_scale(timing/"scale.json",controls,context(material,scale,proof["desk"]))
        for name in NAMES:
            if name in ACTORS:
                bind_submission(controls/name)
                bind(controls/name,material,scale,proof["desk"])
                first_measurement(controls/name,name,timing,verified)
            grade(controls/name,material,scale,proof["desk"])
        certificate=directory/"acceptance.json"
        if not certificate.exists():
            certify(material,timing/"scale.json",controls,faults,certificate)
        return verify_certificate(certificate,material)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("rehearsal",type=Path)
    cli.add_argument("directory",type=Path)
    cli.add_argument("--workers",type=int,default=2)
    cli.add_argument("--repeats",type=int,default=2)
    args=cli.parse_args()
    run(args.rehearsal,args.directory,args.workers,args.repeats)
