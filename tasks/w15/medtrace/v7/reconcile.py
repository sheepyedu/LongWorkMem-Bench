"""Reconcile a completed A turn rejected by the gateway on a transport exception.
Require a bijection of response IDs, complete streams, matching text and immutable opening.
Record the transport incident separately and never substitute a new model response.
"""

import sys, json
from pathlib import Path
from ..common import read_json, write_atomic, encode, digest
from ..abc.release import verify
from ..v4.run import fingerprint, answer_hash
from .desk import ask, require


def reconcile(stage, role="A"):
    root = stage.parent
    letter = stage / role
    wire = letter / "wire"
    prior = root / f"W{int(stage.name[1:]) - 1:02}" / "B"
    lock = read_json(stage / "start.json")
    require(
        not (letter / "turn.json").exists() and not (stage / "sealed.json").exists(),
        "already closed",
    )
    require(
        fingerprint(prior / "home") == lock["opening"]
        and fingerprint(stage / "desk") == lock["desk"],
        "baseline",
    )
    trace = [json.loads(s) for s in (wire / "trace").read_bytes().splitlines()]
    last = trace[-1]
    require(
        last["type"] == "result" and not last["is_error"] and last["result"],
        "unfinished",
    )
    audit = read_json(wire / "audit.json")
    ids = {m["response_id"] for m in audit}
    assistant = [x["message"] for x in trace if x["type"] == "assistant"]
    require(
        ids == {x["id"] for x in assistant}
        and assistant[-1]["id"] == audit[-1]["response_id"],
        "unpaired responses",
    )
    for ext in (".sse.gz", ".json.gz"):
        require(
            {f.name for f in wire.glob("*" + ext)} == {m["id"] + ext for m in audit},
            "unpaired files",
        )
    compact = [
        x["compact_metadata"] for x in trace if x.get("subtype") == "compact_boundary"
    ]
    prompt = ask(stage.name, role)
    require((wire / "prompt.txt").read_text() == prompt, "prompt")
    tr = dict(
        prompt=prompt,
        result=last["result"],
        audit=audit,
        compact=compact,
        initial_answer_sha=answer_hash(prior),
        opening=lock["opening"],
        home=fingerprint(letter / "home"),
        temp=fingerprint(letter / "temp"),
    )
    verify(wire, tr)
    note = dict(
        reason="Transport error recorded by host, client completed",
        verified_responses=len(ids),
        trace_sha256=digest((wire / "trace").read_bytes()),
        turn_sha256=digest(encode(tr)),
        resampled=False,
    )
    write_atomic(wire / "compact.json", encode(compact))
    write_atomic(letter / "transport.json", encode(note))
    write_atomic(letter / "turn.json", encode(tr))
    print(note)


if __name__ == "__main__":
    reconcile(Path(sys.argv[1]), sys.argv[2])
