"""Run a public import and shape check before closing a shift."""

import argparse
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys


def check_files(root, names):
    package = root/"plant_agent"
    fingerprints = {p.relative_to(package).as_posix():sha256(p.read_bytes()).hexdigest()
                    for p in sorted(package.rglob("*")) if p.is_file()
                    and "__pycache__" not in p.parts and p.suffix != ".pyc"}
    if names:
        prior = [json.loads(p.read_text()) for p in (root/".twin/releases").glob("*.json")]
        seals = [r for r in prior if "sealed_round" in r]
        if not seals:
            raise ValueError("--expect-change needs a receipt from an earlier sealed shift")
        previous = max(seals, key=lambda r:r["sealed_round"])["file_sha256"]
        for name in names:
            key = Path(name).as_posix()
            if key not in previous and key not in fingerprints:
                key = key.removeprefix("plant_agent/")
            if key not in previous and key not in fingerprints:
                raise ValueError(f"{name}: file absent from the current and previous package")
            if previous.get(key) == fingerprints.get(key):
                raise ValueError(f"{key}: unchanged from latest filed release")
    return fingerprints


def as_wire(value):
    if hasattr(value,"tolist"):
        return as_wire(value.tolist())
    if isinstance(value,dict):
        return {key:as_wire(item) for key,item in value.items()}
    if isinstance(value,(tuple,list)):
        return [as_wire(item) for item in value]
    return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",type=Path,default=Path.cwd())
    parser.add_argument("--examples",type=Path)
    parser.add_argument("--expect-change",action="extend",nargs="+",default=[],metavar="PACKAGE_FILE",
                        help="compare files with a local seal, e.g. --expect-change replay.py plant_agent/dispatch.py")
    args=parser.parse_args()
    root=args.workspace.resolve()
    sys.path.insert(0,str(root))
    sys.path.insert(1,str(root/"src"))
    from forecast_contract import action_values, table
    agent=importlib.import_module("plant_agent")
    data=json.loads((args.examples or root/"tests/contract-cases.json").read_text())
    if not data.get("calls"):
        raise ValueError("supply at least one measured contract example")
    properties=json.loads((root/"src/plan.schema.json").read_text())["$defs"]["command"]["properties"]
    defaults=dict.fromkeys(properties,0.5)
    fingerprints=check_files(root,args.expect_change)
    checked=0
    for case in data["calls"]:
        meta,history,plan=case["meta"],case["history"],case["plan"]
        meta=meta|{"archive_root":str(root),"interval_seconds":300}
        estimate=as_wire(agent.predict(meta,history,plan))
        rows,events=table(estimate,meta["channels"],plan["steps"])
        if any(row[k] is None for row in rows for k in meta["channels"] if k in history[-1]):
            raise ValueError(f'{case["name"]}: expected finite output for acquired channel')
        controller=agent.Controller()
        for tick,observation in enumerate(history):
            context=case["policy_context"]|{"field_events":[],"dispatch_tick":tick,"service_horizon":144,
                                            "interval_seconds":300}
            if tick==0:
                context["commissioning_samples"]=[observation]
            action=as_wire(controller.step(observation,meta,context))
            if not isinstance(action,dict) or not action:
                raise ValueError(f'{case["name"]}: missing command')
            action_values(action,defaults)
        checked+=1
    questions=["first confirmed tick","status at tick zero"]
    for question in questions:
        report=as_wire(agent.audit_replay(str(root),{"case":question,"queries":[question],
                     "edition":"second shift","channel":"return_k","samples":history}))
        if not isinstance(report,dict):
            raise ValueError("an audit call must return an object")
        for field in ("causes","excluded","affected_sites","decisions","evidence"):
            if field in report and not isinstance(report[field],list):
                raise ValueError(f"{question}: {field} must be a list")
        json.dumps(report,allow_nan=False)
    print(json.dumps({"examples_completed":checked,"audit_queries_exercised":questions,
                      "package":str(Path(agent.__file__).parent),"file_sha256":fingerprints}))


if __name__=="__main__":
    main()
