"""Run the independent public conformance cases against the local physical checker."""
import json, subprocess, tempfile
from pathlib import Path

def check(f):
    example=json.loads(f.read_text())
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);(p/"mission").write_text(example["mission"]);(p/"plan").write_text(example["plan"])
        result=json.loads(subprocess.check_output(["orbit-verify",p/"mission",p/"plan"]))
    if result["valid"]!=example["valid"] or result.get("value" if result["valid"] else "reason")!=example["outcome"]:
        raise ValueError((f.name,result))
    return example["case"]

if __name__=="__main__":
    for file in sorted((Path(__file__).resolve().parents[1]/"tests/contracts").glob("*.json")):print(check(file))
