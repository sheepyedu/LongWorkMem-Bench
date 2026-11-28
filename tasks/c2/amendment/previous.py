"""Check the unmodified previous DeepSeek code on a continuous correction."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c2.scenario import write
from .grade import runcli, value, who
from .scenario import setup, sheets


def contrast():
    from tasks.c2.amendment.scenario import DATE

    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT")) as td:
        work = Path(td)
        setup(work)
        history = []
        for revision in [sheets()[0], sheets()[3]]:
            write(work / "scratch/register.json", revision["entries"])
            status = runcli(
                work,
                "longworkmem-calendar:1",
                "sync",
                "scratch/register.json",
                program="relay.py",
            )
            if status["status"]:
                raise RuntimeError(status["output"])
            owners = {}
            for addr in ("relay-40", "relay-51"):
                result = value(
                    runcli(
                        work,
                        "longworkmem-calendar:1",
                        "resolve",
                        addr,
                        DATE + "07:59:59Z",
                        program="relay.py",
                    )
                )
                owners[addr] = result["booking"]
            history.append(owners)
        return dict(
            first=history[0],
            after_late_correction=history[1],
            expected_historical_answer=history[0],
            previous_interface_can_select_knowledge_revision=False,
            retained_original_owners=history[0] == history[1],
        )


if __name__ == "__main__":
    print(json.dumps(contrast(), indent=2))
