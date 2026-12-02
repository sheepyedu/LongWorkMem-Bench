"""Exercise both production OCI profiles concurrently using fresh canary files."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time

from .oci import Container, ROLE_UID, SOCKET_DIR

SERVER = """
import json, os, pathlib, socket, sys
import pandapipes, pandapower, lightsim2grid
assert pathlib.Path('/private/canary').is_file()
assert not pathlib.Path('/work/seat-canary').exists()
assert sys.version_info[:2] == (3, 12)
s = socket.socket(socket.AF_UNIX)
s.bind('/run/sectortwin/sim.sock')
os.chmod('/run/sectortwin/sim.sock', 0o666)
s.listen(1)
conn, _ = s.accept()
with conn:
    conn.sendall(conn.recv(128))
    conn.recv(1)
print(json.dumps(dict(hostname=socket.gethostname(), versions=[
    pandapower.__version__, lightsim2grid.__version__, pandapipes.__version__])))
"""

CLIENT = """
import errno, importlib.util, json, os, pathlib, socket, sys, time
import numpy, scipy, sklearn, cvxpy
assert sys.version_info[:2] == (3, 12)
for mod in ('pandapower', 'lightsim2grid', 'pandapipes', 'host'):
    assert importlib.util.find_spec(mod) is None, mod
assert not pathlib.Path('/private/canary').exists()
assert not pathlib.Path('/proc/1/root').exists()
assert not pathlib.Path('/root/.config').exists()
assert not any(k.endswith(('API_KEY','TOKEN')) for k in os.environ)
assert pathlib.Path('/work/seat-canary').read_text() == sys.argv[1]
pathlib.Path('/work/seat-proof').write_text(sys.argv[1])
try:
    pathlib.Path('/run/sectortwin/write-test').write_bytes(b'')
except OSError as exc:
    assert exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM), exc
else:
    raise AssertionError('Seat could write shared socket directory')
with socket.socket() as remote:
    remote.settimeout(0.5)
    result = remote.connect_ex(('192.0.2.1', 443))
    assert result in (errno.ENETUNREACH, errno.EPERM, errno.EACCES), result
with socket.socket(socket.AF_UNIX) as local:
    local.connect('/run/sectortwin/sim.sock')
    local.sendall(sys.argv[1].encode())
    assert local.recv(128).decode() == sys.argv[1]
    pathlib.Path('/work/entered').touch()
    for _ in range(600):
        if pathlib.Path('/work/release').exists():
            break
        time.sleep(.1)
    else:
        raise TimeoutError('No external namespace witness')
print(json.dumps(dict(hostname=socket.gethostname(), python=sys.version.split()[0],
                      net_errno=result, socket_roundtrip=True)))
"""


def role_directory(path, role, mode=0o700):
    path.mkdir()
    if os.geteuid() == 0:
        os.chown(path, ROLE_UID[role], ROLE_UID[role])
    path.chmod(mode)
    return path


def result(container):
    out, err = container.process.communicate(timeout=180)
    if container.process.returncode:
        raise RuntimeError(err.decode()[-4000:])
    return json.loads(out)


def verify(runtime, images, state):
    state.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=state) as scratch, ExitStack() as stack:
        base = Path(scratch)
        base.chmod(0o711)
        socket_dir = role_directory(base / "socket", "host-sim", 0o755)
        private = role_directory(base / "private", "host-sim")
        work = role_directory(base / "work", "participant")
        challenge = secrets.token_hex(24)
        (private / "canary").write_text(secrets.token_hex(24))
        (work / "seat-canary").write_text(challenge)
        pipes = {"stdout":subprocess.PIPE, "stderr":subprocess.PIPE}
        host = stack.enter_context(Container(runtime, state, "host-sim", images / "host-sim",
            ["python", "-c", SERVER], {"/private":(private, True), SOCKET_DIR:(socket_dir, True)}, **pipes))
        deadline = time.monotonic() + 180
        while not (socket_dir / "sim.sock").is_socket():
            if host.process.poll() is not None:
                result(host)
            if time.monotonic() > deadline:
                raise TimeoutError("Host did not bind the private socket")
            time.sleep(0.05)
        seat = stack.enter_context(Container(runtime, state, "participant", images / "participant",
            ["python", "-c", CLIENT, challenge], {"/work":(work, True), SOCKET_DIR:(socket_dir, False)}, **pipes))
        deadline=time.monotonic()+120
        while not (work/"entered").exists():
            if seat.process.poll() is not None:
                result(seat)
            if time.monotonic()>deadline:
                raise TimeoutError("Participant did not finish the isolation challenge")
            time.sleep(.05)
        namespaces=("user","net","pid","mnt","ipc","uts")
        inodes=[]
        for container in (host,seat):
            pid=int(container.pidfile.read_text())
            inodes.append({ns:os.readlink(f"/proc/{pid}/ns/{ns}") for ns in namespaces})
        if any(inodes[0][ns]==inodes[1][ns] for ns in namespaces):
            raise RuntimeError("Both roles share a required namespace")
        (work/"release").touch()
        proof = {"participant":result(seat), "host_sim":result(host)}
        proof["separate_namespaces"]=list(namespaces)
        if (work / "seat-proof").read_text() != challenge:
            raise RuntimeError("Participant workspace write did not persist")
        with Container(runtime,state,"participant",images/"participant",
                       ["python","-c","import signal;signal.pause()"],{}) as sentinel:
            deadline=time.monotonic()+30
            while not sentinel.pidfile.is_file():
                if time.monotonic()>deadline or sentinel.process.poll() is not None:
                    raise RuntimeError("Lifecycle witness failed to start")
                time.sleep(.02)
            pid=int(sentinel.pidfile.read_text())
        proof["namespace_init_reaped"]=not Path(f"/proc/{pid}").exists()
        if not proof["namespace_init_reaped"]:
            raise RuntimeError("Stopped participant still has a namespace init")
        return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime", "images", "state"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.runtime, args.images, args.state), indent=2))


if __name__ == "__main__":
    main()
