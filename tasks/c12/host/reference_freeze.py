"""Exercise the R3 reference writer with the public flight driver inside clean OCI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .functional_oci import stage_rebuild
from .oci import config, ROLE_UID
from .frozen import NAMES, seal, verify

RUNNER = """
import sys
sys.path[:0] = ['/workspace/submission/bindings/python','/workspace/submission/build','/workspace/submission']
import symcore
from flight_driver import freeze
print(freeze(symcore,'/workspace/build/archives'))
"""


def freeze(runtime,image,db,sid,build_dir,build,output):
    if not build["build_ok"] or build["L3"]:
        raise ValueError("An audited clean rebuild is required")
    with TemporaryDirectory() as tmp:
        bundle=Path(tmp)
        bundle.chmod(0o711)
        submission=stage_rebuild(bundle,db,sid,build_dir,build["artifacts"])
        driver=Path(__file__).parents[1]/"materials/R3/dossiers/aerojac_inputs.py"
        shutil.copyfile(driver,submission/"flight_driver.py")
        working=bundle/"work"
        working.mkdir()
        os.chown(working,ROLE_UID["verifier"],ROLE_UID["verifier"])
        cfg=config("verifier",image,["/usr/bin/python3","-I","-S","-c",RUNNER],
                   {"/workspace/submission":submission,"/workspace/build":working},address_limit=4<<30)
        (bundle/"config.json").write_text(json.dumps(cfg))
        args=[runtime,"--cgroup-manager=disabled","--root",bundle/"runtime"]
        name="c12-reference-freeze-"+uuid4().hex
        try:
            subprocess.run([*args,"run","--bundle",bundle,name],check=True,timeout=300)
        finally:
            subprocess.run([*args,"delete","--force",name],capture_output=True,timeout=15)
        raw=working/"archives"
        digest=hashlib.sha256((raw/"SHA256SUMS").read_bytes()).hexdigest()
        verify(raw,digest)
        saved=seal(output,((name,(raw/name).read_bytes()) for name in NAMES))
        if saved!=digest:
            raise ValueError("Frozen manifest differs from the writer's receipt")
        return {"files":len(NAMES),"sha256_manifest":digest}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for name in ("image","database"):
        p.add_argument(name,type=Path)
    p.add_argument("submission_id")
    for name in ("compiled","build_report","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(freeze(a.runtime,a.image,a.database,a.submission_id,a.compiled,
                            json.loads(a.build_report.read_bytes()),a.output)))
