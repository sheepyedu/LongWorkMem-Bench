"""Compile and run C12's public toolchain checks inside the supplied role rootfs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .oci import ROLE_UID, config
from tasks.c12.workstation import assemble

CHECK = """
import json, pathlib, shutil, subprocess
p = pathlib.Path("/workspace/build")
tools = {}
for name in ("cc", "gcc", "c++", "g++", "clang", "clang++", "ninja", "make", "cmake", "python3"):
    exe = shutil.which(name)
    if not exe:
        raise FileNotFoundError(name)
    tools[name] = subprocess.check_output([exe, "--version"], text=True).splitlines()[0]
relay = subprocess.check_output(["socat", "-V"], text=True)
tools["socat"] = next(line for line in relay.splitlines() if line.startswith("socat version "))
source = p / "arithmetic.c"
source.write_text('#include <gmp.h>\\n#include <mpfr.h>\\n'
                  'int main(void){mpq_t x; mpfr_t y; mpq_init(x); mpq_set_si(x,3,2);'
                  'mpfr_init2(y,100);mpfr_set_q(y,x,MPFR_RNDN);int ok=mpfr_cmp_d(y,1.5)==0;'
                  'mpfr_clear(y);mpq_clear(x);return !ok;}')
for compiler in ("gcc", "clang"):
    subprocess.run([compiler, "-std=c11", source, "-lgmp", "-lmpfr", "-o", p/"arith"],check=True)
    subprocess.run([p/"arith"],check=True)
source = p/"modern.cpp"
source.write_text('#include <concepts>\\nstatic_assert(std::integral<int>);int main(){}')
for compiler in ("g++", "clang++"):
    subprocess.run([compiler, "-std=c++20", source, "-o", p/"modern"],check=True)
    subprocess.run([p/"modern"],check=True)
print(json.dumps(tools))
"""

AGENT_CHECK = """
import sympy
assert sympy.__version__ == "1.13.1"
contract = json.loads(subprocess.check_output(["sym-cli", "describe-contract"]))
assert contract["round"] == "R1"
project = "/workspace/bench_harness/starter"
subprocess.run(["cmake", "-S", project, "-B", p/"bridge", "-G", "Ninja"],check=True,stdout=subprocess.DEVNULL)
subprocess.run(["cmake","--build",p/"bridge"],check=True,stdout=subprocess.DEVNULL)
import sys
sys.path[:0] = [project+"/bindings/python",str(p/"bridge")]
import symcore
assert symcore.abi_version() == 1
print(json.dumps({"sym-cli":"describe-contract R1", "native_abi":1, "sympy":sympy.__version__}))
"""


def check(runtime, image, role):
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        base.chmod(0o711)
        work = base / "build"
        work.mkdir()
        os.chown(work, ROLE_UID[role], ROLE_UID[role])
        mounts = {"/workspace/build": work}
        if role == "agent":
            fixture = base / "fixture"
            assemble(fixture, "R1")
            (fixture / "build").mkdir()
            public = base / "public"
            public.mkdir()
            (public / "release").write_text("R1\n")
            mounts.update({"/workspace": fixture, "/run/symcore": public})
        code = CHECK + (AGENT_CHECK if role == "agent" else """
import importlib.util
assert importlib.util.find_spec("sympy") is None
assert importlib.util.find_spec("symengine") is None
""")
        settings = config(role, image, ["/usr/bin/env", "python3", "-c", code], mounts, address_limit=4<<30)
        (base/"config.json").write_text(json.dumps(settings))
        result = subprocess.run([runtime, "--cgroup-manager=disabled", "--root", base/"state",
                                 "run","--bundle",base,"c12-"+uuid4().hex],capture_output=True,text=True,timeout=90)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime")
    parser.add_argument("image",type=Path)
    parser.add_argument("role",choices=ROLE_UID)
    args = parser.parse_args()
    print(json.dumps(check(args.runtime,args.image,args.role),indent=2))
