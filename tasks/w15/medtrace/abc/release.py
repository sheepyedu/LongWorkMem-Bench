"""Verify the private event stream and export an allowlisted view for the reader."""

import gzip
import json
import re
import sys
from pathlib import Path

from ..common import digest, encode, read_json, write_atomic
from .tree import OUT, WINDOWS, require, closure
from .native import MODEL, events
from .run import request
from .measure import observe, parse
from .replay import replay

SECRET = re.compile(
    rb"(?i)(?:sk-[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{22,}|bearer\s+[a-z0-9._-]{12,}|-{5}BEGIN [^\n]*PRIVATE KEY|(?:api[_-]?key|access[_-]?token|authorization)[\"']?\s*[:=]\s*[\"'][a-z0-9._-]{14,})"
)
FORBIDDEN = (
    b"Independent archival check",
    b"answers.json",
    b"evidence_tree.json",
    b"medtrace.abc",
    b"feedback_mode",
    b"oracle_score",
    b"qa_id",
)


def clean(raw):
    require(not SECRET.search(raw), "sensitive output")
    return raw


def verify(path, trace, visits=None, processed=None, docs=None, w=None):
    audit = trace["audit"]
    require(audit and audit == read_json(path / "audit.json"), "audit mismatch")
    seen = set()
    last = None
    hits = {}
    receipts = []
    for i, m in enumerate(audit):
        payload = request(path, m)
        require(
            m["id"] == f"{i:04}"
            and payload["model"] == MODEL
            and m["response_id"] not in seen,
            m["id"],
        )
        seen.add(m["response_id"])
        parts = list(
            events(gzip.decompress((path / (m["id"] + ".sse.gz")).read_bytes()))
        )
        start = next(x["message"] for x in parts if x["type"] == "message_start")
        require(
            start["model"] == MODEL
            and start["id"] == m["response_id"]
            and any(x["type"] == "message_stop" for x in parts),
            m["id"],
        )
        receipts.append(
            {
                **{
                    k: m[k]
                    for k in ("id", "sha256", "model", "started", "usage", "tools")
                },
                "response_hash": digest(encode(parts)),
            }
        )
        if docs is not None:
            body = clean(encode(payload["messages"]))
            require(
                not any(s in body for s in FORBIDDEN), (w, m["id"], "blind boundary")
            )
            hits = observe(
                payload,
                docs,
                w + "." + m["id"],
                w,
                visits,
                processed,
                final=i == len(audit) - 1,
            )
        last = parts
    if "result" in trace:
        answer = "".join(
            x["delta"]["text"]
            for x in last
            if x["type"] == "content_block_delta" and x["delta"]["type"] == "text_delta"
        )
        require(answer.strip() == trace["result"].strip(), "receipt text " + str(path))
    retries = path / "retries.log"
    return (
        dict(
            requests=receipts,
            compact=trace["compact"],
            retries=len(retries.read_text().splitlines()) if retries.exists() else 0,
        ),
        hits,
    )


def release(root, target):
    rows = [json.loads(s) for s in (root / "paired.jsonl").read_text().splitlines()]
    scores = replay(rows)
    windows = {}
    visits = {}
    processed = set()
    tree = read_json(OUT / "evidence_tree.json")
    docs = {k: n for k, n in tree["nodes"].items() if "doc_id" in n}
    qa = read_json(OUT / "qa.json")
    for w in WINDOWS:
        path = root / w
        main = read_json(path / "main.json")
        branch = read_json(path / "answers.json")
        frozen = read_json(path / "sealed.json")
        require(branch["before"] == branch["after"], w)
        docs.update({k: n for k, n in frozen["nodes"].items() if "doc_id" in n})
        visible = {
            k: n
            for k, n in docs.items()
            if not n["doc_id"].startswith("ACK-")
            or (path / "desk" / n["path"]).exists()
            and digest((path / "desk" / n["path"]).read_bytes()) == n["sha256"]
        }
        b, hits = verify(path / "B", main, visits, processed, visible, w)
        a, _ = verify(path / "A", branch)
        cf = {}
        for r in (r for r in rows if r["round"] == w):
            key = r["object"]
            require(
                r["submission"] == parse(main["result"]).get(key)
                and r["answer"] == branch["answers"][key],
                key,
            )
            for k in closure(frozen["nodes"], r["root"]):
                if k in frozen["nodes"] and "doc_id" in frozen["nodes"][k]:
                    require(
                        hits.get(k) == r["context"].get(k)
                        and visits.get(k) == r["accesses"].get(k),
                        k,
                    )
            if "intervention" in r:
                mode = r["intervention"]["mode"]
                base = path / ("CF-" + key.replace("/", "_"))
                output = read_json(base / "result.json")
                cf[key], _ = verify(base / mode, output)
                answer = parse(output["result"])
                require(r["intervention"]["answer"] == answer.get(key, answer), key)
                prompt = (base / mode / "prompt.txt").read_text()
                cf[key]["prompt"] = prompt
                if mode == "CF1":
                    sent = request(base / mode, output["audit"][0])
                    original = request(path / "B", main["audit"][-1])
                    require(
                        sent["messages"]
                        == original["messages"] + [dict(role="user", content=prompt)],
                        key,
                    )
        windows[w] = dict(
            prompt=main["prompt"],
            A=a,
            B=b,
            cf=cf,
            nodes=frozen["nodes"],
            state=branch["before"],
            fork=branch["branch"],
            questions={
                p["object"]: qa[p["point_id"]]["question"] for p in frozen["rows"]
            },
        )
    for name, data in (
        ("summary.json", encode(scores)),
        ("paired.jsonl", b"".join(encode(r) for r in rows)),
        ("trajectory.json", encode(windows)),
    ):
        write_atomic(target / (root.name + "-" + name), clean(data))


if __name__ == "__main__":
    for path in sys.argv[2:]:
        release(Path(path), Path(sys.argv[1]))
