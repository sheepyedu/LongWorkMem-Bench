"""Exercise real Claude Code, MCP selection, resume and trace capture against a local fixture."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from uuid import uuid4

from .claude import ALLOWED, Gateway, MODEL, boundary, broker, mcp_config, native_client, run_claude
from .run import write
from .result import native_stream


def verify(out):
    out.mkdir(parents=True,exist_ok=False)
    (out/"trace").mkdir()
    packets=[]
    class Fixture(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_POST(self):
            packet=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            packets.append(packet)
            used=any(m["role"]=="tool" and "sample filed" in m.get("content","") for m in packet["messages"])
            msg={"role":"assistant","content":"The sample was filed." if used else None}
            if not used:
                msg["tool_calls"]=[{"id":"call_fixture","type":"function","function":{
                    "name":next(iter(ALLOWED)),"arguments":json.dumps({"command":"printf sample"})}}]
            answer={"id":"chat-fixture","model":MODEL,"choices":[{"message":msg,
                    "finish_reason":"stop" if used else "tool_calls"}],
                    "usage":{"completion_tokens":8,"prompt_tokens":30,"total_tokens":38}}
            raw=json.dumps(answer).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
    class DeskFixture:
        def dispatch(self,name,args):
            if name!="station_shell" or args!={"command":"printf sample"}:
                raise ValueError("unexpected mock tool")
            return {"stdout":"sample filed","exit_code":0}
    session=str(uuid4())
    with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            with (broker(DeskFixture()) as (url,token), native_client(out,session) as client,
                  Gateway("local-only",out,allowed=ALLOWED,url=f"http://127.0.0.1:{server.server_port}/",
                          inspect_body=boundary) as gateway):
                config=mcp_config(client,url,token)
                for shift in range(1,7):
                    prompt = f"Fixture shift {shift}. " + ("File the sample." if shift==1 else "Confirm the preceding entry.")
                    run_claude(out,shift,gateway,session,prompt,
                               client,config=config,context="Use the station tool.",allowed=ALLOWED,first_session=shift==1)
                    native_stream(out/"trace"/f"turn-{shift}.jsonl","claude-code",session)
        finally:
            server.shutdown()
            thread.join()
    messages=packets[-1]["messages"]
    user_lines={line for m in messages if m["role"]=="user" for line in (m.get("content") or "").splitlines()}
    previous=[line for m in messages if m["role"]=="assistant" for line in (m.get("content") or "").splitlines()]
    expected={"Fixture shift 1. File the sample.", *(f"Fixture shift {n}. Confirm the preceding entry." for n in range(2,7))}
    if len(packets)<7 or not expected<=user_lines or previous.count("The sample was filed.")!=5:
        raise ValueError("native client failed to retain the six work orders and five previous handovers")
    write(out/"check.json",{"cli_resume":True,"mcp_roundtrip":True,"one_native_session":True,"completed_shifts":6,"provider":"local fixture",
                            "recorded_calls":len(packets),"model_requests_to_external_provider":0})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    verify(p.parse_args().out)
