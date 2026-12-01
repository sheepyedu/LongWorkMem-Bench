"""Pack or restore a full audited Claude trial. Shared message bytes are stored once."""

import argparse, hashlib, io, json, re, tarfile, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(x):
    return json.dumps(x, ensure_ascii=False).encode()


SECRET = re.compile(
    rb"(?<![a-z0-9])sk-[a-z0-9_-]{18,}|Bearer [a-z0-9._~-]{22,}|eyJ[a-z0-9_-]{18,}\.[a-z0-9_-]{18,}\.[a-z0-9_-]{12,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
    re.I,
)
HOST = re.compile(rb'(?:/private)?/var/folders/[^\s`"\\]+|/Users/mac/[^\s`"\\]*')


def sanitize(raw):
    if SECRET.search(raw):
        raise ValueError("Credential-like value in export")
    return HOST.subn(b"/redacted/operator", raw)


def put(t, path, data):
    p = tarfile.TarInfo(path)
    p.size = len(data)
    p.mode = 0o600
    p.mtime = 0
    t.addfile(p, io.BytesIO(data))


def pack(root, archive):
    index = {}
    seen = set()
    redactions = 0
    total = 0
    with tarfile.open(archive, "w:gz", compresslevel=6) as t:

        def pool(obj):
            raw = encode(obj)
            h = sha(raw)
            if h not in seen:
                put(t, "objects/" + h, raw)
                seen.add(h)
            return h

        for f in sorted(root.rglob("*")):
            if f.is_symlink():
                raise ValueError(
                    "Unexpected participant symlink: " + str(f.relative_to(root))
                )
            if not f.is_file():
                continue
            name = f.relative_to(root).as_posix()
            raw = f.read_bytes()
            total += len(raw)
            if f.suffix in (
                ".json",
                ".jsonl",
                ".stderr",
                ".py",
                ".txt",
                ".md",
                ".csv",
                ".eml",
                ".sh",
            ):
                data, n = sanitize(raw)
                redactions += n
            else:
                if SECRET.search(raw):
                    raise ValueError("Credential-like bytes in " + name)
                data, n = raw, 0
            if f.suffix.lower() == ".xlsx" and zipfile.is_zipfile(f):
                with zipfile.ZipFile(f) as z:
                    for part in z.namelist():
                        if SECRET.search(z.read(part)):
                            raise ValueError("Credential-like value in workbook")
            info = dict(
                sha256=sha(data),
                original_sha256=sha(raw),
                bytes=len(data),
                path_redactions=n,
            )
            if re.fullmatch(r"trace/api-\d+\.json", name):
                rec = json.loads(data)
                request = rec.get("request", {})
                if "messages" in request:
                    request["messages"] = [pool(m) for m in request["messages"]]
                if "tools" in request:
                    request["tools"] = pool(request["tools"])
                put(t, "wire/" + f.name, encode(rec))
                info["pooled"] = True
            else:
                put(t, "files/" + name, data)
            index[name] = info
        put(t, "manifest.json", encode(index))
    return dict(
        files=len(index),
        source_bytes=total,
        published_bytes=archive.stat().st_size,
        sha256=sha(archive.read_bytes()),
        unique_wire_objects=len(seen),
        operator_path_redactions=redactions,
    )


def restore(archive, dest):
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        unpacked = folder / "unpacked"
        stage = folder / "run"
        stage.mkdir()
        with tarfile.open(archive) as t:
            names = set()
            for m in t:
                p = Path(m.name)
                if (
                    not m.isfile()
                    or p.is_absolute()
                    or ".." in p.parts
                    or m.name in names
                ):
                    raise ValueError("Invalid member")
                names.add(m.name)
                out = unpacked / p
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(t.extractfile(m).read())

        def load(h):
            if not re.fullmatch("[a-f0-9]{64}", h):
                raise ValueError("Invalid object key")
            raw = (unpacked / "objects" / h).read_bytes()
            if sha(raw) != h:
                raise ValueError("Invalid wire object")
            return json.loads(raw)

        index = json.loads((unpacked / "manifest.json").read_bytes())
        for name, info in index.items():
            rel = Path(name)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError("Invalid output path")
            if info.get("pooled"):
                rec = json.loads((unpacked / "wire" / rel.name).read_bytes())
                q = rec.get("request", {})
                if "messages" in q:
                    q["messages"] = [load(h) for h in q["messages"]]
                if "tools" in q:
                    q["tools"] = load(q["tools"])
                data = encode(rec)
            else:
                data = (unpacked / "files" / rel).read_bytes()
            if sha(data) != info["sha256"] or len(data) != info["bytes"]:
                raise ValueError("Output checksum mismatch: " + name)
            out = stage / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        stage.rename(dest)
    return len(index)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("op", choices=("pack", "restore"))
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    print((pack if a.op == "pack" else restore)(a.source, a.dest))
