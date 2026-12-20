"""Read the verified local archive in memory. Export only item positions and digests."""

from contextlib import contextmanager
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w11.abc import facts


def digest(x):
    return hashlib.sha256(x).hexdigest()


def fingerprint(x):
    return digest(json.dumps(x, sort_keys=True, ensure_ascii=False).encode())


@contextmanager
def archive(path):
    with subprocess.Popen(
        ["zstd", "-d", "-q", "--long=25", "-c", str(path)], stdout=subprocess.PIPE
    ) as z:
        with tarfile.open(fileobj=z.stdout, mode="r|") as tar:

            def files():
                for entry in tar:
                    if entry.isfile():
                        yield entry.name, tar.extractfile(entry).read()

            yield files()
        z.stdout.close()


def projected(payload):
    for msg in payload["messages"]:
        if msg["role"] != "user" or not isinstance(msg["content"], list):
            continue
        for block in msg["content"]:
            if block.get("type") != "tool_result":
                continue
            raw = block.get("content", "")
            if isinstance(raw, list):
                raw = "\n".join(v.get("text", "") for v in raw)
            try:
                x = json.loads(raw, object_pairs_hook=facts.unique)
            except (ValueError, RecursionError):
                continue
            if (
                isinstance(x, dict)
                and isinstance(x.get("output"), str)
                and "status" in x
            ):
                block["content"] = x["output"]
    return payload


def opening(body):
    x = copy.deepcopy(body)
    x.pop("metadata", None)
    for a in reversed(x["messages"]):
        if a["role"] != "user":
            continue
        if isinstance(a["content"], str):
            if a["content"].startswith("Window "):
                a["content"] = a["content"].split("Standing instructions in ", 1)[-1]
                break
        else:
            found = False
            for t in a["content"]:
                if t.get("text", "").startswith("Window "):
                    t["text"] = t["text"].split("Standing instructions in ", 1)[-1]
                    found = True
            if found:
                break
    return fingerprint(x)


def measure(root, h, role):
    path = root / role / "requests.tar.zst"
    q = h[role]
    assert digest(path.read_bytes()) == q["archive"]
    keep = {}
    valid = {a["id"]: a for a in q["wire"] if not a.get("probe") and a["status"] == 200}
    header = min(valid)
    if role == "B":
        keep = {
            k
            for x in q["observations"].values()
            for k in [x["first"], x["submit"]]
            if k
        }
    seen = set()
    answer = set()
    equiv = {}
    cache = {}
    with archive(path) as files:
        for name, raw in files:
            number = Path(name).name.split(".")[0]
            if not name.startswith("wire/") or number not in valid:
                continue
            if name.endswith(".response"):
                assert digest(raw) == valid[number]["response"]
                answer.add(number)
            if name.endswith(".request.json"):
                assert digest(raw) == valid[number]["request"]
                seen.add(number)
                if number == header:
                    first = opening(json.loads(raw))
                if number in keep:
                    value = projected(json.loads(raw))
                    detected = facts.visible(h["leaves"], value, [], cache)
                    equiv[number] = {
                        k: v
                        for k, v in detected.items()
                        if k not in q["evidence"][number]
                    }
    assert seen == answer == set(valid)
    return first, equiv


def export(base, n):
    root = base / f"R{n:02}"
    h = json.loads((root / "seal.json").read_bytes())
    a, _ = measure(root, h, "A")
    z, hit = measure(root, h, "B")
    return dict(A_prefix=a, B_prefix=z, matched=a == z, additional=hit)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        p = Path(name)
        for n in range(1, 8):
            f = p / f"R{n:02}"
            if (f / "seal.json").exists():
                v = export(p, n)
                (f / "projection.json").write_text(json.dumps(v))
                print(
                    p.name,
                    n,
                    v["matched"],
                    sum(len(r) for r in v["additional"].values()),
                    flush=True,
                )
