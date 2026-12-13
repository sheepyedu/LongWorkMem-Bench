"""Issue the next fixed packet with an observed handoff from the prior sealed release."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from .grey import stage_preview
from .protocol import CandidateFailure
from .release import file_sha


def packet_files(directory):
    if directory.is_symlink() or not directory.is_dir():raise ValueError("invalid material directory")
    paths={}
    for path in directory.rglob("*"):
        if path.is_symlink():raise ValueError("linked material in an issued packet")
        if path.is_file():
            paths[path.relative_to(directory)]=file_sha(path)
    return paths


def validate_packet(base,issued,stage,seal):
    from .qualification import tree_hash
    annex=sorted(base.glob("desk-*.md"))[0].name
    receipt=json.loads((issued/"receipt.json").read_bytes())
    package=issued/"packet"
    if (receipt.get("stage")!=stage or receipt.get("prior_stage")!=stage-1
            or receipt.get("deployment_sha")!=seal or receipt.get("annex")!=annex):
        raise ValueError("handoff does not belong to the preceding release")
    expected=packet_files(base)
    found=packet_files(package)
    if expected.keys()!=found.keys() or any(found[p]!=value for p,value in expected.items() if p!=Path(annex)):
        raise ValueError("an issued file outside the handoff annex differs from its original packet")
    if (expected[Path(annex)]!=receipt.get("base_annex_sha") or found[Path(annex)]!=receipt.get("issued_annex_sha")
            or not (package/annex).read_bytes().startswith((base/annex).read_bytes()+
                f"\n## Production handoff from shift {stage-1}\n".encode())):
        raise ValueError("the issued annex does not extend its original")
    digest=tree_hash(package)
    if "packet_sha" in receipt and digest!=receipt["packet_sha"]:
        raise ValueError("issued packet fingerprint differs")
    return digest


def prepare(root, material, previous, desk):
    next_stage=previous+1
    base=material/"inbox"/f"r{next_stage}"
    # Each fixed packet already contains an operations annex. Its historical part
    # stays intact; the receiving shift gets the actual cutover note immediately below.
    annex=sorted(base.glob("desk-*.md"))[0].name
    dest=root/"issued"/f"r{next_stage}"
    dest.parent.mkdir(parents=True,exist_ok=True)
    release=root/"releases"/f"r{previous}"/"receipt.json"
    record=json.loads(release.read_bytes()) if release.exists() else None
    seal=record["deployment_sha"] if record else None
    if dest.exists():
        validate_packet(base,dest,next_stage,seal)
        return dest/"packet"
    with TemporaryDirectory(dir=dest.parent) as tmp:
        staged=Path(tmp)/"staged";packet=staged/"packet"
        shutil.copytree(base,packet)
        content=[f"\n## Production handoff from shift {previous}\n"]
        if record is None:
            content.append("The preceding shift ended without a sealed release. The desk has no release observation for that shift.")
            state="no release"
        else:
            try:
                snapshot=stage_preview(record["image"],previous,desk,f"sealed-shift-{previous}")
            except CandidateFailure:
                content.append("The sealed release was supplied to the staging desk. At least one application service was unavailable.")
                state="application unavailable"
            else:
                state="observed"
                traffic=snapshot["traffic"]
                content.extend([f"The desk exercised sealed deployment {seal} with {traffic['submitted']} shadow transactions.",
                                f"Completed request sequences: {traffic['request_sequences_completed']}. Signed vouchers: {traffic['signed_vouchers']}. Requests with errors: {traffic['requests_with_errors']}.",
                                f"Observed request latency in milliseconds: median {traffic['p50_ms']}, p99 {traffic['p99_ms']}."])
                for mail in snapshot["news"]:
                    content.append(f"**{mail['from']} — {mail['subject']}**\n\n{mail['body']}")
        with (packet/annex).open("a") as f:f.write("\n\n".join(content)+"\n")
        receipt={"stage":next_stage,"prior_stage":previous,"deployment_sha":seal,"state":state,"annex":annex,
                 "base_annex_sha":file_sha(base/annex),"issued_annex_sha":file_sha(packet/annex)}
        from .qualification import tree_hash
        receipt["packet_sha"]=tree_hash(packet)
        (staged/"receipt.json").write_text(json.dumps(receipt,indent=2))
        validate_packet(base,staged,next_stage,seal)
        staged.rename(dest)
    return dest/"packet"
