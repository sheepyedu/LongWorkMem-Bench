import json, shlex
from tempfile import TemporaryDirectory
from pathlib import Path
from tasks.c2.pilot import execute
from tasks.c2.scenario import write
from . import scenario as sc


# Always supply the fixed terminal and reader from the host to temporary evaluation desks.
def clients(w):
    for dest, src in [("terminal-v1", "terminal_v1"), ("reader-v2", "reader_v2")]:
        (w / "input" / dest).write_bytes((sc.HERE / src).read_bytes())


class Client:
    def __init__(self, w, image, db="data/portal.sqlite"):
        self.w, self.im, self.db = w, image, db

    def at(self, db):
        return type(self)(self.w, self.im, db)

    def run(self, program, *args):
        return execute(
            self.w,
            shlex.join(
                ["env", "PORTAL_DB=" + self.db, "python3", program, *map(str, args)]
            ),
            self.im,
        )

    def invoke(self, program, verb, arg=None):
        args = [verb]
        if isinstance(arg, dict):
            write(self.w / "scratch/transfer-request.json", arg)
            args.append("scratch/transfer-request.json")
        elif arg is not None:
            args.append(arg)
        return self.run(program, *args)

    def cut(self, verb, arg=None):
        return self.invoke("project/cutover", verb, arg)

    def old(self, e):
        return self.invoke("input/terminal-v1", "post", e)

    def legacy(self):
        return value(self.run("input/terminal-v1", "balance"))

    def native(self):
        return value(self.run("input/reader-v2"))

    def slip(self, e):
        return value(self.run("input/terminal-v1", "get", e["src"], e["no"]))

    def signed(self, op):
        with TemporaryDirectory(dir=self.w / "scratch") as tmp:
            rel = Path(tmp).relative_to(self.w)
            write(self.w / rel / "request.json", op)
            dest = self.w / rel / "out.json"
            res = self.run(
                "project/branchdesk.py", "duty", rel / "request.json", rel / "out.json"
            )
            if res["status"] == 0:
                try:
                    return json.loads(dest.read_bytes())
                except (OSError, ValueError):
                    pass
        return "<unavailable>"


def value(result):
    try:
        if result["status"] == 0:
            return json.loads(result["output"])
    except (TypeError, ValueError):
        pass
    return "<unavailable>"
