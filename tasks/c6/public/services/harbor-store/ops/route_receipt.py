"""Find the production station and backup corresponding to an invoice key."""
import json
import sys
from pathlib import Path

def resolve(key):
    for route in sorted(Path("ops/config").glob("*/routing.json")):
        routing=json.loads(route.read_bytes())
        if routing["invoice"]==key:
            station=json.loads(route.with_name("production.json").read_bytes())
            return {"berth":routing["berth"],"region":routing["region"],"backup":station["cold_backup"]}
    return None
if __name__=="__main__":
    print(json.dumps(resolve(sys.argv[1])))
