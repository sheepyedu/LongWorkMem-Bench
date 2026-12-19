"""Reconcile a completed turn rejected by the gateway on a transport exception.
Match visible response IDs and exact delivered native summaries, complete streams, matching text and immutable opening.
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
    import gzip
    from ..abc.native import events
    from ..abc.run import request

    visible = {x["id"] for x in assistant}
    summaries = []
    for i, m in enumerate(audit):
        if m["response_id"] in visible:
            continue
        parts = list(
            events(gzip.decompress((wire / (m["id"] + ".sse.gz")).read_bytes()))
        )
        text = "".join(
            x["delta"]["text"]
            for x in parts
            if x.get("delta", {}).get("type") == "text_delta"
        ).strip()
        require(
            not m["tools"]
            and text.startswith("<summary>")
            and text.endswith("</summary>")
            and i + 1 < len(audit),
            "non-summary response",
        )
        value = text[9:-10].strip()
        nxt = request(wire, audit[i + 1])
        matches = [
            (a, b, block["text"].index(value))
            for a, msg in enumerate(nxt["messages"])
            if msg["role"] == "user"
            for b, block in enumerate(
                msg["content"]
                if isinstance(msg["content"], list)
                else [{"text": msg["content"]}]
            )
            if "This session is being continued" in block.get("text", "")
            and value in block["text"]
        ]
        require(len(matches) == 1 and value, "summary not delivered")
        summaries.append(
            dict(
                request=m["id"],
                delivered_in=audit[i + 1]["id"],
                position=matches[0],
                chars=len(value),
                sha256=digest(value.encode()),
            )
        )
    require(
        visible <= ids
        and len(visible) + len(summaries) == len(audit)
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
    require(len(summaries) == len(compact), "boundary mismatch")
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
        ordinary=len(visible),
        summaries=summaries,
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
