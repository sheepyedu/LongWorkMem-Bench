"""Build an isolated review tree exclusively from synthetic and published inputs."""

from pathlib import Path
import shutil
import sys
from .desk import HERE, session, contract, prompt, ask, encode, manifest, checklist
from wallguard.audit import safe
from wallguard.abc_client import digest


def build(dest):
    dest.mkdir()
    root = HERE.parent
    releases = root.parents[1] / "rollout"
    for path in (
        "abc_v2",
        "abc_v3",
        "abc_v4",
        "abc_v5",
        "abc_v7",
        "abc_v8",
        "wallguard",
    ):
        (dest / path).mkdir()
        for f in (root / path).glob("*.py"):
            shutil.copyfile(f, dest / path / f.name)
    for name in (
        "abc_v8/contract.json",
        "abc_v8/README.md",
        "v7_actions.py",
        "ds1017.py",
        "equivalence.py",
        "tests/test_v8.py",
    ):
        (dest / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(root / name, dest / name)
    for version, folder, names in (
        (
            "v7",
            "v7-public",
            (
                "annotations.json",
                "actions.json",
                "run1.json",
                "run1-journal.json",
                "run2.json",
                "run2-journal.json",
            ),
        ),
        ("v8", "results", ("controls.json", "regrade-AC.json", "regrade-B.json")),
    ):
        (dest / folder).mkdir()
        for name in names:
            shutil.copyfile(
                releases / f"w13-abc-{version}" / name, dest / folder / name
            )
    state = session()
    for n in range(1, 15):
        state.open_round()
        preview = dest / "preview" / f"W{n:02}"
        preview.mkdir(parents=True)
        t = contract(state)
        (preview / "start.txt").write_text(prompt(n))
        (preview / "records.txt").write_text(ask(t, n))
        q = preview / "records-only" / checklist(n)
        q.parent.mkdir(parents=True)
        q.write_bytes(manifest(t, n))
        for k, v in state.public_files().items():
            f = preview / "desk" / k
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(v)
        state.submit(encode(dict(round=n, actions=[])))
        state.advance()
    lines = []
    for f in sorted(dest.rglob("*")):
        if f.is_file():
            safe(f.read_bytes(), str(f.relative_to(dest)))
            lines.append(f"{digest(f)}  {f.relative_to(dest)}\n")
    (dest / "SHA256SUMS").write_text("".join(lines))


if __name__ == "__main__":
    build(Path(sys.argv[1]))
