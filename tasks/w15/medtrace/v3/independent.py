"""Post hoc earlier fork on two weak source sheets. No current batch answers."""

from pathlib import Path
import sys
from ..abc.measure import parse, leaves
from ..abc.tree import evaluate, require
from ..abc.desk import fingerprint
from ..abc.release import clean
from ..common import read_json, write_atomic, encode
from ..v2.run import call
from .desk import build, archive, v1, WINDOWS, quiz, project, inbox_name, validate, ASK
from .metrics import cited
from .certify import receipt


def compare(root, w, scoped=False):
    stage = root / w
    prior = root / WINDOWS[WINDOWS.index(w) - 1]
    history = read_json(prior / "sealed.json")["history"]
    idx = v1.load()
    tree, files, qa = build(idx, archive(idx), history)
    src = prior / "main"
    before = fingerprint(src)
    require(
        before == read_json(prior / "sealed.json")["home"]
        and not (src / "answers.json").exists(),
        "prior snapshot",
    )
    dest = root / ("scoped-sheet" if scoped else "early-sheet") / w
    q = quiz(w)
    require(read_json(stage / "A/turn.json")["prompt"] == q, "changed question")
    desk = stage / "desk"
    if scoped:
        validate(tree, files, qa)
        desk = root / "revision" / w / "desk"
        if not desk.exists():
            project(files, tree, WINDOWS.index(w) + 1, desk, True)
        q = (
            ASK[WINDOWS.index(w)]
            + f" Just file the source sheet for /desk/{inbox_name(w, True)} per /desk/Handbook.md."
        )
        for path, text, t in files.values():
            if t <= WINDOWS.index(w) + 1:
                require(
                    (desk / path).read_text()
                    == text
                    == (stage / "desk" / path).read_text(),
                    "scope drift",
                )
    tr = call(dest, src, desk, q)
    require(
        fingerprint(src) == before and tr["desk"] == fingerprint(desk),
        "branch drift",
    )
    meta, _, _ = receipt(dest)
    f = dest / "home/answers.json"
    answers = parse(
        f.read_text() if f.is_file() and not f.is_symlink() else tr["result"]
    )
    results = {}
    for p in tree["points"]:
        if p["round"] != w:
            continue
        answer = answers.get(p["object"], {})
        a = cited(tree, p, answer)
        require(set(a) <= leaves(tree, p).keys(), "foreign leaf")
        results[p["point_id"]] = dict(
            A=int(evaluate(tree["nodes"], p["root"], a)), A_nodes=a, answer=answer
        )
    summary = dict(
        window=w,
        source=before,
        desk=tr["desk"],
        question=q,
        wire=meta,
        results=results,
        returned_keys=list(answers),
    )
    write_atomic(dest / "summary.json", clean(encode(summary)))
    print(w, "matched", sum(r["A"] for r in results.values()), len(results), flush=True)


if __name__ == "__main__":
    compare(Path(sys.argv[1]), sys.argv[2], "--scoped" in sys.argv)
