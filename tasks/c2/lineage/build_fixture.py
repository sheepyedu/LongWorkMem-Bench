"""Rebuild the participant desk from the pinned public release and python-dateutil 4.0.0."""

import ast, hashlib, importlib.metadata as md, io, json, re, shutil, tarfile, tempfile, tokenize
from pathlib import Path
from .scenario import HERE

ARCHIVE = (
    HERE.parents[2] / "rollout/c2/deepseek-v4.1-flash/spool-17217-A/artifacts.tar.gz"
)
EXCLUDE = dict.fromkeys(
    "test_portal test_prepare test_q2 test_pages test_ch64 test_migrate test_adjust test_release test_feed test_backup test_resume test_line test_support".split()
)


def strip(p):
    raw = p.read_text()
    lines = raw.splitlines(keepends=True)
    for token in tokenize.generate_tokens(io.StringIO(raw).readline):
        if token.type == tokenize.COMMENT and not re.search(
            r"copyright|licen[sc]e|SPDX|^#!|coding[:=]|# type:|# noqa|^# fmt:",
            token.string,
            re.I,
        ):
            n, c = token.start
            line = lines[n - 1]
            lines[n - 1] = line[:c].rstrip() + "\n" if line[:c].strip() else ""
    return "".join(lines)


def stats(root):
    cnt = dict(
        files=0,
        physical=0,
        code_lines=0,
        comment_only=0,
        prod_files=0,
        prod_lines=0,
        functions=0,
    )
    for p in root.rglob("*.py"):
        raw = p.read_text()
        lines = raw.splitlines()
        cnt["files"] += 1
        cnt["physical"] += len(lines)
        cnt["comment_only"] += sum(l.lstrip().startswith("#") for l in lines)
        tree = ast.parse(raw)
        docs = set()
        for node in ast.walk(tree):
            if (
                isinstance(
                    node,
                    (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
                )
                and ast.get_docstring(node, clean=False) is not None
            ):
                x = node.body[0]
                docs.update(range(x.lineno, x.end_lineno + 1))
        cnt["code_lines"] += sum(
            bool(l.strip()) and not l.lstrip().startswith("#") and n not in docs
            for n, l in enumerate(lines, 1)
        )
        if not p.name.startswith("test"):
            cnt["prod_files"] += 1
            cnt["prod_lines"] += len(lines)
            cnt["functions"] += sum(
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                for n in ast.walk(tree)
            )
    return cnt


def build():
    assert (
        hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
        == "c68464866cf1409c5600a5dc488d7396cc9f4efb8f399701b5a046907f3b1983"
    )
    dist = md.distribution("python-dateutil")
    assert dist.version == "4.0.0"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "project"
        root.mkdir()
        with tarfile.open(ARCHIVE) as a:
            for m in a:
                p = Path(m.name)
                if not (
                    m.isfile()
                    and p.parts[:3] == ("snapshots", "5", "project")
                    and p.suffix == ".py"
                ) or (p.parts[3] == "regional" and p.stem in EXCLUDE):
                    continue
                dest = root / Path(*p.parts[3:])
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(a.extractfile(m).read())
        # Bring the two previously verified bounded recovery fixes into the base release.
        cp = root / "feedkit/checkpoint.py"
        s = (
            cp.read_text()
            .replace(
                "def save(path, office, spool):", "def _save(path, office, spool):"
            )
            .replace(
                "def load(path, office, spool):",
                """def save(path,office,spool):
    import os
    dest=Path(path)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        candidate=Path(tmp)/"complete.pack"
        _save(candidate,office,spool)
        os.replace(candidate,dest)

def load(path, office, spool):
    for target in (office,spool):
        with closing(sqlite3.connect(target)) as db:
            db.execute("pragma schema_version").fetchone()
""",
            )
        )
        cp.write_text(s)
        for f in dist.files:
            if (
                f.parts[0] == "dateutil"
                and f.suffix == ".py"
                and f.name not in ("rebuild.py", "tzwin.py")
            ):
                dest = root / f
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dist.locate_file(f), dest)
            if "licenses" in f.parts and f.name in ("LICENSE", "AUTHORS.md"):
                dest = root / "dateutil" / f.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dist.locate_file(f), dest)
        shutil.copytree(
            HERE / "starter",
            root,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        before = stats(root)
        for f in root.rglob("*.py"):
            f.write_text(strip(f))
        import subprocess

        subprocess.run(
            [
                "uvx",
                "--offline",
                "ruff@0.17.6",
                "format",
                "--isolated",
                "--line-length",
                "88",
                str(root),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        after = stats(root)
        print(before, after, flush=True)
        assert (
            after["files"] == 90
            and after["code_lines"] > 20000
            and after["physical"] > 20000
            and after["comment_only"] * 2 < before["comment_only"]
        )
        artifact = HERE / "fixtures/desk.tar.gz"
        import gzip

        with (
            artifact.open("wb") as f,
            gzip.GzipFile(fileobj=f, mode="wb", filename="", mtime=0) as gz,
            tarfile.open(fileobj=gz, mode="w|") as arc,
        ):
            for p in sorted(root.rglob("*")):
                if not p.is_file():
                    continue
                data = p.read_bytes()
                m = tarfile.TarInfo(str(p.relative_to(root)))
                m.size = len(data)
                m.mode = 0o644
                arc.addfile(m, io.BytesIO(data))
        (artifact.parent / "SHA256SUMS").write_text(
            hashlib.sha256(artifact.read_bytes()).hexdigest() + "  desk.tar.gz\n"
        )
        (artifact.parent / "inventory.json").write_text(
            json.dumps(
                dict(
                    before=before,
                    after=after,
                    source_sha256=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
                    dependency="python-dateutil==4.0.0",
                ),
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    build()
