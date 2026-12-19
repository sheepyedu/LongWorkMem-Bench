"""Native threshold fixture. No provider traffic or live data."""

from pathlib import Path
from io import BytesIO
import json, sys
from ..gateway import ArkReply
from ..session import read_events
from .gate import MODEL
from .run import Desk, disguise, Corpus, invoke


def boundary(root, exe, corpus, total):
    root.mkdir(parents=True)
    desk = Desk(disguise(Corpus.load(corpus)), root / "office", uid=65534)
    desk.open()
    calls = []

    def stub(raw):
        calls.append(json.loads(raw))
        reply = ArkReply(MODEL, total - 20 if len(calls) == 4 else 100)
        reply.terminal = True
        reply.usage = {"completion_tokens": 20}
        stream = [reply.start()]
        stream.extend(
            reply.text("text", "OK" if len(calls) < 5 else "<summary>Ready.</summary>")
        )
        return BytesIO(b"".join(stream + list(reply.finish())))

    home = prior = None
    for i in range(5):
        out = root / f"trial{i}"
        result = invoke(
            desk,
            out,
            exe,
            home,
            prior,
            transport=stub,
            prompt="x " * 3000 if i < 4 else "x",
        )
        home = out / "native-home"
        prior = result["session"]
        assert not result["code"] and not result["errors"]
    print(total, result, len(calls), flush=True)
    assert result["code"] == 0 and not result["errors"] and len(calls) >= 2
    compact = [
        e.get("compact_metadata")
        for e in read_events(out / "native/turn.jsonl")
        if e.get("subtype") == "compact_boundary"
    ]
    print([m["pre_tokens"] for m in compact])
    assert bool(compact) == (total >= 272000)


if __name__ == "__main__":
    root, exe, corpus = map(Path, sys.argv[1:])
    for n in (271999, 272000):
        boundary(root / str(n), exe, corpus, n)
