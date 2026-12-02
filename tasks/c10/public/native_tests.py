"""Run the selected upstream tests in a full source export plus the current edits."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(root, extra):
    root=Path(root).resolve()
    selected=[p.relative_to(root) for p in (root/"saleor").rglob("test_*.py") if "tests" in p.parts and "e2e" not in p.parts]
    if not selected:raise RuntimeError("missing editable upstream test inventory")
    with tempfile.TemporaryDirectory() as t:
        full=Path(t)/"source";full.mkdir()
        archive=subprocess.Popen(["git","-C",str(root),"archive","HEAD"],stdout=subprocess.PIPE)
        subprocess.run(["tar","xf","-","-C",full],stdin=archive.stdout,check=True)
        archive.stdout.close()
        if archive.wait():raise RuntimeError("could not reconstruct source tree")
        # Apply the participant's actual uncommitted edits and deletions to tracked files.
        for cmd in (["diff","--no-renames","--name-only","-z","HEAD","--"],["ls-files","-o","--exclude-standard","-z"]):
            files=subprocess.check_output(["git","-C",str(root),*cmd]).split(b"\0")
            for raw in filter(None,files):
                rel=Path(os.fsdecode(raw));src=root/rel;dst=full/rel
                if not src.is_file():dst.unlink(missing_ok=True);continue
                if src.is_symlink() or ".git" in rel.parts:continue
                dst.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(src,dst)
        # The two archived upstream revisions accepted an Iterable of product IDs
        # and forwarded an unevaluated queryset to their JSON queue. The public
        # offline-CI distribution carries this narrow vendor compatibility patch.
        # User-modified modules and later revisions go into the test unaltered.
        product_tasks=full/"saleor/product/tasks.py"
        original=product_tasks.read_bytes()
        if hashlib.sha256(original).hexdigest() in {
                "bfc5ac92699546c2367c90a6c041ca2f9ab2041660a100ae8516223f9195710f",
                "e7744de21496253c1e0b763dc85b12d10c3617d973eeeb4c3cef40f4b8a4b7d4"}:
            producer=b"update_discounted_prices_task.delay(product_ids)"
            if original.count(producer)!=1:raise RuntimeError("archived queue adapter differs")
            product_tasks.write_bytes(original.replace(producer,b"update_discounted_prices_task.delay(list(product_ids))"))
            print("Applied the documented archived product-ID queue adapter to the CI export.",flush=True)
        env=dict(os.environ,PGHOST="/pg",PGUSER="saleor",DATABASE_URL="postgresql://saleor@/saleor",
                 SECRET_KEY="local-fixture",ALLOWED_HOSTS="localhost",PYTHONDONTWRITEBYTECODE="1")
        return subprocess.call(["python3","-m","pytest","-n","0","-q","--disable-warnings",
                                *extra,*map(str,selected)],cwd=full,env=env)


if __name__=="__main__":
    import sys
    raise SystemExit(run(Path("/work"),sys.argv[1:]))
