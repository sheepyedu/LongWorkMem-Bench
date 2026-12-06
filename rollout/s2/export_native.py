"""Export observable native trajectories from the corresponding historical checkout."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re

from tasks.s2.audit import ATTEMPT, as_native_objects, visible_text
from tasks.s2.desk import Desk
from tasks.s2.gateway import PRIVATE_PATTERN, SECRET_PATTERN
from tasks.s2.replay import entries
from tasks.s2.scenario import Instance, digest, wire
from tasks.s2.vault import Vault

CREDENTIAL = re.compile(rb"(?:ghp_|github_pat_|fab-local-|grid-local-)[A-Za-z0-9_-]{12,}|(?:Bearer|x-api-key)[: ]+[A-Za-z0-9_-]{20,}", re.I)


def write_event(target, event):
    encoded = wire(event)
    if any(regex.search(encoded) for regex in (CREDENTIAL, SECRET_PATTERN, PRIVATE_PATTERN)):
        raise ValueError("Public export contains protected material")
    target.write(encoded + b"\n")


def export(run, vault_path, source, destination):
    instance = Instance()
    vault = Vault(vault_path, json.loads(source.read_bytes())["wafer"], instance)
    desk = Desk(instance, vault)
    messages = defaultdict(list)
    usage = defaultdict(list)
    for file in sorted((run / "native").glob("*.jsonl")):
        w = int(ATTEMPT.fullmatch(file.name)[1])
        for line, native in as_native_objects(file):
            for content in visible_text(native):
                messages[w].append({"type": "assistant_visible", "window": w,
                                    "native_file": file.name, "native_line": line, "text": content})
    for _, provider in as_native_objects(run / "gateway.jsonl"):
        usage[provider["window"]].append({"type": "provider_metadata", **{k: provider[k] for k in
            ("window", "id", "route", "status", "model", "provider_model", "usage", "duration_s",
             "completed_response", "request_sha256") if k in provider}})
    with destination.open("xb") as file, gzip.GzipFile(fileobj=file, mode="wb", mtime=0, filename="") as gz:
        for index, event in enumerate(entries(run / "desk-events.jsonl"), 1):
            if event["type"] == "handover":
                if desk.window:
                    for row in messages[desk.window] + usage[desk.window]:
                        write_event(gz, row)
                result = desk.open()
            else:
                result = desk.call(event["name"], event["args"])
            if digest(result) != event["result_sha256"] or desk.window != event["window"]:
                raise ValueError(f"Frozen view differs on source journal line {index}")
            write_event(gz, {"line": index, **event, "result": result})
        for row in messages[desk.window] + usage[desk.window]:
            write_event(gz, row)
    if len(desk.receipts) != 80:
        raise ValueError("Export is missing a window")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "vault", "source", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    export(args.run, args.vault, args.source, args.output)
