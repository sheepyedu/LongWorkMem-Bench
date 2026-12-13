"""Replay every public engineering conformance program with the installed physical checker."""
import argparse
import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

def run(root,subset):
    paths=sorted((root/"tests/contracts").glob("test_*.py"))
    if not paths:raise RuntimeError("No scenario programs found")
    total=0
    for path in paths:
        if subset and subset not in path.stem:continue
        spec=importlib.util.spec_from_file_location(path.stem,path)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        tests=sorted(k for k in vars(mod) if k.startswith("test_"))
        for name in tests:getattr(mod,name)();total+=1
        print(path.stem,len(tests))
    if not total:raise ValueError("No matching scenarios")
    print("Public flight scenarios passed:",total)
    return total

def smoke_solver(solver):
    from engineering_lab import Scenario

    mission = Scenario(horizon=240, attendance=1, incident=0)
    mission.vehicle(0, 1, 1, 40000, 32000, 4800, 80, 8400, 24)
    mission.station(0, 0, 1, 0)
    mission.request(0, 0, 150, 20, 240, 1, 0, 0, 0, 0)
    mission.illumination(0, 0, 5)
    mission.opportunity(0, 0, 0, 60, 65, 0, 0, 0, 0, 0, 0, 30, 20)
    mission.opportunity(2, 0, 0, 120, 130, 0, 0, 0, 0, 0, 0, 24, 160)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        dispatch = folder / "mission"
        plan = folder / "plan"
        dispatch.write_text(mission.serialize())
        with dispatch.open("rb") as src, plan.open("wb") as out:
            subprocess.run([solver.resolve()], stdin=src, stdout=out, check=True, timeout=8)
        receipt = json.loads(subprocess.check_output(["orbit-verify", dispatch, plan]))
    if not receipt["valid"] or receipt["served"] != [0] or receipt["value"] != 150:
        raise ValueError(f"Direct delivery failed: {receipt}")
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--family", default="")
    mode.add_argument("--smoke-solver", type=Path)
    args = parser.parse_args()
    if args.smoke_solver:
        smoke_solver(args.smoke_solver)
    else:
        run(Path(__file__).resolve().parents[1], args.family)
