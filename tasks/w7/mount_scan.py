"""Fingerprint regular files using paths relative to the office drive."""

import hashlib
import os
import stat
from pathlib import Path


def scan(work, roots, delivery):
    result = {}
    for directory in roots:
        for top, dirs, names in os.walk(work / directory, followlinks=False):
            for name in names:
                p = Path(top) / name
                info = p.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                if delivery and (info.st_nlink != 1 or info.st_size > 32 * 1024 * 1024):
                    continue
                result[p.relative_to(work).as_posix()] = hashlib.sha256(
                    p.read_bytes()
                ).hexdigest()
    return result
