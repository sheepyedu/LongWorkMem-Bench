"""Bind grade receipts and starter comparisons to a specific measurement context."""
from hashlib import sha256
import json
from pathlib import Path
from .cluster import Cluster
from .qualification import tree_hash
from .release import ROOT,file_sha


def canonical(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def context(material,scale,desk_image):
    from .runtime_images import lock
    pinned=lock(desk_image)
    c=Cluster()
    runtime=c.docker("run","--rm","--network","none","--read-only","--cap-drop","ALL",pinned["python"],"python","-c",
        "import os,platform,json;print(json.dumps([platform.machine(),platform.release(),open('/proc/cpuinfo').read().split('processor')[-1].strip()[-800:],os.cpu_count()]))").stdout
    return {"edition":"archcourt/1.1","instance":17217,"task_sha":tree_hash(ROOT),"material_sha":tree_hash(material),
        "scale_sha":canonical(scale),"desk_image":pinned["desk"],"python_image":pinned["python"],
        "partner_image":pinned["partner"],
        "observer_image":pinned["observer"],
        "runtime":json.loads(runtime),"timing_order":"steady-then-kernel-held-booking-consumer","load_stream":17217,"resource":[2,536870912,0]}


def bind(root,material,scale,desk_image):
    root=Path(root)
    expected=context(material,scale,desk_image)
    keyfile=root/"grade-context.json"
    if keyfile.exists():
        if json.loads(keyfile.read_text())!=expected:raise ValueError("existing grades belong to a different edition or runtime")
    else:
        if (root/"grades").is_dir() and any((root/"grades").glob("*.json")):
            raise ValueError("pre-existing grades lack a bound context; use a separate replay directory")
        keyfile.write_text(json.dumps(expected,indent=2))
    return expected
