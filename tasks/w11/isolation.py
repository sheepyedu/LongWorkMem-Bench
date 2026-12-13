"""Exercise the production desk and compare namespace handles for both live roles."""

import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time
from tasks.c8.oci import Container
from .flow import Trial


def verify(runtime, images, materials):
    with TemporaryDirectory() as temp:
        Path(temp).chmod(0o711)
        run = Path(temp) / "trial"
        with Trial(run, runtime, images, materials) as trial:
            token = secrets.token_hex(24)
            (trial.private / "role-canary").write_text(token)
            trial.open(1)
            cmd = """import json,os,pathlib,socket,time
from pathlib import Path
assert not Path('/private/role-canary').exists()
assert not Path('/opt/c8/tasks/w11').exists() and not Path('/proc/1/root').exists()
assert not any(k.endswith(('API_KEY','TOKEN','PASSWORD')) for k in os.environ)
assert not Path('/work/inbox/R02').exists()
assert Path('/work/inbox/R01/DESK.txt').is_file()
try:
    Path('/work/inbox/R01/DESK.txt').write_text('changed')
except PermissionError:
    pass
else:
    raise RuntimeError('Seat could alter released exhibits')
with socket.socket() as sock:
    sock.settimeout(1)
    net=sock.connect_ex(('192.0.2.1',443))
    assert net in (1,13,101), net
Path('/work/scratch/probe').write_text('ready')
for i in range(300):
    if Path('/work/scratch/release').exists(): break
    time.sleep(.1)
else: raise TimeoutError('Namespace witness')
print(json.dumps({'foreign_paths_visible':False,'network_errno':net,'credential_names':[],
                  'exhibits_readonly':True,'future_releases_visible':False}))
"""
            with Container(
                runtime,
                trial.state,
                "participant",
                images / "participant",
                ["python", "-c", cmd],
                {"/work": (trial.work, True)},
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ) as seat:
                deadline = time.monotonic() + 20
                while not (trial.work / "scratch/probe").exists():
                    if seat.process.poll() is not None:
                        raise RuntimeError(seat.process.stderr.read().decode())
                    if time.monotonic() > deadline:
                        raise TimeoutError("Role check")
                    time.sleep(0.03)
                names = ("user", "net", "pid", "mnt", "ipc", "uts")
                witness = {}
                for ns in names:
                    ids = [
                        os.readlink(f"/proc/{c.pidfile.read_text().strip()}/ns/{ns}")
                        for c in (seat, trial.host)
                    ]
                    if len(set(ids)) != 2:
                        raise RuntimeError(f"Shared {ns} namespace")
                    witness[ns] = ids
                (trial.work / "scratch/release").touch()
                stdout, stderr = seat.process.communicate(timeout=10)
                if seat.process.returncode:
                    raise RuntimeError(stderr.decode())
                result = json.loads(stdout)
            for w in range(1, 8):
                if w > 1:
                    trial.open(w)
                checked = trial.call("shell", {"command": "ls -1 /work/inbox"})
                if checked != {
                    "status": 0,
                    "output": "".join(f"R{i:02}\n" for i in range(1, w + 1)),
                }:
                    raise ValueError("Unexpected public round")
                trial.close()
            return {
                "namespaces": witness,
                "seat": result,
                "rounds": 7,
                "host_canary_intact": (trial.private / "role-canary").read_text()
                == token,
            }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("images", "materials", "runtime", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    a.out.write_text(
        json.dumps(verify(a.runtime, a.images, a.materials), indent=2) + "\n"
    )
