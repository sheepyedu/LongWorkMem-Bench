"""Prove the comparator kept the code supplied by the pinned engineering desk."""
import hashlib
import io
from pathlib import Path
import tarfile
from .release import docker

DIRECTORIES = {"services", "infra", "platform_runtime"}
FILES = {"go.mod", "go.sum", "build.sh"}


def sources(stream):
    records = {}
    with tarfile.open(fileobj=stream, mode="r|*") as tar:
        for item in tar:
            path = Path(item.name)
            if not path.parts or path.parts[0] not in DIRECTORIES and str(path) not in FILES:
                continue
            if "__pycache__" in path.parts or item.isdir():
                continue
            if not item.isfile() or path.is_absolute() or ".." in path.parts or str(path) in records:
                raise ValueError("unexpected starter archive member")
            with tar.extractfile(item) as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            records[str(path)] = (item.mode & 0o111, digest)
    for folder in DIRECTORIES:
        if not any(p.startswith(folder+"/") for p in records):
            raise ValueError("incomplete starter package: " + folder)
    if not {"go.mod","build.sh"} <= records.keys():
        raise ValueError("missing starter build inputs")
    return records


def verify_starter(root, desk_image):
    # Read only the pristine image worktree, independently of the calibration author's files.
    cmd = ["run","--rm","--network","none","--read-only","--cap-drop","ALL",desk_image,
           "tar","cf","-","-C","/work","."]
    exemplar = sources(io.BytesIO(docker(*cmd,capture_output=True).stdout))
    for stage in range(1,6):
        with (root/"releases"/f"r{stage}"/"source.tar.gz").open("rb") as f:
            actual = sources(f)
        if actual != exemplar:
            changed = sorted(p for p in actual.keys() | exemplar.keys() if actual.get(p) != exemplar.get(p))
            raise ValueError(f"starter release {stage} differs from the distributed source: {changed[:6]}")
    return len(exemplar)
