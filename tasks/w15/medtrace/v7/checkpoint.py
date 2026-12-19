"""Lossless storage for the private, immutable client transcripts. Never pack a live home."""

from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
import os, gzip, shutil
from ..common import digest, encode, write_atomic, read_json
from ..abc.desk import fingerprint
from ..abc.tree import require


def pack(root):
    for snap in sorted(root.glob("[0-9]*")):
        home = snap / "home"
        store = snap / "compressed"
        manifest = store / "files.json"
        if not home.is_dir() or manifest.exists():
            continue
        rows = []
        before = fingerprint(home)
        for f in sorted((home / ".claude" / "projects").rglob("*.jsonl")):
            if f.is_symlink() or not f.is_file() or f.stat().st_size < 262144:
                continue
            data = f.read_bytes()
            z = gzip.compress(data, compresslevel=2, mtime=0)
            name = digest(data) + ".gz"
            write_atomic(store / name, z)
            require(
                gzip.decompress((store / name).read_bytes()) == data,
                "snapshot compression",
            )
            st = f.stat()
            rows.append(
                dict(
                    path=f.relative_to(home).as_posix(),
                    file=name,
                    mode=st.st_mode,
                    mtime=st.st_mtime_ns,
                )
            )
        if rows:
            write_atomic(manifest, encode(dict(rows=rows, original=before)))
            for row in rows:
                (home / row["path"]).unlink()


@contextmanager
def restore(snap):
    index = snap / "compressed/files.json"
    if not index.is_file():
        yield snap
        return
    info = read_json(index)
    with TemporaryDirectory(dir=snap.parent.parent.parent.parent) as tmp:
        root = Path(tmp)
        home = root / "home"
        shutil.copytree(snap / "home", home, symlinks=True)
        shutil.copytree(snap / "temp", root / "temp", symlinks=True)
        for row in info["rows"]:
            f = home / row["path"]
            require(
                f.resolve().is_relative_to(home) and not f.is_symlink(),
                "invalid snapshot",
            )
            f.write_bytes(gzip.decompress((index.parent / row["file"]).read_bytes()))
            os.utime(f, ns=(row["mtime"],) * 2)
            f.chmod(row["mode"] & 0o7777)
        require(fingerprint(home) == info["original"], "restored history")
        yield root
