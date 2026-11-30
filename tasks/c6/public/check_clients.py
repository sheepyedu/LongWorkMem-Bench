"""Replay installed berth and billing customers from the platform root."""
import json
from pathlib import Path
import subprocess
import sys

def run(service, args=(), data=None):
    process = subprocess.run([sys.executable,f"services/{service}/src/main.py",*args],input=data,
                             capture_output=True,check=True)
    return json.loads(process.stdout)

def main():
    for schedule in sorted(Path("services/berth-scheduler/deployments").glob("*/windows.json")):
        port=schedule.parent.name
        assert run("berth-scheduler", data=schedule.read_bytes()) == json.loads(
            Path(f"services/berth-scheduler/acceptance/{port}/assignment.json").read_bytes())
        close=Path("services/billing-reconciler/settlements")/port
        assert run("billing-reconciler",[close/"invoices.csv",close/"receipts.csv"]) == json.loads((close/"close.json").read_bytes())
    print("Regional berth and billing clients completed.")

if __name__=="__main__":
    main()
