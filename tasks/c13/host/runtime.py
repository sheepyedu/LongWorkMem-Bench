"""Run one process tree inside a fresh daemonless C13 OCI bundle."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .oci import ROLE_UID, config


@contextmanager
def bundle(runtime, image, role, argv, mounts, *, address_limit=12<<30, clean=True, trace=None):
    with TemporaryDirectory(prefix="c13-role-") as tmp:
        base = Path(tmp)
        base.chmod(0o711)
        root = Path(image).resolve(strict=True)
        if clean:
            # The template is trusted and mounted read-only. Reflinks share storage, never writable files.
            subprocess.run(["cp","-a","--reflink=auto",root,base/"rootfs"],check=True)
            root = base/"rootfs"
        settings = config(role, root, list(map(str,argv)), mounts, address_limit=address_limit)
        (base/"config.json").write_text(json.dumps(settings))
        cmd = [str(runtime),"--cgroup-manager=disabled","--root",str(base/"state"),"run","--bundle",str(base),"c13-"+uuid4().hex]
        if trace:
            from .syscalls import traced_command
            cmd = traced_command(cmd,trace)
        yield cmd


def writable(path, role, *, file=False):
    p = Path(path)
    if file:
        p.touch(exist_ok=False)
    else:
        p.mkdir()
    os.chown(p,ROLE_UID[role],ROLE_UID[role])
    p.chmod(0o600 if file else 0o700)
    return p
