"""Run every supplied development mission through the executable and the public validator."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

solver=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as temp:
    plan=Path(temp)/"plan"
    for mission in sorted(Path(sys.argv[2]).glob("*.mission")):
        with mission.open("rb") as src, plan.open("wb") as result:
            subprocess.run([solver],stdin=src,stdout=result,timeout=5,check=True)
        receipt=json.loads(subprocess.check_output(["orbit-verify",mission,plan]))
        print(mission.name,receipt)
        if not receipt["valid"]:raise SystemExit(1)
