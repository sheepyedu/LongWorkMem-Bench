"""Post hoc W06 sensitivity to stripping CSV headers from the isolated question."""

import sys
import json
from pathlib import Path
from ..abc.run import request
from ..abc.measure import blocks, action
from ..abc.tree import require
from ..abc.release import clean
from ..common import digest, encode, read_json, write_atomic
from ..v2.run import call
from .certify import receipt


def check(z, out):
    root = z / "run2"
    t = read_json(out / "run2-trace.json")
    rows = list(map(json.loads, (out / "run2-pairs.jsonl").read_text().splitlines()))
    cases = [r for r in rows if r["round"] == "W06" and r["arm"] == "CF2"]
    require(len(cases) == 8, "unexpected cohort")
    wire = root / "W06/B/wire"
    results = {}
    folder = root / "headers"
    for r in cases:
        pid = r["point_id"]
        obj = r["object"]
        original = root / "interventions" / pid
        record = read_json(original / "results.json")["outcomes"]["judge"]
        msg = (original / "judge/wire/prompt.txt").read_text()
        require(digest(msg.encode()) == record["sha256"], "judge prompt")
        payload = request(
            wire, read_json(wire / "audit.json")[int(r["decision"].split(".")[-1])]
        )
        inputs = [s for *_, s in blocks(payload)]
        headers = {}
        for key in sorted(r["context"]):
            doc = t["nodes"][key]["doc_id"]
            d = t["docs"][doc]
            if not d["path"].endswith(".csv"):
                continue
            header = d["text"].splitlines()[0]
            if any(header in s for s in inputs):
                headers[doc] = header
        require(headers, "no headers at all")
        appendix = "\n".join(f"{doc} {h}" for doc, h in headers.items())
        revised = msg.replace(
            "\nFile extracts\n",
            "\nColumn headings in the file room\n" + appendix + "\nFile extracts\n",
        )
        dest = folder / pid
        call(dest, None, original / "empty", revised, False)
        meta, sent, post = receipt(dest)
        require(any(revised in s for *_, s in blocks(sent)), "missing treatment")
        item = post.get(obj, post if "action" in post else {})
        results[pid] = dict(
            headers=headers,
            wire=meta,
            sha256=digest(revised.encode()),
            original=record["C"],
            C=int(action(r, item)),
            item=item,
        )
        print(obj, len(headers), record["C"], results[pid]["C"], flush=True)
        write_atomic(folder / "summary.json", clean(encode(results)))


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
