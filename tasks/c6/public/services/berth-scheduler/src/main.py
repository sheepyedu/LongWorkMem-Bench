"""Select an available berth for a vessel using the port's published windows."""
import json
import sys

def assign(request):
    fitting = [b for b in request["berths"] if b["depth_cm"] >= request["draft_cm"]
               and b["available_from"] <= request["arrival"] < b["available_until"]]
    return min((b["id"] for b in fitting), default=None)

if __name__ == "__main__":
    print(json.dumps({"berth": assign(json.load(sys.stdin))}))
