"""Forward benchmark snapshots to Sites with a credential received over stdin."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen


def publish(path, cfg):
    last = None
    while True:
        try:
            if cfg.get("ssh") or path.is_file():
                body = subprocess.check_output(["ssh", "-o", "BatchMode=yes", cfg["ssh"], "cat", str(path)], timeout=12) if cfg.get("ssh") else path.read_bytes()
                snapshot = json.loads(body)
                if snapshot["updated"] != last:
                    req = Request(cfg["url"] + "/api/benchmark", data=body, headers={
                        "Content-Type": "application/json",
                        "OAI-Sites-Authorization": "Bearer " + cfg["bypass"],
                        "X-Benchmark-Writer": cfg["writer"],
                    })
                    with urlopen(req, timeout=20) as resp:
                        receipt = json.load(resp)
                    if (receipt["batch"], receipt["updated"]) != (snapshot["batch"], snapshot["updated"]):
                        raise ValueError("Wrong publication receipt")
                    last = receipt["updated"]
                    print(json.dumps(receipt), flush=True)
                    if all(r["status"] == "scored" for r in snapshot["runs"]):
                        return
        except Exception as error:
            print(type(error).__name__, getattr(error, "code", ""), flush=True)
        time.sleep(20)


if __name__ == "__main__":
    config = json.loads(sys.stdin.readline())
    status = Path(sys.argv[1])
    if os.fork():
        raise SystemExit(0)
    os.setsid()
    log = Path(cfg["log"]) if (cfg := config).get("log") else status.parent.parent / "benchmark-publish.log"
    with open(log, "a", buffering=1) as out, open(os.devnull, "rb") as inp:
        os.dup2(inp.fileno(), 0)
        os.dup2(out.fileno(), 1)
        os.dup2(out.fileno(), 2)
        publish(status, config)
