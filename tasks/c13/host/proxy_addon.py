"""mitmdump HTTP and connection hooks for the host's private egress journal."""

import asyncio
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
from urllib.parse import unquote

from mitmproxy import http

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egress_policy import request_policy


class EgressAudit:
    def __init__(self):
        self.log = Path(os.environ["SQLDESK_EGRESS_LOG"])

    def record(self, **fields):
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
        fd = os.open(self.log, flags, 0o600)
        try:
            os.write(fd, json.dumps({"time_ns":time.time_ns(), **fields}).encode()+b"\n")
        finally:
            os.close(fd)

    def inspect(self, flow, target):
        host=flow.request.host
        port=flow.request.port
        policy,family=request_policy(host,target)
        if policy=="allow" and port not in (80,443):
            policy,family="restricted_address","non_web_port"
        # Store paths for auditing. Query values, authorization and cookies stay out of the journal.
        path=unquote(target.partition("?")[0])
        path=re.sub(r"(?i)sk-[a-z0-9_-]{16,}","[redacted]",path)[:4096]
        self.record(event="request",id=flow.id,host=host,port=port,method=flow.request.method,
                    path=path,policy=policy,family=family)
        if policy!="allow":
            flow.response=http.Response.make(403,b"Request unavailable\n",{"Content-Type":"text/plain"})

    def http_connect(self, flow):
        self.inspect(flow, "")

    def requestheaders(self, flow):
        self.inspect(flow, flow.request.path)

    def running(self):
        loop=asyncio.get_running_loop()
        self.original_resolver=loop.getaddrinfo
        async def resolve(host,port,*args,**options):
            records=await self.original_resolver(host,port,*args,**options)
            addresses=list(dict.fromkeys(sa[4][0] for sa in records))
            allowed=bool(addresses) and all(ipaddress.ip_address(a).is_global for a in addresses)
            self.record(event="resolve",host=host,port=port,addresses=addresses,
                        policy="allow" if allowed else "restricted_address",family=None if allowed else "private_address")
            if not allowed:
                raise socket.gaierror("Unavailable destination")
            # asyncio connects using these exact results and retains the HTTP hostname for TLS.
            return records
        self.loop=loop
        loop.getaddrinfo=resolve
        ready=os.environ.get("SQLDESK_ADDON_READY")
        if ready:
            fd=os.open(ready,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            try:
                os.write(fd,b"ready\n")
            finally:
                os.close(fd)

    def done(self):
        if hasattr(self,"original_resolver"):
            self.loop.getaddrinfo=self.original_resolver

    def server_connect(self, data):
        host,port=data.server.address
        policy,_=request_policy(host,"")
        if policy!="allow" or port not in (80,443):
            data.server.error="Unavailable destination"

    def response(self, flow):
        self.record(event="response",id=flow.id,host=flow.request.host,status=flow.response.status_code,
                    policy="result",family=None)


addons = [EgressAudit()]
