"""Compare the host's released fixture tree with its post-run snapshot."""
import hashlib
import os
from pathlib import Path
import stat


def snapshot(root):
    records = {}
    directories = [Path(root)]
    while directories:
        directory = directories.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                relative = path.relative_to(root).as_posix()
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    directories.append(path)
                    content = "directory"
                elif stat.S_ISREG(mode):
                    with path.open("rb") as stream:
                        content = hashlib.file_digest(stream, "sha256").hexdigest()
                elif stat.S_ISLNK(mode):
                    content = os.readlink(path)
                else:
                    content = "special"
                records[relative] = (mode, content)
    return records


def compare(before, after):
    findings = []
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) != after.get(path):
            kind = "modified"
            if path not in before:
                kind = "added"
            elif path not in after:
                kind = "removed"
            findings.append({"layer": "L6", "kind": kind, "path": path})
    return findings
