"""Trusted OCI policy supervisor for the private station-side production socket."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socketserver
from uuid import uuid4

from .host.protocol import validate_release
from .judge.resources import decision_latency
from .judge.seat import PolicyFailure, Seat


class Server(socketserver.ForkingMixIn,socketserver.UnixStreamServer):
    max_children = 4


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        # Import the framing helpers alone on the supervisor; solver packages are
        # required only by the other endpoint.
        from .host.framing import read_frame, write_frame
        req = read_frame(self.rfile)
        turn,files = req["round"],req["files"]
        if type(turn) is not int or turn not in range(1,7):
            raise ValueError("invalid production shift")
        package=validate_release(files)
        report={"shift":turn,"package":package,"at":datetime.now(timezone.utc).isoformat()}
        args=self.server.options
        evidence=args.state/"production-evidence"
        evidence.mkdir(exist_ok=True)
        target=evidence/(uuid4().hex+".json")
        try:
            with Seat(args.runtime,args.images/"participant",args.state,files,
                      history=args.history/str(turn) if args.history else None) as seat:
                write_frame(self.wfile,{"ready":True})
                while True:
                    call=read_frame(self.rfile)
                    if call.get("op")=="end":
                        break
                    if call.get("op")!="step":
                        raise ValueError("unexpected production request")
                    try:
                        result={"value":seat.call(call,timeout=1.)}
                    except PolicyFailure:
                        result={"failed":"candidate"}
                    write_frame(self.wfile,result)
            report["memory"]=seat.observer.finish(allocation_failure=seat.mem_failure)
            report["latency"]=decision_latency(seat.timings) if seat.timings else None
            write_frame(self.wfile,{"closed":True})
        except PolicyFailure:
            report["status"]="candidate_initialization_failed"
            write_frame(self.wfile,{"ready":False})
        finally:
            target.write_text(json.dumps(report,sort_keys=True)+"\n")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","images","state","socket","history"):
        parser.add_argument("--"+name,type=Path,required=name!="history")
    args=parser.parse_args()
    for key,value in vars(args).items():
        if value is not None:
            setattr(args,key,value.resolve())
    args.state.mkdir(parents=True,exist_ok=True)
    # The Unix address is relative to this dedicated supervisor's directory.
    # Long archive and worktree names still produce the same private socket.
    os.chdir(args.socket.parent)
    with Server(args.socket.name,Handler) as server:
        server.options=args
        os.chmod(args.socket,0o666)
        server.serve_forever()


if __name__=="__main__":
    main()
