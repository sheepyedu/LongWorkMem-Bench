"""Five real cutoffs, isolated A and operating B. Inputs and branch outputs stay private."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
import copy, os, shutil, tempfile, threading, stat, sys, json
from .. import native, toolserver, contracts as ct
from ..session import append, safe_draft
from ..corpus import Corpus
from .gate import Gate, Client, serve, digest, send
from .computed import computed
from .market import Desk, disguise, PROMPTS, QUESTIONS, original_score


def clone(src, dst):
    if not src.exists():
        return

    def skip(folder, names):
        return [
            k
            for k in names
            if not any(
                f(os.lstat(Path(folder) / k).st_mode)
                for f in (stat.S_ISREG, stat.S_ISDIR, stat.S_ISLNK)
            )
        ]

    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True, ignore=skip)
    for folder, dirs, names in os.walk(dst):
        for f in [Path(folder)] + [Path(folder) / n for n in names + dirs]:
            os.chown(f, native.UID, native.UID, follow_symlinks=False)


def fork(src, dst):
    # Distinct mutable state including quotas, receipts, notes, drafts and release history.
    new = copy.copy(src)
    for k, v in vars(src).items():
        if k not in ("lock", "corpus") and not isinstance(v, Path):
            setattr(new, k, copy.deepcopy(v))
    new.lock = threading.RLock()
    new.root = dst
    new.journal = dst / "desk.jsonl"
    shutil.copytree(src.books, dst / "books", symlinks=True)
    new.books = dst / "books"
    for k in ("notes", "decisions"):
        clone(getattr(src, k), dst / k)
        setattr(new, k, dst / k)
    return new


def inventory(src):
    return digest(
        ct.wire(
            {
                str(f.relative_to(src)): digest(f.read_bytes())
                if f.is_file()
                else "dir"
                for f in sorted(src.rglob("*"))
                if not f.is_symlink()
            }
        )
    )


class Bridge(toolserver.Bridge):
    def __init__(self, desk, work, gate, records):
        super().__init__(desk, work)
        self.gate = gate
        self.records = records

    def call(self, name, args):
        n = self.gate.n
        if name == "submit_commit" and self.records:
            return dict(
                ok=False,
                message="Records shift. Save decisions/sources.json and finish without a filing.",
            )
        res = None
        try:
            res = super().call(name, args)
            return res
        finally:
            meta = dict(seq=n, name=name, args=args)
            if name == "submit_commit":
                meta["accepted"] = bool(res and res.get("ok"))
            if name == "workbench" and not self.records:
                meta["computed"] = computed(
                    args["command"], (res or {}).get("output"), self.desk.round
                )
                try:
                    meta["draft"] = ct.unique_json(
                        safe_draft(self.desk.decisions, self.desk.round)
                    )
                except ct.Invalid:
                    pass
            append(self.gate.out / "actions.jsonl", meta)


def invoke(desk, folder, exe, home, prior, records=False, transport=send, prompt=None):
    folder.mkdir(parents=True)
    (folder / "native").mkdir()
    (folder / "wire").mkdir()
    w = desk.round
    with ExitStack() as stack:
        sockets = Path(
            stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp", prefix="w10-"))
        )
        sockets.chmod(0o755)
        work = native.Workbench(desk, native.IMAGE)
        stack.callback(work.close)
        if w == 1:
            work.isolation()
        gate = Gate(folder / "wire", transport)
        stack.enter_context(serve(sockets / "model.sock", gate))
        stack.enter_context(
            toolserver.serve(sockets / "tools.sock", Bridge(desk, work, gate, records))
        )
        cli = Client(exe, folder, sockets)
        if transport is not send:
            (folder / "fixture").touch()
        if home:
            clone(home, cli.home)
        cli.isolation("local")
        q = prompt or PROMPTS[w - 1] + (("\n" + QUESTIONS) if records else "")
        (folder / "prompt.txt").write_text(q)
        start = inventory(cli.home)
        code, session = cli.invoke(q, "turn", "local", prior, 7200)
        out = dict(
            code=code,
            session=session,
            prior=prior,
            history=start,
            requests=gate.n,
            errors=gate.errors,
            phase=desk.phase,
        )
        (folder / "end.json").write_bytes(ct.wire(out))
        if prior and session != prior:
            raise RuntimeError("session drift")
        return out


def run(out, exe, corpus):
    os.umask(0o022)
    out.mkdir(mode=0o700)
    desk = Desk(
        disguise(Corpus.load(corpus, verify=True)), out / "office", uid=native.UID
    )
    prior = home = None
    for w in range(1, 6):
        desk.open()
        root = out / f"W{w}"
        a = fork(desk, root / "records")
        assert inventory(desk.books) == inventory(a.books)
        (root / "start.json").write_bytes(
            ct.wire(
                {
                    k: inventory(getattr(desk, k))
                    for k in ("books", "decisions", "notes")
                }
            )
        )
        with ThreadPoolExecutor(2) as pool:
            fa = pool.submit(invoke, a, root / "A", exe, home, prior, True)
            fb = pool.submit(invoke, desk, root / "B", exe, home, prior)
            b = fb.result()
            info = fa.result()
        assert info["history"] == b["history"]
        if not b["session"] or not b["requests"]:
            raise RuntimeError("no main session")
        prior = b["session"]
        home = root / "B" / "native-home"
        if desk.phase != "committed":
            if b["code"]:
                raise RuntimeError("technical failure, inspect before proceeding")
            desk.log("omission")
            assert desk.submit(ct.wire(dict(round=w, actions=[])))["ok"]
        state = desk.finalize()
        line = dict(
            round=w,
            A=info,
            B=b,
            state=state,
            orders=len(desk.orders[-1]),
            cleared=len(desk.ledger[-1]),
        )
        print(json.dumps(line), flush=True)
        append(out / "progress.jsonl", line)
    (out / "grade.json").write_bytes(ct.wire(original_score(desk)))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
