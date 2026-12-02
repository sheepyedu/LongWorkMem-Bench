"""Package the two staged OCI roots and verified inputs for an offline operator."""

import argparse
import gzip
from hashlib import file_digest
import io
import json
from pathlib import Path
import subprocess
import tarfile

from ..protocol import C8_INSTANCE
from .edition import SCORING
from .materials import audit


TASK = Path(__file__).resolve().parent


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def normalized(member):
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    member.mtime = 0
    return member


def write_archive(output, trees, extras=None):
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(output.suffix + ".partial")
    with partial.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=2) as zipped:
        with tarfile.open(fileobj=zipped, mode="w|", format=tarfile.GNU_FORMAT) as archive:
            for name, source in sorted(trees):
                archive.add(source, arcname=name, filter=normalized)
            for name, content in sorted((extras or {}).items()):
                entry = normalized(tarfile.TarInfo(name))
                entry.size = len(content)
                archive.addfile(entry, io.BytesIO(content))
    partial.replace(output)
    return {"file":output.name, "bytes":output.stat().st_size, "sha256":checksum(output)}


def source_archive(out):
    repo=TASK.parents[1]
    sources=["tasks/protocol.py","tasks/codex_client.py","tasks/codex_provider.py","tasks/codex_trace.py",
             "tasks/w1/claude.py","tasks/w1/gateway.py","tasks/s4/tools.py"]
    if (repo/"tasks/__init__.py").is_file():
        sources.append("tasks/__init__.py")
    prior=repo/"operator-release.json"
    if prior.is_file():
        existing=json.loads(prior.read_text())
        sources=list(existing["sources"])
        revision=existing["revision"]
    else:
        tracked=subprocess.check_output(["git","ls-files","-z","--","tasks/c8"],cwd=repo).decode().split("\0")
        sources.extend(s for s in tracked if s and not "evidence" in Path(s).parts and Path(s).name!=".gitignore")
        revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip()
    manifest={"revision":revision,"protocol":C8_INSTANCE,"scoring":SCORING,"sources":{s:checksum(repo/s) for s in sorted(sources)}}
    return write_archive(out/"operator-source.tar.gz",[("operator/"+s,repo/s) for s in sources],
                         {"operator/operator-release.json":json.dumps(manifest,sort_keys=True).encode()})


def create(images, wheels, runtime, releases, cases, out):
    material = audit(releases)
    lock = json.loads((TASK/"wheels.lock.json").read_text())
    entries = [(role, images/role) for role in ("participant","host-sim")]
    for record in lock:
        source = wheels/record["filename"]
        if checksum(source) != record["sha256"]:
            raise ValueError(f"offline wheel differs from lock: {source.name}")
        entries.append(("wheels/"+source.name, source))
    entries.extend([("Dockerfile",TASK/"Dockerfile"), ("runtime/crun",runtime),
                    ("wheels.lock.json",TASK/"wheels.lock.json"), ("private/cases",cases)])
    handovers = [(f"releases/{shift}",releases/str(shift)) for shift in range(1,7)]
    files = [write_archive(out/"public-handovers.tar.gz", handovers)]
    editions = {"protocol":C8_INSTANCE,"material":material["edition"], "scoring":SCORING, "material_sha256":material["digest"],
                "case_manifest_sha256":checksum(cases/"manifest.json"),"oci_runtime_sha256":checksum(runtime),
                "wheel_count":len(lock),"wheel_lock_sha256":checksum(TASK/"wheels.lock.json")}
    files.append(write_archive(out/"operator-offline.tar.gz", entries+handovers,
                               {"edition.json":json.dumps(editions,sort_keys=True).encode()}))
    files.append(source_archive(out))
    index = editions | {"files":files}
    (out/"checksums.json").write_text(json.dumps(index,indent=2,sort_keys=True)+"\n")
    print(json.dumps(index,indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("images","wheels","runtime","releases","cases","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    create(**vars(parser.parse_args()))
