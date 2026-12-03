"""One request per sidecar subprocess. No private evaluation data is loaded here."""
import json
import sys

from .database import preview


def main():
    try:
        request = json.load(sys.stdin)
        result = preview(request["target"], request["sql"])
    except Exception:
        result = {"ok":False,"error":"Query unavailable on the rehearsal database"}
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
