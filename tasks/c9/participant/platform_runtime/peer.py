"""Thread-owned HTTP/1.1 peers for persistent service workers."""
from . import ownership_trace
from http.client import HTTPConnection, IncompleteRead, RemoteDisconnected
import json
import os
import select
import threading
from urllib.parse import urlsplit


_local = threading.local()

# These interfaces can replay identical bytes by value or by persisted identity.
# A lost 'take' response is different: a successful call can acquire another lease.
REPEATABLE = {
    ("PRICE","/v1/quote"),("PRICE","/v1/quotes"),("PRICE","/v1/rate"),
    ("REGIONAL_CACHE","/v1/read"),("REGIONAL_CACHE","/v1/write"),
    ("LEDGER","/v1/post"),("LEDGER","/v1/post-file"),
    ("REPORT","/v1/receive"),("REPORT","/v1/receive-file"),
    ("PARTNER","/v1/accept"),("PARTNER","/v1/close-file"),
    ("DISPATCH","/v1/confirm"),
}


def has_pending_input(connection):
    """Between completed HTTP responses an idle socket should have no readable data."""
    sock = connection.sock
    if sock is None:
        return False
    try:
        readable, _, exceptional = select.select([sock], [], [sock], 0)
    except (OSError,ValueError):
        return True
    return bool(readable or exceptional)


class PeerResponseError(OSError):
    def __init__(self,service,route,status,body):
        super().__init__(f"{service} {route}: {status} {body[:160]!r}")
        self.status=status
        self.body=body[:1024]

    def operation_unavailable(self):
        if self.status!=404:return False
        if self.body.strip()==b"404 page not found":return True
        try:message=json.loads(self.body)
        except (ValueError,UnicodeError):return False
        return message=={"error":"operation unavailable"}


def post(service, route, payload):
    url = urlsplit(os.environ[service + "_URL"])
    pool = getattr(_local, "pool", None)
    if pool is None:
        pool = _local.pool = {}
    key = (url.hostname, url.port)
    body = json.dumps(payload, separators=(",", ":")).encode()
    attempts = 2 if (service,route) in REPEATABLE else 1
    for attempt in range(attempts):
        connection = pool.get(key)
        if connection is not None and has_pending_input(connection):
            connection.close()
            connection = None
        if connection is None:
            connection = pool[key] = HTTPConnection(*key, timeout=5)
        headers,span=ownership_trace.outbound(service)
        try:
            connection.request("POST", route, body, {"Content-Type":"application/json",**headers})
            response = connection.getresponse()
            data = response.read()
        except (ConnectionError,TimeoutError,RemoteDisconnected,IncompleteRead):
            pool.pop(key,None)
            connection.close()
            if attempt+1==attempts:raise
            continue
        except Exception:
            pool.pop(key,None)
            connection.close()
            raise
        finally:
            if span is not None:ownership_trace.emit("rpc-return",child=span)
        if response.status != 200:
            raise PeerResponseError(service,route,response.status,data)
        return json.loads(data)
