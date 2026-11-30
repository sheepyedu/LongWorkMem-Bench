"""Publish a redacted business transcript and replayable evidence after a W2 trial."""

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import tarfile
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from .audit import audit
from .grade import grade
from .pilot import IMAGE


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(data):
    if re.search(
        rb"\bsk-[A-Za-z0-9_-]{16,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|Bearer [A-Za-z0-9_.-]{20,}|/Users/mac/",
        data,
    ):
        raise ValueError("Sensitive field in public evidence")


def csv_file(path, header, rows):
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def publish(run, destination, image):
    result = grade(run, image)
    raw = json.loads((run / "grade.json").read_text())
    # 1.1 checks explicit routing, issuance order and exact receipt IDs. Never silently replace a live score.
    if result != raw:
        allowed = {
            ("w2-score/1", "w2-score/1.1"): {"packet", "notice"},
            ("w2-framework-score/2", "w2-framework-score/2.1"): {
                "capacity",
                "optimum",
                "recalculate",
                "repair",
            },
        }.get((raw.get("version"), result.get("version")))
        if allowed is None:
            raise ValueError("Unrecognized live/replay score revisions")
        if len(raw["atoms"]) != len(result["atoms"]):
            raise ValueError("Checkpoint count changed")
        for a, b in zip(raw["atoms"], result["atoms"], strict=True):
            if (a["group"], a["component"], a["case"], a["maximum"]) != (
                b["group"],
                b["component"],
                b["case"],
                b["maximum"],
            ) or (a != b and a["component"] not in allowed):
                raise ValueError(
                    "Unexpected replay change outside the published correction"
                )
    meta = json.loads((run / "manifest.json").read_text())
    codex = meta.get("harness") == "codex-app-server"
    if codex:
        from .codex_audit import audit as codex_audit, public_transcript

        review = codex_audit(run, meta)
    else:
        review = audit(run)
    destination.mkdir(parents=True, exist_ok=False)
    if raw != result:
        save(destination / "grade-as-run.json", raw)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        tr = root / "trace"
        tr.mkdir()
        meta.pop("session")
        save(root / "manifest.json", meta)
        shutil.copy(run / "desk.json", root)
        shutil.copytree(run / "snapshots", root / "snapshots")
        if (run / "payloads").is_dir():
            shutil.copytree(run / "payloads", root / "payloads")
        # Preserve participant-authored handovers without packaging the CLI/Calc home cache.
        notes = run / "work/notes"
        if notes.is_dir():
            for n in sorted(notes.rglob("*")):
                rel = n.relative_to(notes)
                if (
                    n.is_file()
                    and not n.is_symlink()
                    and not any(part.startswith(".") for part in rel.parts)
                ):
                    out = root / "notes" / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(n, out)
        for t in range(1, 11 if meta.get("edition") == 6 else 9):
            for name in [f"desk-{t}.json", f"prompt-{t}.txt"]:
                shutil.copy(run / "trace" / name, tr / name)
            if codex:
                with (tr / f"turn-{t}.jsonl").open("w") as out:
                    public_transcript(run, t, out)
                continue
            shutil.copy(run / "trace" / f"tools-{t}.jsonl", tr)
            with (tr / f"turn-{t}.jsonl").open("w") as out:
                for line in (
                    (run / "trace" / f"turn-{t}.jsonl").read_text().splitlines()
                ):
                    event = json.loads(line)
                    kind = event["type"]
                    if kind in ("user", "assistant"):
                        blocks = [
                            b
                            for b in event.get("message", {}).get("content", [])
                            if isinstance(b, dict)
                            and b["type"] in ("text", "tool_use", "tool_result")
                        ]
                        if blocks:
                            print(
                                json.dumps(
                                    {"type": kind, "content": blocks},
                                    ensure_ascii=False,
                                ),
                                file=out,
                            )
                    elif kind == "result":
                        print(
                            json.dumps(
                                {
                                    "type": kind,
                                    "result": event.get("result"),
                                    "is_error": event.get("is_error"),
                                },
                                ensure_ascii=False,
                            ),
                            file=out,
                        )
                    elif event.get("subtype") in ("init", "compact_boundary"):
                        print(
                            json.dumps(
                                {
                                    "type": "system",
                                    "subtype": event["subtype"],
                                    "tools": event.get("tools", []),
                                }
                            ),
                            file=out,
                        )
        with tarfile.open(destination / "replay.tar.xz", "w:xz", preset=4) as tar:
            # The same read-only custody copies may appear in ten consecutive snapshots.
            # Store their bytes once in the tar while retaining every original pathname.
            archived = {}
            for f in sorted(root.rglob("*")):
                if f.is_symlink():
                    raise ValueError("Unexpected archive link")
                if f.is_file():
                    data = f.read_bytes()
                    if meta.get("edition") == 6:
                        digest = hashlib.sha256(data).digest()
                        relative = f.relative_to(root).as_posix()
                        if digest in archived:
                            info = tar.gettarinfo(str(f), arcname=relative)
                            info.type = tarfile.LNKTYPE
                            info.linkname = archived[digest]
                            info.size = 0
                            tar.addfile(info)
                            continue
                        archived[digest] = relative
                    check(data)
                    if data.startswith(b"PK\x03\x04"):
                        try:
                            with ZipFile(io.BytesIO(data)) as z:
                                if sum(m.file_size for m in z.infolist()) > 64_000_000:
                                    raise ValueError(
                                        "Public archive member exceeds inspection limit"
                                    )
                                for info in z.infolist():
                                    check(z.read(info))
                        except BadZipFile:
                            # Preserve a malformed participant submission byte for byte.
                            pass
                tar.add(f, arcname=f.relative_to(root), recursive=False)
    if codex:
        fields = [
            "inputTokens",
            "cachedInputTokens",
            "outputTokens",
            "reasoningOutputTokens",
            "totalTokens",
        ]
        csv_file(
            destination / "usage-by-turn.csv",
            ["turn", *fields],
            [
                [r["turn"], *((r["usage"] or {}).get(k) for k in fields)]
                for r in review["rounds"]
            ],
        )
    else:
        records = review.pop("attempts")
        fields = ["attempt", "turn", "status", "failure", "input", "cached", "output"]
        csv_file(
            destination / "requests.csv",
            fields,
            [[r[k] for k in fields] for r in records],
        )
    save(destination / "grade.json", result)
    save(destination / "audit.json", review)
    csv_file(
        destination / "checkpoints.csv",
        [
            "group",
            "component",
            "case",
            "evidence",
            "expected",
            "observed",
            "maximum",
            "earned",
        ],
        [
            [
                a["group"],
                a["component"],
                a["case"],
                a["evidence"],
                json.dumps(a["expected"]),
                json.dumps(a["observed"]),
                a["maximum"],
                a["earned"],
            ]
            for a in result["atoms"]
        ],
    )
    for p in destination.iterdir():
        if p.suffix != ".xz":
            check(p.read_bytes())
    (destination / "SHA256SUMS").write_text(
        "".join(
            sha(p) + "  " + p.name + "\n"
            for p in sorted(destination.iterdir())
            if p.name != "SHA256SUMS"
        )
    )


def replay(bundle, shared, image, *, current_score=False, review_ranks=False):
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        h, n = line.split("  ", 1)
        if Path(n).name != n or sha(bundle / n) != h:
            raise ValueError("Evidence checksum mismatch")
    with tempfile.TemporaryDirectory(dir=shared) as td:
        run = Path(td) / "run"
        run.mkdir()
        with tarfile.open(bundle / "replay.tar.xz") as tar:
            tar.extractall(run, filter="data")
        observed = grade(run, image)
        if observed != json.loads((bundle / "grade.json").read_text()):
            raise ValueError("Frozen atom comparison differs")
        if review_ranks:
            if json.loads((run / "manifest.json").read_text()).get("edition") != 6:
                raise ValueError("Rank review applies to the performance edition")
            return grade(run, image, review_ranks=True)
        if current_score:
            from .credit_grade import VERSION

            if json.loads((run / "manifest.json").read_text()).get("edition") != 2:
                raise ValueError("Framework scoring requires the framework edition")
            return grade(run, image, framework_version=VERSION)
    return observed["total"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["publish", "replay", "rescore", "review-ranks"])
    p.add_argument("source", type=Path)
    p.add_argument(
        "destination",
        type=Path,
        help="New bundle path for publish, Docker-shared temporary parent for replay",
    )
    p.add_argument("--image", default=IMAGE)
    args = p.parse_args()
    if args.mode == "publish":
        publish(args.source, args.destination, args.image)
    elif args.mode == "review-ranks":
        print(
            json.dumps(
                replay(args.source, args.destination, args.image, review_ranks=True)
            )
        )
    elif args.mode == "rescore":
        print(
            json.dumps(
                replay(args.source, args.destination, args.image, current_score=True),
                indent=2,
            )
        )
    else:
        print(replay(args.source, args.destination, args.image))
