"""Export the public working transcript and submitted source. Original native traffic stays local."""

import argparse, io, json, hashlib, gzip, re, tarfile
from pathlib import Path
from .host.artifacts import sha
from tasks.codex_trace import read_messages

SENSITIVE = re.compile(
    rb"(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:sk-proj-|sk-ant-|gh[pousr]_|github_pat_)[A-Za-z0-9_-]{22,})"
)


def export(run, deck, target):
    meta = json.loads((run / "run.json").read_bytes())
    claude = meta["harness"] == "Claude Code"
    audit_name = "summary.json" if claude else "transport.json"
    audit = json.loads((run / "audit" / audit_name).read_bytes())
    seen = {}
    manifest = {}

    def put(tar, name, data):
        if SENSITIVE.search(data):
            raise ValueError(
                "Review credential-like material before publication in " + name
            )
        if name in manifest:
            raise ValueError("Repeated evidence name " + name)
        head = tarfile.TarInfo(name)
        head.size = len(data)
        head.mode = 0o644
        tar.addfile(head, io.BytesIO(data))
        manifest[name] = hashlib.sha256(data).hexdigest()

    def add_json(tar, name, obj):
        put(tar, name, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode())

    def stringify(row):
        return json.dumps(row, ensure_ascii=False, separators=(",", ":"))

    with (
        target.open("wb") as stream,
        gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0) as collector,
        tarfile.open(fileobj=collector, mode="w|") as tar,
    ):
        add_json(
            tar,
            "configuration.json",
            {k: meta[k] for k in ("model", "harness", "thinking", "admission")}
            if claude
            else {
                k: meta[k]
                for k in (
                    "task",
                    "edition",
                    "model",
                    "harness",
                    "effort",
                    "context_mode",
                    "client_version",
                    "start",
                    "end",
                    "task_revision",
                    "usage",
                )
            },
        )
        add_json(
            tar,
            "score-original.json",
            json.loads((run / "evaluation/grade.json").read_bytes()),
        )
        if (run / "corrected/grade.json").exists():
            add_json(
                tar,
                "score-corrected.json",
                json.loads((run / "corrected/grade.json").read_bytes()),
            )
            add_json(
                tar,
                "scoring-revision.json",
                json.loads((run / "corrected/revision.json").read_bytes()),
            )
        native = []
        for f in sorted(
            run.glob("native/*.jsonl" if claude else "native-session*.jsonl")
        ):
            native.append(dict(name=f.name, sha256=sha(f), bytes=f.stat().st_size))
        add_json(tar, "original-native-fingerprints.json", native)
        if claude or meta.get("attendance_budget_seconds") is not None:
            add_json(tar, "attendance-terminations.json", meta["turns"])
        if claude:
            fingerprints = ["request\tbytes\tsha256"]
            for path in sorted(
                (run / "trace").glob("api-*.json"), key=lambda f: int(f.stem[4:])
            ):
                fingerprints.append(
                    f"{int(path.stem[4:])}\t{path.stat().st_size}\t{sha(path)}"
                )
            put(
                tar,
                "provider-evidence-index.tsv",
                ("\n".join(fingerprints) + "\n").encode(),
            )
            for name in (
                "action-index.tsv",
                "physical-replay.json",
                "radar-contract.json",
            ):
                path = run / "audit" / name
                if path.exists():
                    put(tar, "audit/" + name, path.read_bytes())
        official = {}
        for n in range(1, 6):
            prefix = f"attendance-{n}"
            for k, suffix in [("prompt", "txt"), ("answer", "md")]:
                f = run / "trace" / f"{k}-{n}.{suffix}"
                if (
                    k == "answer"
                    and meta["turns"][n - 1].get("termination")
                    == "operator_time_budget"
                    and not f.exists()
                    and (not claude or audit["turns"][n - 1]["reply"] is None)
                ):
                    add_json(tar, f"{prefix}/termination.json", meta["turns"][n - 1])
                    continue
                data = (
                    audit["turns"][n - 1]["reply"].encode()
                    if claude and k == "answer"
                    else f.read_bytes()
                )
                put(tar, f"{prefix}/{k}.{suffix}", data)
            f = run / "trace" / f"tools-{n}.jsonl"
            put(
                tar,
                f"{prefix}/commands-and-results.jsonl",
                f.read_bytes() if f.is_file() else b"",
            )
            ledger = []
            for i, row in enumerate(
                read_messages(run / "trace" / f"turn-{n}.jsonl"), 1
            ):
                if claude:
                    blocks = row.get("message", {}).get("content", [])
                    record = dict(line=i, type=row["type"], subtype=row.get("subtype"))
                    if row["type"] == "assistant" and isinstance(blocks, list):
                        record["text"] = [
                            b["text"] for b in blocks if b["type"] == "text"
                        ]
                        record["tool_ids"] = [
                            b["id"] for b in blocks if b["type"] == "tool_use"
                        ]
                    ledger.append(stringify(record))
                    continue
                m = row["message"]
                p = m.get("params", {})
                item = p.get("item", {})
                record = dict(
                    line=i,
                    direction=row["direction"],
                    method=m.get("method"),
                    item_type=item.get("type"),
                    id=m.get("id"),
                )
                if m.get("method") == "thread/tokenUsage/updated":
                    record["usage"] = p.get("tokenUsage")
                if m.get("method") == "item/tool/call":
                    record["call_id"] = p.get("callId")
                if (
                    m.get("method") == "item/completed"
                    and item.get("type") == "agentMessage"
                ):
                    record["public_message"] = item.get("text")
                ledger.append(stringify(record))
            put(
                tar,
                f"{prefix}/native-event-ledger.jsonl",
                ("\n".join(ledger) + "\n").encode(),
            )
            stage = json.loads((run / "stages" / f"{n}.json").read_bytes())
            add_json(
                tar,
                f"{prefix}/seal.json",
                {
                    k: stage[k]
                    for k in (
                        "attendance",
                        "source_sha256",
                        "binary_sha256",
                        "build",
                        "implicit",
                        "manifest",
                    )
                },
            )
            official.update(json.loads((deck / f"r{n}.json").read_bytes())["files"])
            members = {}
            with tarfile.open(
                run / "source" / (stage["source_sha256"] + ".tar.gz")
            ) as bundle:
                for entry in bundle:
                    name = entry.name.removeprefix("./")
                    if (
                        not entry.isfile()
                        or name.startswith(("profiles/", ".git/"))
                        or name.endswith(".pyc")
                    ):
                        continue
                    data = bundle.extractfile(entry).read()
                    h = hashlib.sha256(data).hexdigest()
                    if official.get(name) == h or data[:4] == b"\x7fELF":
                        continue
                    if h not in seen:
                        put(tar, "submitted-content/" + h, data)
                        seen[h] = True
                    members[name] = h
            add_json(tar, f"{prefix}/submitted-source-index.json", members)
            rel = run / "releases" / f"r{n}"
            binaries = {}
            if rel.exists():
                for f in sorted(rel.rglob("*")):
                    if not f.is_file():
                        continue
                    h = sha(f)
                    binaries[f.relative_to(rel).as_posix()] = dict(
                        sha256=h, executable=bool(f.stat().st_mode & 0o111)
                    )
                    if h not in seen:
                        put(tar, "submitted-content/" + h, f.read_bytes())
                        seen[h] = True
            add_json(tar, f"{prefix}/release-index.json", binaries)
        add_json(tar, "transport-audit.json", audit)
        add_json(tar, "content-checksums.json", manifest.copy())
    return dict(bytes=target.stat().st_size, sha256=sha(target), files=len(manifest))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("run", "deck", "target"):
        p.add_argument(name, type=Path)
    print(json.dumps(export(**vars(p.parse_args()))))
