"""Produce the release admission record using the unit suite, two OCI roles and native fixture."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from .audit import audit
from .calibrate import certify
from .native import run
from .oci import Arena, source_hash
from .paddock import TOOLS
from .provider import public_check
from .vault import compact


def check(runtime, images, vault, dest):
    certify(vault, dest, images, runtime)
    with (dest / "unit-tests.log").open("x") as log:
        subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-v", "-s", "tasks/s14/tests", "-t", "."],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    with Arena(runtime, images, vault, dest / "boundary") as a:
        a.open_seat()
        canary = (a.private / "referee-canary").read_bytes()
        unknown = a.call("read_record", {"record_id": "unissued"})
        denied = [
            a.call("read_record", {"record_id": "RG-13-001"}) == unknown,
            not a.call("compare_runs", {"record_ids": ["RG-01-001", "RG-13-001"]})["ok"],
            not a.call("query_database", {"table": "sqlite_master"})["ok"],
            not a.call("grade", {})["ok"],
            not a.call("notes", {"op": "read", "name": "/private/referee-canary"})["ok"],
        ]
        if not all(denied) or not all(a.inspection.values()):
            raise ValueError("Role boundary failed.")
        public_check(
            (a.private / "calls.jsonl")
            .read_bytes()
            .replace(b"/private/referee-canary", b"requested marker"),
            canary,
        )
    fixture = dest / "native-fixture"
    result = run(runtime, images, vault, fixture, fake=True)
    audited = audit(fixture)
    if (
        not result["wire_fixture"]
        or audited["wire"]["request_count"] != 4
        or audited["native_calls"] != 3
        or len(audited["invalid"]) != 1
        or "This handover is sealed." not in audited["invalid"][0]["error"]
        or audited["tool_use"] != {"status_board": 1, "submit_decision": 2}
    ):
        raise ValueError("Native fixture did not deliver the same fleet reading through MCP.")
    cert = json.loads((dest / "certificate.json").read_text())
    record = dict(
        source=source_hash(),
        images=cert["images"],
        unit_tests=True,
        wire_fixture=True,
        isolated_controls=True,
        negative_controls=denied,
        kernel_probes=a.inspection,
        external_requests=0,
        wire_request_count=4,
        wire_tool_names=[r["name"] for r in TOOLS],
    )
    (dest / "acceptance.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("runtime", "images", "vault", "dest"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    print(compact(check(**vars(args))))
