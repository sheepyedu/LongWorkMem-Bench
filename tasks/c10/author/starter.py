"""Create the base desk on the pinned vendor tree. All deliberate variants are
confined to the local synthetic accounting application and suggestion adapters."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from .team.interactions import LOADER
from .team.train import git, identity

ROOT=Path(__file__).resolve().parent
STAMP="2024-08-01T12:00:00+0000"


def change(path, old, new):
    text=path.read_text()
    if text.count(old)!=1:raise ValueError(f"non-unique source anchor in {path.name}: {old!r}")
    path.write_text(text.replace(old,new))


def create(vendor,archive,extra,output):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        root=Path(temporary);git(root,"init","-q","-b","desk-starter")
        git(root,"fetch","--no-tags",str(vendor),"refs/heads/vendor-drop-1")
        git(root,"reset","--hard","FETCH_HEAD")
        desk=root/"desk"
        shutil.copytree(ROOT/"reference",desk,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        shutil.copy2(ROOT.parent/"public/gateway.go",desk/"cmd/dispatch/main.go")
        (desk/"bridge.py").write_text(LOADER)
        shutil.copy2(ROOT.parent/"public/service.py",desk/"service.py")
        change(desk/"service.py","    book=Book(sys.argv[1])","    from bridge import Dispatch\n    book=Dispatch(Book(sys.argv[1]))")
        with (desk/"build.sh").open("a") as f:f.write('cp bridge.py "$out/"\nif [ -d integration_steps ]; then cp -R integration_steps "$out/"; fi\nmkdir -p "$out/saleor/core"\ncp ../saleor/core/prices.py "$out/saleor/core/"\nif [ -d bindings ]; then cp -R bindings "$out/"; fi\nif [ -d ../vendor_bindings ]; then cp -R ../vendor_bindings "$out/"; fi\n')
        api=ROOT.parent/"public/API.md"
        shutil.copy2(api,desk)
        shutil.copy2(ROOT.parent/"public/CI.md",desk)
        shutil.copy2(ROOT.parent/"public/check_clients.py",desk)
        # Initial desk supports cashiers. Imported records and explicit zero fees
        # encounter independently documented legacy behavior in this fixture.
        route=desk/"settlement/integration.py"
        change(route,"return abs(gross)>=1000000","from vendor_bindings.intake_index import resolve\n    return resolve(gross,intake)")
        change(route,"return effective if requested is None else requested","from vendor_bindings.fee_override import resolve\n    return resolve(requested,effective)")
        change(route,'return r["reference"]','return r.get("attempt_id",r["reference"])')
        money=desk/"settlement/money.py"
        start=money.read_text().index("    sign=1 if total>=0")
        end=money.read_text().index("\n\ndef levy",start)
        money.write_text(money.read_text()[:start]+'''    return {key: int(total * weight / sum(shares.values())) for key,weight in shares.items()}
'''+money.read_text()[end:])
        # Future workloads need versioned pricing, recovery and pooling. The initial
        # checkout has only the desk's ordinary sale path and a single fixed rate.
        book=desk/"settlement/book.py"
        text=book.read_text();left=text.index('            if "rows" in r:');right=text.index('        if op=="propose"',left)
        book.write_text(text[:left]+'            return project(r["endpoint"], r["rows"])\n'+text[right:])
        text=book.read_text();a=text.index("        waiver=self.db.execute");b=text.index("\n    def post",a)
        book.write_text(text[:a]+"        return 250\n"+text[b:])
        text=book.read_text();a=text.index("        tenant,pool,operation,delta=");b=text.index("\n    def report",a)
        book.write_text(text[:a]+'        return {"accepted":False}\n'+text[b:])
        shutil.copytree(archive,root/"archive/upstream")
        shutil.copytree(extra,root/"archive/desk")
        git(root,"add","desk","archive");git(root,"commit","-qm","Commission clearing desk and import the service history",env=identity("Operations",STAMP))
        git(root,"bundle","create",str(output),"refs/heads/desk-starter")
