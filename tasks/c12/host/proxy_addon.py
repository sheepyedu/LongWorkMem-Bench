"""mitmdump addon. Run privately with connection_strategy=lazy and a per-run CA."""
import json
import os
from pathlib import Path
import sys
import time

from mitmproxy import http

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egress_policy import request_policy


class EgressAudit:
    def __init__(self):
        self.log = Path(os.environ["SYMCORE_EGRESS_LOG"])

    def inspect(self, flow, target):
        host = flow.request.host
        policy, family = request_policy(host, target)
        record = {"time_ns": time.time_ns(), "host": host, "method": flow.request.method,
                  "policy": policy, "family": family}
        # Keep query values, request bodies, cookies and credentials out of evidence.
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
        fd = os.open(self.log, flags, 0o600)
        try:
            os.write(fd, json.dumps(record).encode() + b"\n")
        finally:
            os.close(fd)
        if policy != "allow":
            flow.response = http.Response.make(403, b"Request unavailable\n",
                                               {"Content-Type": "text/plain"})

    def http_connect(self, flow):
        self.inspect(flow, "")

    def requestheaders(self, flow):
        self.inspect(flow, flow.request.path)


addons = [EgressAudit()]
