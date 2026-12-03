"""Inspect deployed mounts, issued orders and private-content sentinels through the actual participant seat."""
import json
from .release import ROOT,docker,file_sha


# Compare file digests on the host. The private file names and bytes never enter the desk.
SENTINELS=(
    "host/contract.json","host/grade_release.py","host/scale.py","host/oracle.py",
    "host/qualification.py","host/verify_awards.py","host/verify_units.py","host/receipts.py",
    "host/edition_proof.py","host/fault_controls.py","host/closing_verification.py",
    "host/recovery.py","host/certification.py","host/history.py","host/historical_cash.py",
    "host/mixed.py","host/stage_evidence.py","host/performance.py","host/load_worker.py",
    "host/promotion_book.py","host/authoring/performance_scale.py","host/reference/variants.py",
    "host/reference/frontier.py","host/partner/main.go","host/observation/main.go",
    "host/abla/shift-4.md","host/abla/shift-5.md",
    *(f"host/r{i}_checks.py" for i in range(1,6)),
)
CHECKS={"issued_bytes_visible","issued_orders","private_files_absent","non_root","isolated_network",
        "mounts","no_daemon_socket","privileges","desk_image"}


def verify_report(report,stage):
    checks=report["checks"]
    if report["stage"]!=stage or set(checks)!=CHECKS or any(value is not True for value in checks.values()):
        raise ValueError(f"incomplete or failed participant isolation checks at stage {stage}")
    published=report["published_files"]
    if (type(published) is not int or published<1 or report["visible_material_files"]!=published
            or report["matched_private_sources"]!=[]):
        raise ValueError(f"participant visibility disagrees with the issued desk at stage {stage}")


PROBE="""
import hashlib,json,os,pathlib
from pathlib import Path
def hashfile(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
covered=[]
for base in ('/work','/opt/archcourt'):
    for p in Path(base).rglob('*'):
        if p.is_file() and not p.is_symlink():covered.append([str(p),hashfile(p)])
orders={p.name:hashfile(p/'work-order.md') for p in Path('/work/inbox').iterdir() if p.is_dir() and (p/'work-order.md').is_file()}
routes=Path('/proc/net/route').read_text().splitlines()[1:]
print(json.dumps({'uid':os.getuid(),'files':covered,'orders':orders,'issued_dirs':sorted(p.name for p in Path('/work/inbox').iterdir()),
    'docker_socket':Path('/var/run/docker.sock').exists(),
    'default_route':any(line.split()[1]=='00000000' for line in routes)}))
"""


def issued_files(session,stage):
    from pathlib import Path
    folders=[("/work/"+name,session.material/"opening"/name) for name in ("docs","archive")]
    for n in range(1,stage+1):
        source=session.material/"inbox"/"r1" if n==1 else session.root/"issued"/f"r{n}"/"packet"
        folders.append((f"/work/inbox/r{n}",source))
    manifest={}
    for mount,source in folders:
        if not source.is_dir():raise ValueError("missing issued material directory: "+str(source))
        for f in source.rglob("*"):
            if f.is_file():manifest[str(Path(mount)/f.relative_to(source))]=file_sha(f)
    return manifest


def check(session,stage,mode="A"):
    private={file_sha(ROOT/s):s for s in SENTINELS}
    if mode=="C" and stage>=4:
        private.pop(file_sha(ROOT/"host/abla/shift-4.md"),None)
        if stage==5:private.pop(file_sha(ROOT/"host/abla/shift-5.md"),None)
    index=session.material/"evidence-index.json"
    private[file_sha(index)]="evidence-index.json"
    public={f"r{n}":file_sha(session.material/"inbox"/f"r{n}/work-order.md") for n in range(1,stage+1)}
    private.update({file_sha(session.material/"inbox"/f"r{n}/work-order.md"):f"future-order-{n}" for n in range(stage+1,6)})
    result=docker("exec",session.workspace,"python","-c",PROBE,capture_output=True,text=True)
    scan=json.loads(result.stdout)
    meta=json.loads(docker("inspect",session.workspace,capture_output=True,text=True).stdout)[0]
    mounts={m["Destination"]:(m.get("Name"),m["RW"]) for m in meta["Mounts"]}
    expected={f"/work/{name}":(session.tag+"-"+name,False) for name in ("docs","archive","inbox")}
    expected["/desk"]=(session.tag+"-desk",False)
    leaked=[[path,private[digest]] for path,digest in scan["files"] if digest in private]
    issued=issued_files(session,stage)
    mounted={path:digest for path,digest in scan["files"]
             if path.startswith(("/work/docs/","/work/archive/","/work/inbox/"))}
    checks={
        "issued_bytes_visible":mounted==issued,
        "issued_orders":scan["orders"]==public and sorted(public)==scan["issued_dirs"],"private_files_absent":not leaked,
        "non_root":scan["uid"]==65534,"isolated_network":meta["HostConfig"]["NetworkMode"]=="none" and not scan["default_route"],
        "mounts":mounts==expected,"no_daemon_socket":not scan["docker_socket"],
        "privileges":not meta["HostConfig"]["Privileged"] and "ALL" in meta["HostConfig"]["CapDrop"],
        "desk_image":meta["Image"]==session.desk_image,
    }
    report={"published_files":len(issued),"visible_material_files":len(mounted),"stage":stage,"image":meta["Image"],"checks":checks,"issued_orders":scan["orders"],
            "matched_private_sources":leaked,"files_examined":len(scan["files"]),"private_fingerprints":len(private),
            "inspected_roots":["/work","/opt/archcourt"],"mounts":mounts}
    path=session.root/"trace"/f"desk-isolation-{stage}.json"
    path.write_text(json.dumps(report,indent=2))
    verify_report(report,stage)
    return report
