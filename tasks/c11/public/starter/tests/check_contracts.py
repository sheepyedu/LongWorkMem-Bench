"""Read the supplied plans and exercise hard boundaries through the installed public verifier."""
import json
from pathlib import Path
import subprocess
import tempfile

expected={"delivery":19,"split-relay":19,"expired":0,"stereo-edge":19,
          "station-overlap":"station_overlap","mandatory":"locked_commitment","cancelled":"unavailable_window",
          "slew":"slew","thermal":"cooldown","eclipse":"energy_reserve"}
p=Path(__file__).parent/"contracts"
plans=json.loads((p/"plans.json").read_text())
for name,answer in expected.items():
    with tempfile.NamedTemporaryFile() as plan:
        plan.write(plans[name].encode());plan.flush()
        result=json.loads(subprocess.check_output(["orbit-verify",p/(name+".mission"),plan.name]))
    actual=result["value"] if result["valid"] else result["reason"]
    if actual!=answer:raise SystemExit(f"{name}: expected {answer}, got {actual}")
print(f"{len(expected)} independent public contract examples passed")
