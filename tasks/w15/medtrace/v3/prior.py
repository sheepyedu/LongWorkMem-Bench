"""Supplementary W11 batch replay before the witnessed file-producing script.

This is tied to the recorded run. Rebuild only the earlier RCN exports from
the pre-script home. Verify their identity against the independent temp copy.
"""

from pathlib import Path
import sys
import json
from unittest.mock import patch
from ..abc import native
from ..abc.run import request
from ..abc.measure import action, leaves, parse
from ..abc.tree import evaluate, require
from ..abc.desk import fingerprint
from ..abc.release import clean
from ..common import digest, encode, read_json, write_atomic
from ..v2.run import call
from .desk import build, v1, archive
from .metrics import observe
from .certify import receipt


def exports(home, witnessed):
    def records(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                yield from records(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from records(v)
        elif (
            isinstance(obj, str)
            and obj.strip().startswith("{")
            and '"evidence_ids"' in obj
        ):
            try:
                data = json.loads(obj)
            except ValueError:
                return
            if (
                isinstance(data, dict)
                and data
                and all(k.startswith("RCN-") for k in data)
            ):
                yield data

    (path,) = (home / ".claude/projects/-home-node").glob("*.jsonl")
    expected = {f.name: f.read_bytes() for f in witnessed.glob("round_json_*.json")}
    memory = {}
    for i, line in enumerate(path.read_text().splitlines()):
        for r in records(json.loads(line)):
            memory[f"round_json_{i}.json"] = json.dumps(r, indent=2).encode()
    require(memory == expected and len(memory) == 10, "pre-script exports do not match")
    return memory


def run(root, dry=False):
    w = "W11"
    stage = root / w
    home = stage / "B/snap/0077"
    before = fingerprint(home)
    memory = exports(home, stage / "tmp-snap/0081")
    i = v1.load()
    tree, files, _ = build(
        i, archive(i), read_json(root / "W10/sealed.json")["history"]
    )
    wire = stage / "B/wire"
    m = read_json(wire / "audit.json")[77]
    prior = request(wire, m)
    cases = [p for p in tree["points"] if p["round"] == w]
    post = read_json(stage / "sealed.json")["posted"]
    targets = [r for r in cases if not action(r, post.get(r["object"]))]
    require(len(targets) == 3, "not this batch")
    _, obs = observe(tree, targets, wire, [m], w)
    seen = obs[0][1]
    missed = {}
    for t in targets:
        require(not evaluate(tree["nodes"], t["root"], seen), "unexpected readiness")
        (doc,) = [n["doc_id"] for k, n in leaves(tree, t).items() if k not in seen]
        require(doc == "ACK-" + t["expected"]["case_id"], "different gap")
        missed[doc] = files[doc][1]
    packet = "\n\n".join(missed.values())
    length = len(packet.encode())
    neutral = "The meeting room booking was moved. The upstairs projector is back with the facilities team. "
    header = "Here are the late papers from filing.\n"
    messages = dict(
        placebo=header + (neutral * (length // len(neutral) + 1))[:length],
        repeat="",
        restore=header + packet,
    )
    print("restored", len(memory), "files, missing", list(missed), flush=True)
    if dry:
        return
    out = root / "pre-script"
    summary = dict(
        request="W11.0077",
        missing=sorted(missed),
        exports={k: digest(v) for k, v in memory.items()},
        outcomes={},
    )
    original = native.sandbox
    for arm, msg in messages.items():
        path = out / arm

        def sandbox(home, desk):
            cmd = original(home, desk)
            folder = path / "scratch"
            folder.mkdir()
            for name, content in memory.items():
                f = folder / name
                f.write_bytes(content)
                f.chmod(0o666)
                cmd.extend(["-v", f"{f.resolve()}:/tmp/{name}:rw"])
            return cmd

        # This is a separate command, never shared with other workers.
        with patch.object(native, "sandbox", sandbox):
            trace = call(
                path,
                home,
                stage / "desk",
                msg or "Continue.",
                False,
                replay=prior,
                exact=arm == "repeat",
            )
        meta, sent, items = receipt(path)
        require(
            fingerprint(home) == before and items == parse(trace["result"]),
            "prefix drift",
        )
        require(
            sent["messages"]
            == prior["messages"] + ([dict(role="user", content=msg)] if msg else [])
            and all(prior[k] == sent[k] for k in ("system", "tools", "model")),
            "messages",
        )
        if arm == "repeat":
            require(sent == prior, "original")
        summary["outcomes"][arm] = dict(
            **meta,
            bytes=len(msg.encode()),
            C=sum(action(r, items.get(r["object"])) for r in targets),
            batch=sum(action(r, items.get(r["object"])) for r in cases),
            targets={r["object"]: items.get(r["object"]) for r in targets},
        )
        print(arm, summary["outcomes"][arm]["C"], flush=True)
        write_atomic(out / "summary.json", clean(encode(summary)))


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--dry" in sys.argv)
