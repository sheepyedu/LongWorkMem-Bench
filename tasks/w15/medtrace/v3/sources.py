"""Record tool arguments indicating possible retrieval routes. No assumption of successful reads."""

from pathlib import Path
from ..v2.observe import output
from ..common import encode, read_json, write_atomic
from ..abc.release import clean
import sys
import re
from collections import Counter


def sources(z, dest):
    d = {}
    for folder in sorted(z.glob("run[12]")):
        out = {}
        for w in sorted(folder.glob("W*/B/wire")):
            rec = {}
            for arm in ["B", "A"]:
                wire = w.parents[1] / arm / "wire"
                if not (wire / "audit.json").exists():
                    continue
                rows = read_json(wire / "audit.json")
                tags = {
                    "local_history": [],
                    "temporary_files": [],
                    "source_sheet_path": [],
                    "inbox": [],
                    "batch_script": [],
                }
                for m in rows:
                    t, a = output(wire, m)
                    for name, pat in [
                        ("local_history", r"\.claude/projects|\.jsonl"),
                        ("temporary_files", r"/tmp/"),
                        ("source_sheet_path", "answers.json"),
                        ("inbox", "Inbox.md"),
                        ("batch_script", r"python3?\b"),
                    ]:
                        if re.search(pat, a):
                            tags[name].append(m["id"])
                retries = wire / "retries.log"
                rec[arm] = dict(
                    events=tags,
                    retry_codes=Counter(
                        line.split()[-1] for line in retries.read_text().splitlines()
                    )
                    if retries.exists()
                    else {},
                )
            out[w.parents[1].name] = rec
        d[folder.name] = out
        for k, v in out.items():
            if v["B"]["events"]["local_history"]:
                print(folder.name, k, "history", v["B"]["events"]["local_history"][:5])
    write_atomic(dest / "sources.json", clean(encode(d)))


if __name__ == "__main__":
    sources(Path(sys.argv[1]), Path(sys.argv[2]))
