"""Verify staged ARM64 toolchain archives and assemble the experiment image offline."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

def build(cache,tag):
    here=Path(__file__).resolve().parent
    spec=json.loads((here/"packages.json").read_bytes())
    image=subprocess.check_output(["docker","image","inspect","longworkmem-c4:tide-1","-f","{{.Id}}"],text=True).strip()
    if image!=spec["base_image_id"]:
        raise ValueError("preloaded experiment base image differs from the recorded digest")
    with tempfile.TemporaryDirectory() as directory:
        stage=Path(directory)
        for filename,(url,expected) in spec["packages"].items():
            path=cache/filename
            with path.open("rb") as stream:
                actual=hashlib.file_digest(stream,"sha256").hexdigest()
            if actual!=expected:
                raise ValueError(f"checksum mismatch for {filename}")
            if filename.endswith(".xz"):
                shutil.copyfile(path,stage/filename)
        for name,member in [("musl.apk","lib/ld-musl-aarch64.so.1"),("libgcc.apk","usr/lib/libgcc_s.so.1")]:
            subprocess.run(["tar","-xzf",str(cache/name),member],cwd=stage,check=True)
        shutil.copyfile(here/"Dockerfile.arm64",stage/"Dockerfile")
        subprocess.run(["docker","build","--network","none","-t",tag,str(stage)],check=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    p.add_argument("--tag",default="longworkmem-harbor:1")
    a=p.parse_args()
    build(a.cache.resolve(),a.tag)
