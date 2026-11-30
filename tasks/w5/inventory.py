"""Fingerprint all public static releases, including recalled loan exhibits."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from tasks.w1.runstate import prepare
from .case import DAYS, MATERIAL
from .materials import release


def measure():
    with TemporaryDirectory() as tmp:
        work = prepare(Path(tmp) / "preview")
        paths = {}
        words = []
        stages = []
        for t in DAYS:
            release(work, t)
            before = len(paths)
            for folder in [work / "inbox" / f"shift-{t:02}"] + (
                [work / "input"] if t == 1 else []
            ):
                for path in sorted(folder.rglob("*")):
                    if path.is_file():
                        name = path.relative_to(work).as_posix()
                        paths[name] = sha256(path.read_bytes()).hexdigest()
                        if path.suffix in (".md", ".eml"):
                            words.append(
                                sum(
                                    any(ch.isalpha() for ch in token)
                                    for token in path.read_text().split()
                                )
                            )
            stages.append(len(paths) - before)
        return dict(
            material=MATERIAL,
            static_files=len(paths),
            released_by_shift=stages,
            formats=dict(Counter(Path(n).suffix for n in paths)),
            narratives=len(words),
            median_words=median(words),
            max_words=max(words),
            over_200_words=sum(n >= 200 for n in words),
            over_1000_words=sum(n >= 1000 for n in words),
            sha256=sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest(),
        )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
