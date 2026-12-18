"""Fork the shift BEFORE work. Neither branch can see the other branch's output."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import nullcontext
import hashlib
import sys
import os
import shutil
import stat
from ..common import encode, read_json, write_atomic
from ..abc.run import fresh
from ..abc.desk import fingerprint
from ..abc.measure import history_entry, parse
from ..abc.native import turn, upstream
from ..abc.release import verify
from .desk import (
    archive,
    build,
    validate,
    manifest,
    project,
    order,
    quiz,
    WINDOWS,
    require,
    v1,
)


def copy(src, dest):
    def skip(d, items):
        return [
            k
            for k in items
            if not any(
                t(os.lstat(Path(d) / k).st_mode)
                for t in (stat.S_ISREG, stat.S_ISDIR, stat.S_ISLNK)
            )
        ]

    shutil.copytree(src, dest, symlinks=True, ignore=skip)
    for d, dirs, files in os.walk(dest):
        for p in [Path(d), *(Path(d) / x for x in dirs + files)]:
            os.chown(p, 1000, 1000, follow_symlinks=False)


def start(src, home, tmp, seed=None):
    if src:
        copy(src, home)
    else:
        fresh(home)
    if seed:
        copy(seed, tmp)
    else:
        fresh(tmp)
    tmp.chmod(0o1777)


def move_incomplete(folder):
    k = 1
    while folder.with_name(folder.name + f".attempt{k}").exists():
        k += 1
    folder.rename(folder.with_name(folder.name + f".attempt{k}"))


def call(
    folder,
    src,
    desk,
    q,
    *,
    branch=False,
    continued=True,
    seed=None,
    replay=None,
    exact=False,
    no_tools=False,
    service=None,
):
    done = folder / "turn.json"
    opening = fingerprint(src) if src else None
    if done.exists():
        rec = read_json(done)
        require(rec["opening"] == opening and rec["prompt"] == q, "fork drift")
        return rec
    if folder.exists():
        if (folder / "wire/trace").exists():
            lines = (folder / "wire/trace").read_text().strip().splitlines()
            import json

            if lines:
                try:
                    result = json.loads(lines[-1])
                except ValueError:
                    result = {}
                require(
                    not (
                        result.get("type") == "result"
                        and result.get("result")
                        and not result.get("is_error")
                    ),
                    "inspect completed answer",
                )
        move_incomplete(folder)
    home = folder / "home"
    tmp = folder / "temp"
    wire = folder / "wire"
    folder.mkdir(parents=True)
    start(src, home, tmp, seed)
    if src:
        require(fingerprint(home) == opening, "copy drift")

    initial_answer_sha = answer_hash(folder)

    def transport(payload):
        if branch:
            rid = sorted(wire.glob("*.json.gz"))[-1].name[:4]
            dest = folder / "snap" / rid
            if not dest.exists():
                dest.mkdir(parents=True)
                copy(home, dest / "home")
                copy(tmp, dest / "temp")
        return upstream(payload)

    with service(tmp) if service else nullcontext():
        result, audit, compact = turn(
            home,
            desk,
            wire,
            q,
            resume=continued,
            transport=transport,
            replay=replay,
            exact_replay=exact,
            scratch=tmp,
            no_tools=no_tools,
        )
    record = dict(
        prompt=q,
        result=result,
        audit=audit,
        compact=compact,
        initial_answer_sha=initial_answer_sha,
        opening=opening,
        home=fingerprint(home),
        temp=fingerprint(tmp),
    )
    verify(wire, record)
    if src:
        require(fingerprint(src) == opening, "source mutation")
    write_atomic(done, encode(record))
    print(
        folder.parent.name,
        folder.name,
        "requests",
        len(audit),
        "compact",
        len(compact),
        flush=True,
    )
    return record


def answer_hash(folder):
    f = folder / "home/answers.json"
    if not f.is_symlink() and f.is_file():
        return hashlib.sha256(f.read_bytes()).hexdigest()
    return None


def answer(folder, rec):
    f = folder / "home/answers.json"
    # The business branch can use this filename for its own notes.
    sha = answer_hash(folder)
    if sha and sha != rec.get("initial_answer_sha"):
        return parse(f.read_text())
    return parse(rec["result"])


def advance(history, pts, posted):
    newer = dict(history)
    for p in pts:
        k = p["object"]
        if k.startswith("RCN-"):
            item = history_entry(posted.get(k))
            newer[k] = {field: item.get(field) for field in v1.FIELDS}
    return newer


def sequence(root):
    index = v1.load()
    src = archive(index)
    history = {}
    for i, w in enumerate(WINDOWS):
        stage = root / w
        seal = stage / "sealed.json"
        if seal.exists():
            history = read_json(seal)["history"]
            continue
        tree, files, qa = build(index, src, history)
        validate(tree, files, qa)
        pts = [p for p in tree["points"] if p["round"] == w]
        base = root / WINDOWS[i - 1] / "B/home" if i else root / "initial"
        if not i and not base.exists():
            fresh(base)
        desk = stage / "desk"
        lock = stage / "start.json"
        if not lock.exists():
            require(not stage.exists(), "unsealed staging area")
            key = project(files, tree, w, desk)
            write_atomic(
                lock,
                encode(
                    dict(
                        opening=fingerprint(base),
                        desk=key,
                        contract=manifest(tree, files, qa),
                    )
                ),
            )
        before = read_json(lock)
        require(
            before
            == dict(
                opening=fingerprint(base),
                desk=fingerprint(desk),
                contract=manifest(tree, files, qa),
            ),
            "changed entry",
        )
        with ThreadPoolExecutor(max_workers=2) as workers:
            tasks = [
                workers.submit(
                    call, stage / k, base, desk, q, branch=k == "B", continued=i > 0
                )
                for k, q in [("B", order(w)), ("A", quiz(w))]
            ]
            b, a = [t.result() for t in tasks]
        require(
            before["desk"] == fingerprint(desk)
            and a["opening"] == b["opening"] == before["opening"] == fingerprint(base),
            "state drift",
        )
        posted = parse(b["result"])
        answers = answer(stage / "A", a)
        history = advance(history, pts, posted)
        write_atomic(
            seal,
            encode(
                dict(
                    **before,
                    history=history,
                    posted=posted,
                    answers=answers,
                    closed={k: x["home"] for k, x in [("A", a), ("B", b)]},
                )
            ),
        )
        print(w, "sealed", len(pts), len(answers), len(posted), flush=True)


if __name__ == "__main__":
    sequence(Path(sys.argv[1]).resolve())
