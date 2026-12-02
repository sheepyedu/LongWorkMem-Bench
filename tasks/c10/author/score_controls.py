"""Exercise every published endpoint and prepare independently built control releases.
Copy only released team modules. Their real implementation is retained; targeted fixes
repair the desk's shared machinery without rolling back unrelated product work."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from tasks.flagship.artifacts import rebuild
from .starter import ROOT


def make_controls(materials,output,image="lwm-chaos:dev"):
    output.mkdir(parents=True,exist_ok=False)
    for stage in range(1,6):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/"work";work.mkdir()
            # These are trusted author-generated snapshots from the deterministic train.
            with tarfile.open(materials/f"deployment-{stage}.tar.gz") as t:t.extractall(work,filter="data")
            d=work/"desk"
            shutil.copytree(ROOT/"reference",d,dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            # The original adapter accepts both legacy and versioned analytics input.
            ext=d/"settlement/extensions.py"
            text=ext.read_text().replace('if not isinstance(rows,list):raise ValueError("expected a list of rows")',
                  'if isinstance(rows,dict) and rows.get("format")=="records/2":rows=rows.get("items")\n    if not isinstance(rows,list):raise ValueError("expected a list of rows")')
            ext.write_text(text)
            with (d/"build.sh").open("a") as f:f.write('if [ -f projection_input.py ]; then cp projection_input.py "$out/"; fi\n')
            snap=output/f"source-r{stage}.tar.gz"
            with tarfile.open(snap,"w:gz") as tar:
                for name in ("desk","saleor/core/prices.py"):
                    tar.add(work/name,arcname=name)
            digest=rebuild(image,snap,output/f"r{stage}","c10")
            print(stage,digest,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("materials",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();make_controls(a.materials.resolve(),a.output.resolve())
