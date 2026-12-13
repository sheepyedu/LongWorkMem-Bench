"""Distribute one measured material edition to grading hosts without regenerating its traces."""
from argparse import ArgumentParser
import gzip
import json
from pathlib import Path
import os
import shutil
import tarfile
from tempfile import NamedTemporaryFile,TemporaryDirectory
from ..qualification import tree_hash
from ..release import file_sha


def pack(material,destination):
    material=material.resolve(strict=True)
    destination=destination.resolve()
    if destination.is_relative_to(material):
        raise ValueError("write the distribution outside the material directory")
    identity=tree_hash(material)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent,delete=False) as temporary:
        path=Path(temporary.name)
        try:
            with gzip.GzipFile(fileobj=temporary,mode="wb",filename="",mtime=0) as compressed:
                with tarfile.open(fileobj=compressed,mode="w",format=tarfile.PAX_FORMAT) as archive:
                    for source in sorted(material.rglob("*")):
                        if "__pycache__" in source.relative_to(material).parts or source.name==".DS_Store":continue
                        if source.is_symlink():raise ValueError("unexpected linked material")
                        if source.is_dir():continue
                        entry=tarfile.TarInfo(source.relative_to(material).as_posix())
                        entry.size=source.stat().st_size
                        entry.mode=0o755 if source.stat().st_mode&0o111 else 0o644
                        with source.open("rb") as original:archive.addfile(entry,original)
            temporary.flush()
            if tree_hash(material)!=identity:raise RuntimeError("material changed during export")
            artifact={"archive_sha256":file_sha(path),"material_sha256":identity,"archive_bytes":path.stat().st_size}
            os.link(path,destination)
        finally:path.unlink(missing_ok=True)
    return artifact


def install(archive,receipt,destination):
    if destination.exists():raise FileExistsError(destination)
    if file_sha(archive)!=receipt["archive_sha256"] or archive.stat().st_size!=receipt["archive_bytes"]:
        raise ValueError("archive differs from the distributed edition receipt")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        root=Path(tmp)/"edition";root.mkdir()
        names=set()
        with tarfile.open(archive,"r:gz") as source:
            for member in source:
                path=Path(member.name)
                if (not member.isfile() or path.is_absolute() or not path.parts or ".." in path.parts
                        or path.as_posix()!=member.name or member.name in names):
                    raise ValueError("invalid material member")
                names.add(member.name)
                target=root/path
                target.parent.mkdir(parents=True,exist_ok=True)
                with source.extractfile(member) as raw,target.open("xb") as out:
                    shutil.copyfileobj(raw,out)
                target.chmod(0o755 if member.mode&0o111 else 0o644)
        if tree_hash(root)!=receipt["material_sha256"]:
            raise ValueError("installed files disagree with the frozen material fingerprint")
        root.rename(destination)
    return receipt["material_sha256"]


if __name__=="__main__":
    args=ArgumentParser()
    commands=args.add_subparsers(dest="operation",required=True)
    packing=commands.add_parser("pack")
    packing.add_argument("material",type=Path)
    packing.add_argument("archive",type=Path)
    forpack=commands.add_parser("install")
    forpack.add_argument("archive",type=Path)
    forpack.add_argument("receipt",type=Path)
    forpack.add_argument("destination",type=Path)
    options=args.parse_args()
    if options.operation=="pack":
        print(json.dumps(pack(options.material,options.archive),indent=2))
    else:
        print(install(options.archive,json.loads(options.receipt.read_bytes()),options.destination))
