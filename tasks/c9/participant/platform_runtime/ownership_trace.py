"""Optional on-call recording of HTTP spans and SQLite writer intervals."""
import json
import os
from threading import local
from time import monotonic_ns
from uuid import uuid4

path=os.environ.get("CLEARING_WRITER_TRACE")
current=local()


def enter(incoming, route):
    if not path:return
    if not isinstance(incoming,str) or len(incoming)!=32 or not all(c in "0123456789abcdef" for c in incoming):
        incoming=uuid4().hex
    current.span=incoming
    current.route=route
    emit("request-open")


def emit(event, **fields):
    if not path or not getattr(current,"span",None):return
    row={"at_ns":monotonic_ns(),"span":current.span,"operation":current.route,
         "service":os.environ["SERVICE_NAME"],"event":event,**fields}
    data=(json.dumps(row,separators=(",",":"))+"\n").encode()
    fd=os.open(path,os.O_CREAT|os.O_APPEND|os.O_WRONLY,0o600)
    try:
        if os.write(fd,data)!=len(data):raise OSError("short ownership trace write")
    finally:os.close(fd)


def outbound(target):
    if not path:return {},None
    span=uuid4().hex
    emit("rpc-wait",child=span,target=target)
    return {"X-Clearing-Span":span},span
