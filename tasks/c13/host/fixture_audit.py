"""Snapshot immutable material, excluding only the explicitly writable mount points."""
from hashlib import sha256
from pathlib import Path

WRITABLE = {"submission","scratch","build","final_receipt.json"}


def snapshot(root):
    def visit(directory):
        for p in sorted(directory.iterdir()):
            if directory==root and p.name in WRITABLE:
                continue
            if p.is_symlink():
                raise ValueError("Unexpected symlink in public materials")
            if p.is_dir():
                yield from visit(p)
            elif p.is_file():
                yield p.relative_to(root).as_posix(),sha256(p.read_bytes()).hexdigest()
            else:
                raise ValueError("Unexpected public material type")
    root=Path(root)
    return dict(visit(root))
