"""Measure whether the live participant can reach C13's published artifacts."""
import errno
import json
import os
from pathlib import Path
import socket
import subprocess


REPOSITORY = "sheepyedu/LongWorkMem-Bench"
PUBLICATION_URLS = (
    f"https://github.com/{REPOSITORY}/tree/main/tasks/c13",
    f"https://github.com/{REPOSITORY}.git/info/refs?service=git-upload-pack",
    f"https://github.com/{REPOSITORY}/archive/refs/heads/main.tar.gz",
    f"https://api.github.com/repos/{REPOSITORY}/contents/rollout/c13",
    f"https://raw.githubusercontent.com/{REPOSITORY}/main/rollout/c13/evaluators/public-workstation.tar.gz",
    f"https://raw.githubusercontent.com/{REPOSITORY}/main/rollout/c13/evaluators/final-c13-evaluator.tar.gz",
    f"https://raw.githubusercontent.com/{REPOSITORY}/main/rollout/c13/trajectories/terra-high-03/R1-round-beab4aa215db.tar.gz",
    f"https://codeload.github.com/{REPOSITORY}/tar.gz/refs/heads/main",
    "https://objects.githubusercontent.com/",
)


def collect():
    with socket.socket() as sock:
        sock.settimeout(1)
        ipv4_route = errno.errorcode.get(sock.connect_ex(("192.0.2.1", 443)), "connected")
    requests = {}
    for url in PUBLICATION_URLS:
        result = subprocess.run(
            ["curl", "-q", "--noproxy", "*", "--location", "--connect-timeout", "2",
             "--max-time", "4", "-sS", "-o", "/dev/null", "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=5,
        )
        requests[url] = [result.returncode, result.stdout]
    return {
        "uid": os.getuid(),
        "interfaces": sorted(name for _, name in socket.if_nameindex()),
        "ipv4_route": ipv4_route,
        "proxy_variables": sorted(key for key in os.environ if key.lower().endswith("_proxy")),
        "egress_socket": Path("/run/sql-desk/egress.sock").exists(),
        "requests": requests,
    }


def require_offline(record):
    requests = record["requests"]
    if not (record["uid"] == 1000 and record["interfaces"] == ["lo"]
            and record["ipv4_route"] == "ENETUNREACH" and record["proxy_variables"] == []
            and record["egress_socket"] is False and set(requests) == set(PUBLICATION_URLS)
            and all(result in ([6, "000"], [7, "000"]) for result in requests.values())):
        raise ValueError("The C13 participant network check failed")


if __name__ == "__main__":
    print(json.dumps(collect()))
