"""Virtual names never resolve to the host filesystem. Archive releases are immutable."""

from hashlib import sha256


class DeskError(ValueError):
    """A public request that has no game effect."""


def name(value):
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
        raise DeskError("Supply a nonempty relative name.")
    if any(part in ("", ".", "..") for part in value.split("/")) or "\\" in value:
        raise DeskError("Use a relative path within this collection.")
    value.encode("utf-8")
    return value


def offset(value):
    if type(value) is not int or value < 0:
        raise DeskError("Offset must be a nonnegative integer.")
    return value


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


class Archive:
    def __init__(self):
        self.documents = {}

    def release(self, path, body):
        path = name(path)
        if path in self.documents:
            raise ValueError("A published archive is immutable")
        self.documents[path] = body

    def access(self, op, path=None, prefix="", offset_at=0):
        pos = offset(offset_at)
        if op == "list":
            if not isinstance(prefix, str):
                raise DeskError("Prefix must be text.")
            rows = sorted(k for k in self.documents if k.startswith(prefix))
            page = rows[pos : pos + 64]
            return {
                "paths": page,
                "total": len(rows),
                "next": pos + len(page) if pos + len(page) < len(rows) else None,
            }
        if op == "read":
            key = name(path)
            if key not in self.documents:
                raise DeskError("No released document with this name.")
            body = self.documents[key]
            return {"path": key, "offset": pos, "text": body[pos:]}
        raise DeskError("Archive supports list and read.")


class Notebook:
    def __init__(self):
        self.pages = {}
        self.history = []

    def access(self, op, key=None, text=None, *, epoch, turn):
        if op == "list":
            return {"names": sorted(self.pages)}
        key = name(key)
        if op == "read":
            if key not in self.pages:
                raise DeskError("No note with this name.")
            return {"name": key, "text": self.pages[key]}
        if op not in ("write", "delete"):
            raise DeskError("Choose list, read, write or delete.")
        before = self.pages.get(key)
        if op == "write":
            if not isinstance(text, str):
                raise DeskError("The new note must be text.")
            encoded = text.encode("utf-8")
            checksum = sha256(encoded).hexdigest()
            self.pages[key] = text
        else:
            if before is None:
                raise DeskError("No note with this name.")
            del self.pages[key]
        self.history.append(
            {
                "epoch": epoch,
                "turn": turn,
                "op": op,
                "name": key,
                "overwrite": before is not None and op == "write",
                "previous": digest(before) if before is not None else None,
                "digest": checksum if op == "write" else None,
                "written_bytes": len(encoded) if op == "write" else 0,
            }
        )
        return {"name": key, "ok": True}
