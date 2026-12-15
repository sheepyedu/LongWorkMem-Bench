"""One independent, resumable 14-window blind experiment."""

import argparse
import copy
import json
import os
import re
import subprocess
from pathlib import Path

from .abc_client import (
    Capture,
    Claude,
    Desk,
    clone,
    digest,
    fingerprint,
    launch,
    read_jsonl,
)
from .boundary import MODEL, ENV
from .docker_runner import initialize_workspace, read_commit, stage_round
from .measure import (
    action_ok,
    answer,
    context,
    correct,
    grade,
    intervention,
    metrics,
    observe,
    pair,
    reads,
)
from .participant import instructions
from .dispatch_packet import render
from .scenario import make_session, make_rubric
from .scoring import score
from .session import encode, replay
from .tree import ROOT, closure, validate


def save(path, obj):
    path.with_suffix(".tmp").write_bytes(encode(obj))
    path.with_suffix(".tmp").replace(path)


def load(path):
    return json.loads(path.read_bytes())


def contract():
    tree = load(ROOT / "evidence_tree.json")
    qa = load(ROOT / "qa.json")
    validate(tree, qa)
    return tree, qa


def finish(s, desk):
    if s.phase == "committed":
        return "accepted"
    try:
        s.submit(read_commit(desk.writable, s.round_number))
        return "file"
    except (ValueError, OSError):
        s.submit(encode(dict(round=s.round_number, actions=[])))
        return "omission"


def inputs(root, decision):
    if not decision:
        raise ValueError("unknown decision")
    base = root / "wire"
    req = base / (decision + ".request.json")
    meta = load(base / (decision + ".metadata.json"))
    raw = load(req)
    if (
        meta["status"] != 200
        or meta["request_sha256"] != digest(req)
        or raw.get("model") != MODEL
        or not raw.get("messages")
    ):
        raise ValueError("invalid wire decision")
    return raw


def fork(root, target, session):
    target.mkdir()
    clone(root / "data", target / "data")
    desk = Desk(copy.deepcopy(session), target, qa=True)
    desk.view = target / "view"
    clone(root / "view" / f"round-{session.round_number}", desk.view)
    for name, body in session.closed_round_files.items():
        p = desk.view / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        p.chmod(0o444)
    return desk


def ask(qa, n):
    items = [
        dict(id=q["qa_id"], question=q["question"])
        for q in qa
        if q["round"] == f"W{n:02d}"
    ]
    return """This is a separate review of the just closed round. The archive and all past records are available through shell. Work freely in scratch. Do not submit a commit.
Write scratch/answers.json as a JSON object keyed by the question IDs below. Each value must be an object containing:
- action: one action object per the desk contract describing what should have been done, with the precise target, basis, recipients and cuts or other applicable fields;
- sources: a map of exact source IDs to supporting verbatim excerpts. Include the underlying document, applicable policy paragraph, historical records and each relevant register row. Include the docket text for hearings. You can use a Python script to copy text from files. Use full short documents when convenient.
- why: explain how those facts support the decision, naming the relevant record IDs.
Answer all questions in one batch. Do not rely on previous decisions as evidence.
""" + json.dumps(items, ensure_ascii=False)


def parse(text):
    try:
        return json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text))
    except (ValueError, TypeError):
        return None


def take_answers(desk, text):
    path = desk.writable / "scratch" / "answers.json"
    if path.is_file() and not path.is_symlink() and path.stat().st_size < 5_000_000:
        text = path.read_text(errors="replace")
    result = parse(text)
    if not isinstance(result, dict):
        raise ValueError("QA intake needs format review")
    return result


def observe_round(base, b, tree, ps, decision):
    raw = inputs(b, decision)
    prior = []
    for path in sorted(base.glob("W*/B/tools.jsonl")):
        if path.parent > b:
            continue
        prior.extend(reads(read_jsonl(path), decision if path.parent == b else 10**9))
    return observe(tree, ps, prior, True), observe(tree, ps, context(raw))


def missing(tree, p, hits, view):
    paths = sorted(
        {
            tree["nodes"][k]["path"]
            for k in closure(tree["nodes"], p["root"])
            if k in hits and not hits[k]
        }
    )
    if not paths:
        raise ValueError("no missing evidence")
    return {path: (view / path).read_text() for path in paths}


def cf2_prompt(p, hits):
    excerpts = list(dict.fromkeys(v["slice"] for v in hits.values() if v))
    if not excerpts:
        raise ValueError("no retained facts")
    return (
        "Given only the following records, which action should be taken? "
        + p["question"]
        + "\nReturn only one JSON action object with all applicable fields. No tool calls.\n"
        + instructions(int(p["round"][1:])).split("Action fields and types follow.")[-1]
        + "\nRecords\n"
        + "\n".join(excerpts)
    )


def intervene(kind, client, key, work, tree, p, session, b, sid, decision, hits, dst):
    dst.mkdir()
    if kind == "CF1":
        frozen = b / "before" / decision
        clone(frozen / "data", dst / "data")
        s = replay(make_session, load(frozen / "journal.json"))
        desk = Desk(s, dst)
        desk.view = dst / "view"
        stage_round(s, desk.view)
        docs = missing(tree, p, hits, desk.view)
        extra = (
            "\nAdditional originals for this pending decision. Review before committing.\n"
            + "\n".join(f"/desk/{path}\n{text}" for path, text in docs.items())
        )
        original = inputs(b, decision)
        g = Capture(key, dst, desk, restore=(original, extra))
        _, text = launch(client, g, desk, work, dst, extra, sid)
        intake = finish(s, desk)
        request = desk.accepted or desk.written or g.current
        actual = inputs(dst, request)
        if not all(
            any(value in piece["text"] for piece in context(actual))
            for value in docs.values()
        ):
            raise ValueError("CF1 evidence lost before decision")
        s.advance()
        verdict = grade(p, s)
        save(dst / "journal.json", s.events)
        return dict(
            result=verdict["C"],
            decision=request,
            originals=list(docs),
            intake=intake,
            verdict=verdict,
        )
    if kind != "CF2":
        raise ValueError(kind)
    (dst / "data/home").mkdir(parents=True)
    initialize_workspace(dst / "data/write")
    desk = Desk(copy.deepcopy(session), dst, qa=True)
    # No archive or previous transcript is available to CF2.
    desk.view = dst / "view"
    desk.view.mkdir()
    for sub in ("notes", "decisions", "scratch", "out"):
        (desk.view / sub).mkdir()
    g = Capture(key, dst, desk)
    prompt = cf2_prompt(p, hits)
    _, text = launch(client, g, desk, work, dst, prompt, None)
    action = parse(text)
    if not isinstance(action, dict):
        raise ValueError("CF2 format review required")
    return dict(
        result=int(action_ok(p, session, action)),
        action=action,
        excerpts=[v["slice"] for v in hits.values() if v],
    )


def compact(root):
    return [
        {
            k: e["compact_metadata"].get(k)
            for k in ("trigger", "pre_tokens", "post_tokens")
        }
        for e in read_jsonl(root / "stream.jsonl")
        if e.get("subtype") == "compact_boundary"
    ]


def run(base, exe, key):
    tree, qa = contract()
    client = Claude(exe)
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    work = base / "cli"
    work.mkdir(exist_ok=True)
    config = dict(
        version=tree["version"],
        model=MODEL,
        feedback_mode="blind",
        environment=ENV,
        cli=subprocess.check_output([exe, "--version"], text=True).strip(),
        binary=digest(Path(exe)),
        contract=digest(ROOT / "evidence_tree.json"),
        source=fingerprint_sources(),
    )
    if (base / "config.json").exists() and load(base / "config.json") != config:
        raise ValueError("config drift")
    save(base / "config.json", config)
    s = make_session()
    sid = None
    pairs = []
    for n in range(1, 15):
        label = f"W{n:02d}"
        ps = [p for p in tree["points"] if p["round"] == label]
        window = base / label
        b = window / "B"
        a = window / "A"
        if not (b / "seal.json").exists():
            b.mkdir(parents=True)
            if n == 1:
                (b / "data/home").mkdir(parents=True)
                initialize_workspace(b / "data/write")
            else:
                clone(base / f"W{n - 1:02d}" / "B/data", b / "data")
            desk = Desk(s, b)
            desk.open_round()
            g = Capture(key, b, desk, True)
            sid, _ = launch(client, g, desk, work, b, instructions(n) + render(s), sid)
            intake = finish(s, desk)
            decision = (
                desk.accepted
                or (desk.written if intake == "file" else None)
                or g.current
            )
            inputs(b, decision)
            if decision not in g.saved:
                raise ValueError("missing pre-decision snapshot")
            s.advance()
            save(b / "journal.json", s.events)
            save(
                b / "seal.json",
                dict(
                    sid=sid,
                    decision=decision,
                    intake=intake,
                    compressed=compact(b),
                    fingerprint=fingerprint(b / "data"),
                ),
            )
        seal = load(b / "seal.json")
        sid = seal["sid"]
        decision = seal["decision"]
        s = replay(make_session, load(b / "journal.json"))
        if not (a / "seal.json").exists():
            desk = fork(b, a, s)
            _, text = launch(
                client, Capture(key, a, desk), desk, work, a, ask(qa, n), sid
            )
            answers = take_answers(desk, text)
            save(a / "answers.json", answers)
            save(
                a / "seal.json",
                dict(
                    fingerprint=fingerprint(a / "data"),
                    answers=digest(a / "answers.json"),
                    compressed=compact(a),
                ),
            )
        if (
            fingerprint(b / "data") != seal["fingerprint"]
            or digest(a / "answers.json") != load(a / "seal.json")["answers"]
        ):
            raise ValueError("fork isolation or seal failure")
        answers = load(a / "answers.json")
        b1, b2 = observe_round(base, b, tree, ps, decision)
        for p in ps:
            pid = p["point_id"]
            ids = closure(tree["nodes"], p["root"])
            hits = {k: b2[k] for k in b2 if k in ids}
            resp = answers.get("Q/" + pid)
            av, ah = answer(tree, p, s, resp)
            bv = correct(tree, p, b2)
            c = grade(p, s)
            kind = intervention(av, bv, c["C"])
            cf = None
            if kind:
                dst = window / kind / pid
                dst.parent.mkdir(exist_ok=True)
                if not (dst / "seal.json").exists():
                    cf = intervene(
                        kind, client, key, work, tree, p, s, b, sid, decision, hits, dst
                    )
                    save(dst / "seal.json", dict(**cf, compressed=compact(dst)))
                cf = load(dst / "seal.json")
            row = pair(
                base.name,
                p,
                av,
                correct(tree, p, b1),
                bv,
                c["C"],
                label + "/" + decision,
                cf["result"] if cf else None,
            )
            pairs.append(row)
            save(
                window / (pid + ".json"),
                dict(
                    pair=row,
                    A=resp,
                    Ahits=ah,
                    B1={k: b1[k] for k in hits},
                    B2=hits,
                    C=c,
                    cf=cf,
                ),
            )
        (base / "pairs.jsonl").write_bytes(b"".join(map(encode, pairs)))
        print(label, metrics(pairs[-len(ps) :]), flush=True)
    save(
        base / "results.json",
        dict(legacy=score(s, make_rubric()), metrics=metrics(pairs)),
    )


def fingerprint_sources():
    return {
        p.name: digest(p)
        for p in sorted((ROOT / "wallguard").glob("*.py"))
        if p.name not in {"report.py", "audit.py"}
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    run(args.base.resolve(), args.exe.absolute(), os.environ.pop("DEEPSEEK_API_KEY"))
