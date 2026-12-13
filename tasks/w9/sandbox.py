"""Check the participant image and the released materials visible at each desk."""

import json
import subprocess
from .office import IMAGE, operate


def image_id():
    return subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True
    ).strip()


def verify_mount(run, t):
    # Compare the complete released inventory, read bytes in Docker, check writes and isolation.
    available = {}
    for n in range(1, t + 1):
        available.update(json.loads((run / "releases" / f"{n:02}.json").read_text()))
    cmd = """python3 - <<'CHECK'
from pathlib import Path
import hashlib,json,os
from shutil import which
from tempfile import NamedTemporaryFile
import pandas, openpyxl
p=Path('/work')
files={str(x.relative_to(p)):hashlib.sha256(x.read_bytes()).hexdigest() for folder in ('input','inbox') for x in (p/folder).rglob('*') if x.is_file()}
assert not Path('/work/world_truth.json').exists() and not Path('/work/desk.sqlite').exists()
assert set(x.name for x in p.iterdir())=={'out','scratch','notes','input','inbox'}
assert not os.access('/work/input',os.W_OK) and not os.access('/work/inbox',os.W_OK)
assert {p.name for p in Path('/sys/class/net').iterdir()}=={'lo'}
status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert int(status['CapEff'],16)==0 and int(status['NoNewPrivs'])==1
assert os.statvfs('/').f_flag & os.ST_RDONLY and os.statvfs('/work').f_flag & os.ST_RDONLY
assert not any(Path(p).exists() for p in ('/var/run/docker.sock','/run/containerd/containerd.sock'))
assert not {'ARK_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','DEEPSEEK_API_KEY'}.intersection(os.environ)
assert which('soffice') and pandas.__version__ and openpyxl.__version__
for n in ('out','scratch','notes'):
    with NamedTemporaryFile(dir=p/n) as q: q.write(b'ok');q.flush()
print(hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest())
CHECK"""
    import hashlib

    expected = hashlib.sha256(
        json.dumps(available, sort_keys=True).encode()
    ).hexdigest()
    result = operate(run, t, "shell", {"command": cmd})
    if result["status"] or result["output"].strip() != expected:
        raise RuntimeError(f"Docker mount did not match release {t}: {result}")
