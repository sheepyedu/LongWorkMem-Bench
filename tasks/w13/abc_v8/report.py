"""Render the offline review without network resources or private trace text."""

import json
from wallguard.audit import safe
from .authority import Registers
from .regrade import read
from .desk import HERE


def render():
    root = HERE.parents[2] / "rollout"
    old, new = (root / ("w13-abc-" + v) for v in ("v7", "v8"))
    test = read(new, "controls.json")
    ac = read(new, "regrade-AC.json")
    b = read(new, "regrade-B.json")
    titles = {}
    for w in read(old, "run1.json")["windows"]:
        for r in w["rows"]:
            titles[r["id"]] = r["title"]
            if r["label"].startswith("RQ-"):
                titles[r["label"]] = r["title"]
    for case in test["service"]["trials"]:
        n = case["shift"]
        reg = Registers.load(n)
        for book in case["books"]:
            refs = reg.mark("entries", case["service"], {book["entry"]}).resolve(
                case["service"], n
            )
            _, letter, _, term, _, seal = refs
            book.update(
                mode=letter[2],
                custodian=letter[3],
                start=int(term[1]),
                end=int(term[2]),
                seal=seal[-1],
            )
    data = json.dumps(
        dict(test=test, ac=ac, b=b, titles=titles), ensure_ascii=False
    ).replace("<", r"\u003c")
    raw = (HERE / "review.html.in").read_text().replace("__OFFLINE__", data).encode()
    safe(raw, "report.html")
    (new / "report.html").write_bytes(raw)


if __name__ == "__main__":
    render()
