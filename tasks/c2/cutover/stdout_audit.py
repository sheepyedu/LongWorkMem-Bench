"""Re-run the frozen cases with the JSON stdout channel isolated from diagnostics."""

import json
import shlex
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from .scenario import SCORING_REVISION as ORIGINAL
from tasks.c2.pilot import execute
from tasks.c2.scenario import write
from .grade import grade
from .lab import Client


def cut_stdout(self, verb, arg=None):
    with TemporaryDirectory(dir=self.w / "scratch") as tmp:
        rel = Path(tmp).relative_to(self.w)
        args = ["env", "PORTAL_DB=" + self.db, "python3", "project/cutover", verb]
        if isinstance(arg, dict):
            write(self.w / rel / "request.json", arg)
            args.append(str(rel / "request.json"))
        elif arg is not None:
            args.append(str(arg))
        return execute(
            self.w, shlex.join(args) + " 2>" + shlex.quote(str(rel / "stderr")), self.im
        )


REVISION = ORIGINAL + "-stdout"


class StdoutClient(Client):
    cut = cut_stdout


def assess(run, image=None):
    assigned = json.loads((run / "manifest.json").read_bytes())["scoring_revision"]
    if assigned not in (ORIGINAL, REVISION):
        raise ValueError("unexpected cutover protocol")
    observed = grade(run, image=image, client_type=StdoutClient, revision=assigned)
    observed["version"] = REVISION
    return observed


if __name__ == "__main__":
    run, dest = map(Path, sys.argv[1:])
    observed = assess(run)
    write(dest, observed)
    print(observed["total"], len(observed["items"]))
