"""Prepare isolated role trees from a trusted Ubuntu C12 toolchain installation."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess


def prepare(base, destination):
    destination.mkdir(parents=True, exist_ok=False)
    env = {"PATH": "/usr/sbin:" + os.defpath, "LC_ALL": "C", "HOME": "/tmp"}
    for role in ("verifier", "agent"):
        root = destination / role
        # Toolchain files may be shared by the filesystem using copy-on-write.
        subprocess.run(["cp", "-a", "--reflink=auto", base, root], check=True)
        for path in ("workspace/submission", "workspace/build", "workspace/scratch", "run/symcore"):
            (root / path).mkdir(parents=True, exist_ok=True)
        (root / "workspace/final_receipt.json").touch()
        if role == "agent":
            subprocess.run(["chroot", root, "python3", "-m", "venv", "/opt/symcore-python"],
                           check=True, env=env)
            subprocess.run(["chroot", root, "/opt/symcore-python/bin/python", "-m", "pip",
                            "install", "--no-cache-dir", "--index-url", "https://pypi.org/simple",
                            "sympy==1.13.1", "mpmath==1.3.0"], check=True, env=env)
            (root / "usr/local/bin/sym-cli").symlink_to("/workspace/bench_harness/sym-cli")
        # OCI supplies fresh devices and a private /tmp at run time.
        (root / "etc/resolv.conf").unlink(missing_ok=True)
        for path in ("var/cache/apt/archives", "var/lib/apt/lists"):
            shutil.rmtree(root / path, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    prepare(args.base, args.destination)
