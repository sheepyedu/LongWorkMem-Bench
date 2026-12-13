"""Cold backup export used by the port billing service."""
import argparse
import json
from pathlib import Path
from datetime import datetime

def export(backup, destination):
    records = json.loads((backup / "catalog.json").read_text())["entries"]
    with destination.open("w", encoding="utf-8") as out:
        out.write("key,value,at\n")
        for record in records:
            at = datetime.fromisoformat(record["at"]).replace(tzinfo=None)
            out.write(f"{record['key']},{record['value']},{at.isoformat()}Z\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backup", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.backup, args.output)
