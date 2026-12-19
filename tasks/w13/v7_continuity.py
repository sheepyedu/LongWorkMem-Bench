"""Post-run transport audit of W12 only. Never make a request or synthesize a result."""

if __name__ == "__main__":
    import ds1017

    ds1017.pin()
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from wallguard.abc_client import digest, fingerprint, read_jsonl
from wallguard.experiment import load, save, compact, inputs
from wallguard.audit import wire as strict_wire, require
from wallguard.session import replay
from abc_v7.desk import session


def events(path):
    return [
        json.loads(line[5:])
        for line in path.read_bytes().splitlines()
        if line.startswith(b"data:") and line[5:].strip().startswith(b"{")
    ]


def receipts(b, blind=True):
    directory = b / "wire"
    index = read_jsonl(directory / "requests.jsonl")
    actions = read_jsonl(b / "tools.jsonl")
    stream = read_jsonl(b / "stream.jsonl")
    require(
        stream[-1]["type"] == "result" and not stream[-1]["is_error"],
        "no completed turn",
    )
    messages = [a["message"] for a in stream if a["type"] == "assistant"]
    rejected = read_jsonl(directory / "rejections.jsonl")
    require(
        rejected and all(x["message"] == "TimeoutError" for x in rejected),
        "unexpected transport event",
    )
    missing = {}
    for i, rec in enumerate(index):
        k = rec["number"]
        response = directory / (k + ".response")
        if not response.exists():
            following = index[i + 1]["number"]
            h = digest(directory / (k + ".request.json"))
            require(
                not (directory / (k + ".metadata.json")).exists()
                and h == digest(directory / (following + ".request.json"))
                and not any(a["request"] == k for a in actions),
                "unanswered request changed",
            )
            missing[k] = dict(
                id=k,
                timeout=True,
                status=None,
                retry=following,
                identical=True,
                sha256=h,
            )
            continue
        if load(directory / (k + ".metadata.json"))["status"] == 429:
            continue
        es = events(response)
        if es and es[-1]["type"] == "message_stop":
            continue
        request = inputs(b, k)
        following = index[i + 1]["number"]
        nxt = inputs(b, following)
        identical = request == nxt
        if not identical:
            from copy import deepcopy

            x = deepcopy(nxt)
            reminder = x["messages"][-1]["content"].pop()
            require(
                "Your response above was cut off mid-stream." in reminder["text"],
                "no native reminder",
            )
            for y in (request, x):
                for c in y["messages"][-1]["content"]:
                    c.pop("cache_control", None)
            require(request == x, "business context changed")
        require(not any(a["request"] == k for a in actions), "partial call executed")
        blocks = [
            c["type"]
            for m in messages
            if m["id"] == es[0]["message"]["id"]
            for c in m["content"]
        ]
        require(set(blocks) <= {"thinking"}, "partial action received")
        require(es[0]["message"]["model"] == request["model"], "model mismatch")
        missing[k] = dict(
            id=k,
            timeout=True,
            status=200,
            retry=following,
            identical=identical,
            partial_blocks=blocks,
            sha256=digest(directory / (k + ".request.json")),
            response_sha256=digest(response),
        )
    require(
        len(missing) == len(rejected),
        "timeout count",
    )
    with TemporaryDirectory() as tmp:
        folder = Path(tmp) / "wire"
        folder.mkdir()
        for f in directory.iterdir():
            if f.name != "requests.jsonl":
                (folder / f.name).symlink_to(f.resolve())
        (folder / "requests.jsonl").write_text(
            "".join(json.dumps(a) + "\n" for a in index if a["number"] not in missing)
        )
        # The original validator checks each completed response, including blind prompts.
        complete = strict_wire(Path(tmp), blind)
    by = {x["id"]: x for x in complete}
    by.update(missing)
    return [by[x["number"]] for x in index]


def audited(b, blind=False):
    if (b / "timeout-review.json").is_file():
        calls = receipts(b, blind)
        require(
            calls == load(b / "timeout-review.json")["receipts"], "changed receipts"
        )
        return calls
    return strict_wire(b, blind)


def install():
    import abc_v7.audit as audit

    audit.wire = audited


def recover(root):
    w = root / "W12"
    b = w / "B"
    assert not (b / "seal.json").exists()
    calls = receipts(b)
    hist = root / "W11/B"
    sa = load(w / "A/seal.json")
    start = load(w / "opening.json")["data"]
    assert fingerprint(hist / "data") == start == sa["start"]
    log = read_jsonl(b / "stream.jsonl")
    sid = load(hist / "seal.json")["sid"]
    assert log[-1]["session_id"] == sid
    tools = read_jsonl(b / "tools.jsonl")
    submitted = [x["request"] for x in tools if x["result"].get("status") == "accepted"]
    assert len(submitted) == 1
    sub = submitted[0]
    before = b / "before"
    last = load(before / calls[-1]["id"] / "journal.json")
    assert last[-1]["event"] == "commit" and last[-1]["round"] == 12
    assert last[:-1] == load(before / sub / "journal.json") and last[:-2] == load(
        hist / "journal.json"
    )
    s = replay(session, last)
    assert s.phase == "committed"
    # Inspect the original file prior to submission, and the accepted service ledger.
    path = "data/write/decisions/round_12_commit.json"
    content = digest(before / sub / path)
    assert content == digest(b / path)
    t = replay(session, last[:-1])
    t.submit((before / sub / path).read_bytes())
    assert t.events == s.events
    # Commit bytes first appear in the snapshot after this exact shell call.
    cuts = [x["id"] for x in calls if x["id"] <= sub]
    changes = [
        a
        for a, bid in zip(cuts, cuts[1:])
        if not (before / a / path).exists()
        and (before / bid / path).exists()
        and digest(before / bid / path) == content
    ]
    assert len(changes) == 1
    written = changes[0]
    assert any(x["request"] == written and x["tool"] == "shell" for x in tools)
    assert all(digest(before / i / path) == content for i in cuts if i > written)
    assert any(
        z.get("type") == "tool_result" and "accepted" in str(z)
        for z in inputs(b, calls[-1]["id"])["messages"][-1]["content"]
    )
    s.advance()
    review = dict(
        receipts=calls,
        original_client_success=True,
        accepted=sub,
        matching_commit_sha256=content,
        automatic_only=True,
        terminal=digest(b / "stream.jsonl"),
    )
    save(b / "timeout-review.json", review)
    save(b / "journal.json", s.events)
    save(
        b / "seal.json",
        dict(
            sid=sid,
            wire=calls,
            submit=sub,
            write=written,
            intake="accepted",
            transport_recovery=False,
            posthoc_continuity=True,
            start=start,
            fingerprint=fingerprint(b / "data"),
            compressed=compact(b),
        ),
    )
    print(root.name, sub, written, len(calls), "accepted")


if __name__ == "__main__":
    import sys

    recover(Path(sys.argv[1]))


def traffic(root):
    """Public accounting covers every recorded native and intervention attempt."""
    from collections import Counter

    totals = Counter()
    incidents = []
    for directory in sorted(root.glob("W??/**/wire")):
        if not (directory / "requests.jsonl").is_file():
            continue
        label = directory.parent.relative_to(root)
        stage = label.parts[1]
        records = read_jsonl(directory / "requests.jsonl")
        for rec in records:
            k = rec["number"]
            req = directory / (k + ".request.json")
            response = directory / (k + ".response")
            meta = directory / (k + ".metadata.json")
            code = load(meta)["status"] if meta.exists() else None
            if code is not None:
                require(digest(req) == load(meta)["request_sha256"], "request drift")
            if code == 200:
                e = events(response)
                status = (
                    "complete" if e and e[-1]["type"] == "message_stop" else "partial"
                )
            else:
                status = str(code) if code else "no_headers"
            totals[(stage, status)] += 1
            if status != "complete":
                incidents.append(
                    dict(
                        branch=str(label),
                        id=k,
                        status=status,
                        sha256=digest(req),
                        response_sha256=digest(response)
                        if response.is_file()
                        else None,
                    )
                )
    return dict(
        by_stage={
            s: dict((k, n) for (i, k), n in sorted(totals.items()) if s == i)
            for s in sorted(set(k for k, _ in totals))
        },
        incidents=incidents,
        total=sum(totals.values()),
        continuity={
            p.parents[1].name: load(p) for p in root.glob("W??/B/timeout-review.json")
        },
    )
