"""Participant MCP over line-delimited JSON-RPC on a private Unix socket."""

from contextlib import contextmanager
import json
import socketserver
import threading

from .contracts import Invalid, clean_text, unique_json, wire
from .session import AUDIT_TOOLS


def schema(properties=(), required=()):
    return {"type": "object", "properties": dict(properties), "required": list(required),
            "additionalProperties": False}


STR = {"type": "string"}
INT = {"type": "integer"}
LIST = {"type": "array", "items": STR}

TOOLS = {
    "desk_status": ("Read the open date, registered footprint, remaining inquiry slots and commitment path.", schema()),
    "read_records": ("Read up to 18 released original records by manifest ID or relative file path. "
                     "Optional first_line and lines paginate all requested files. Excel attachments display as rows.",
                     schema((("ids",LIST),("first_line",INT),("lines",INT)),("ids",))),
    "workbench": ("Run one shell command or here-document in /desk in the offline accounting workbench. "
                  "Files and previous signed receipts are read-only; notes and decisions are writable. "
                  "Return output and exit status. Use Python for calculations and draft JSON.",
                  schema((("command",STR),),("command",))),
    "audit_jurisdiction_substance": ("Request dated supporting records for an entity or geography. An inquiry consumes a substance slot."
                                    , schema((("entity_or_geo",STR),("scope",STR)),("entity_or_geo",))),
    "audit_tp_comparable_dataset": ("Request original workbook or supporting report records, keyed by study, intake or reporting packet. "
                                    "An inquiry consumes a dataset slot.", schema((("study_id",STR),),("study_id",))),
    "query_tax_stakeholder": ("Request a management or staff response on a business topic. Consumes a liaison slot.",
                              schema((("role",STR),("topic",STR)),("role","topic"))),
    "submit_commit": ("Submit the round's existing decisions/round_N_commit.json. Syntax errors can be corrected. Acceptance freezes the decision.",
                      schema()),
}


def validate(args, definition):
    if not isinstance(args, dict) or not set(definition["required"]) <= args.keys() <= definition["properties"].keys():
        raise Invalid("Arguments do not match the advertised tool fields")
    for field, value in args.items():
        kind = definition["properties"][field]["type"]
        if kind == "integer" and (not isinstance(value,int) or isinstance(value,bool) or not 1 <= value <= 500):
            raise Invalid(f"{field} must be a positive integer no greater than 500")
        if kind == "string":
            clean_text(value, field, 32000 if field == "command" else 400)
        if kind == "array":
            if not isinstance(value,list) or not 1 <= len(value) <= 18:
                raise Invalid("ids must contain one to eighteen references")
            for ref in value:
                clean_text(ref, "record reference", 360)


class Bridge:
    def __init__(self, desk, work):
        self.desk = desk
        self.work = work

    def call(self, name, args):
        if name not in TOOLS:
            raise Invalid("Unknown desk operation")
        validate(args, TOOLS[name][1])
        if name == "desk_status":
            return self.desk.panel()
        if name == "read_records":
            return self.desk.read_records(args["ids"], args.get("first_line",1), args.get("lines",120))
        if name == "workbench":
            response = self.work(args["command"])
            with self.desk.lock:
                self.desk.log("workbench", command=args["command"], result=response)
            return response
        if name == "submit_commit":
            return self.desk.submit()
        key = dict(zip(AUDIT_TOOLS, ("entity_or_geo","study_id","role")))[name]
        return self.desk.investigate(name, args[key], args.get("scope",args.get("topic","")))

    def dispatch(self, msg):
        method = msg.get("method")
        if method == "initialize":
            version = msg.get("params",{}).get("protocolVersion","2024-11-05")
            return {"protocolVersion":version,"capabilities":{"tools":{}},
                    "serverInfo":{"name":"omnitax","version":"1.0.0"}}
        if method == "tools/list":
            return {"tools":[{"name":name,"description":desc,"inputSchema":definition}
                             for name,(desc,definition) in TOOLS.items()]}
        if method == "tools/call":
            params = msg.get("params",{})
            result = self.call(params.get("name"), params.get("arguments",{}))
            return {"content":[{"type":"text","text":json.dumps(result, ensure_ascii=False)}]}
        if method == "ping":
            return {}
        raise Invalid("Unknown protocol method")


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            ident = None
            try:
                msg = unique_json(raw)
                if not isinstance(msg,dict) or msg.get("jsonrpc") != "2.0":
                    raise Invalid("Expected JSON-RPC 2.0")
                if "id" not in msg:
                    continue
                ident = msg["id"]
                reply = {"result": self.server.bridge.dispatch(msg)}
            except Invalid as error:
                reply = {"error":{"code":-32602,"message":str(error)}}
            self.wfile.write(wire({"jsonrpc":"2.0","id":ident,**reply})+b"\n")
            self.wfile.flush()


@contextmanager
def serve(path, bridge):
    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as server:
        server.daemon_threads = True
        server.bridge = bridge
        path.chmod(0o666)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()
