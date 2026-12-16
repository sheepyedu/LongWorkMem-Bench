"""Resume on sealed boundaries only. Freeze each pre-request writable workspace."""

from pathlib import Path
import sys
from ..common import read_json, encode, write_atomic, digest
from ..abc.desk import fingerprint, fork
from ..abc.native import turn, upstream
from ..abc.run import fresh
from ..abc.release import verify
from ..abc.measure import parse, history_entry
from .desk import WINDOWS, build, archive, validate, order, quiz, project, require, v1


def deliver(path, home, desk, prompt, resume, decision):
    out = path / "wire"

    def send(payload):
        if decision:
            rid = sorted(out.glob("*.json.gz"))[-1].name[:4]
            target = path / "snap" / rid
            if not target.exists():
                fork(home, target)
        return upstream(payload)

    result, audit, compact = turn(
        home, desk, out, prompt, resume=resume, transport=send
    )
    trace = dict(prompt=prompt, result=result, audit=audit, compact=compact)
    verify(out, trace)
    write_atomic(path / "turn.json", encode(trace))
    return trace


def sequence(root, handoff=False):
    flag = root / "dated-handoff"
    if handoff and not flag.exists():
        require(not any(root.glob("W*")), "use a fresh run for a revised desk")
        root.mkdir(parents=True, exist_ok=True)
        flag.write_text("1\n")
    require(flag.exists() == handoff, "resume the original edition")
    index = v1.load()
    src = archive(index)
    history = {}
    for t, w in enumerate(WINDOWS, 1):
        stage = root / w
        seal = stage / "sealed.json"
        if seal.exists():
            history = read_json(seal)["history"]
            continue
        tree, files, qa = build(index, src, history)
        validate(tree, files, qa)
        objects = [p["object"] for p in tree["points"] if p["round"] == w]
        home = stage / "main"
        desk = stage / "desk"
        if not (stage / "B/turn.json").exists():
            if stage.exists():
                raise RuntimeError(f"preserve interrupted {w} before restarting")
            project(files, tree, t, desk, handoff)
            if t == 1:
                fresh(home)
            else:
                fork(root / WINDOWS[t - 2] / "main", home)
            before = fingerprint(desk)
            main = deliver(stage / "B", home, desk, order(w, handoff), t > 1, True)
            require(fingerprint(desk) == before, "desk mutation")
        main = read_json(stage / "B/turn.json")
        posted = parse(main["result"])
        print(
            w,
            "B",
            len(posted),
            len(objects),
            len(main["audit"]),
            main["compact"],
            flush=True,
        )
        if not (set(objects) & posted.keys()):
            print(
                w,
                "No current objects posted. Preserve the original reply and count omissions.",
                flush=True,
            )
        h = fingerprint(home)
        child = stage / "qa"
        if not (stage / "A/turn.json").exists():
            fork(home, child)
            require(not (child / "answers.json").exists(), "dirty fork")
            deliver(stage / "A", child, desk, quiz(w), True, False)
        a = read_json(stage / "A/turn.json")
        file = child / "answers.json"
        answers = parse(
            file.read_text()
            if file.is_file() and not file.is_symlink()
            else a["result"]
        )
        if not (set(objects) & answers.keys()):
            print(
                w, "No current sources filed. Preserve the original reply.", flush=True
            )
        require(fingerprint(home) == h, "A contamination")
        for obj in objects:
            if obj.startswith("RCN-"):
                item = history_entry(posted.get(obj))
                history[obj] = {k: item.get(k) for k in v1.FIELDS}
        data = dict(
            history=history,
            answers=answers,
            posted=posted,
            home=h,
            child=fingerprint(child),
            desk=fingerprint(desk),
            contract=digest(encode(tree)),
        )
        write_atomic(seal, encode(data))
        print(w, "A", len(answers), len(a["audit"]), a["compact"], "sealed", flush=True)


if __name__ == "__main__":
    require(sys.argv[2:] in ([], ["--handoff"]), "unexpected arguments")
    sequence(Path(sys.argv[1]).resolve(), "--handoff" in sys.argv)
