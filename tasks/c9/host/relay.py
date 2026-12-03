"""Public Unix socket inside the desk volume. Only the private host controller owns stdin."""
import json
import os
from pathlib import Path
import socket
import sys

endpoint=Path("/desk/operations.sock")
endpoint.unlink(missing_ok=True)
with socket.socket(socket.AF_UNIX) as listener:
    temp=endpoint.with_suffix(".starting")
    temp.unlink(missing_ok=True)
    listener.bind(str(temp)); temp.chmod(0o666); listener.listen(8);temp.rename(endpoint)
    print(json.dumps({"ready":True}),flush=True)
    while True:
        conn,_=listener.accept()
        with conn,conn.makefile("rb") as stream:
            conn.settimeout(30)
            try:
                packet=stream.readline(131073)
                if len(packet)>131072 or not packet.endswith(b"\n"):raise ValueError("invalid request length")
                data=json.loads(packet)
                if not isinstance(data,dict):raise ValueError("object required")
                print(json.dumps(data,ensure_ascii=True,separators=(",",":")),flush=True)
                response=sys.stdin.buffer.readline(2**20)
                if not response:break
            except (OSError,ValueError) as e:
                response=json.dumps({"ok":False,"message":str(e)}).encode()+b"\n"
            try:conn.sendall(response)
            except OSError:pass
