"""Measure the isolated L5 expression workload with a host-private Python environment."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .measure import measure_pairs


def calibrate(python,profile="jacobian"):
    python = Path(python).absolute()
    env = {"PATH": os.defpath, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
           "PYTHONDONTWRITEBYTECODE": "1"}
    versions = json.loads(subprocess.check_output([python, "-I", "-c",
        "import json,symengine,sympy; print(json.dumps([sympy.__version__,symengine.__version__]))"],
        env=env, text=True))
    if versions != ["1.13.1", "0.13.0"]:
        raise ValueError(f"Unexpected control versions {versions}")
    cpu = min(os.sched_getaffinity(0))
    command = ["taskset", "-c", str(cpu), str(python), "-I", str(Path(__file__).with_name("frontier_driver.py"))]
    with tempfile.TemporaryDirectory() as cwd:
        report = measure_pairs(command + ["sympy",profile], command + ["symengine",profile],
                               field="elapsed_ns" if profile=="jacobian" else "VmHWM_kib",
                               env=env, cwd=cwd, timeout=180, address_limit=4 << 30)
    return {"workload": "flight-jacobian-expand-degree7-v1" if profile=="jacobian" else "million-node-dag-v1", "cpu": cpu,
            "versions": versions, "checked_entries_per_execution": 108 if profile=="jacobian" else 66, **report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_python", type=Path)
    parser.add_argument("--profile",choices=("jacobian","dag"),default="jacobian")
    options=parser.parse_args()
    print(json.dumps(calibrate(options.private_python,options.profile),indent=2))
