"""Post hoc path-version experiment. Never replace a recorded omission."""

import sys
from pathlib import Path
import shutil
from ..common import read_json, encode, write_atomic
from ..abc.measure import parse, action
from ..abc.run import request
from ..abc.desk import fingerprint
from ..v2.run import call
from .desk import v1, order, require


def run(root, w="W02"):
    prev = f"W{int(w[1:]) - 1:02}"
    name = "Inbox-" + w + ".md"
    source = root / prev / "main"
    stage = root / w
    h = fingerprint(source)
    original = read_json(stage / "B/turn.json")
    path = root / ("filename-check" if w == "W02" else "filename-check-" + w)
    desk = path / "desk"
    if not desk.exists():
        shutil.copytree(stage / "desk", desk)
        desk.chmod(0o755)
        (desk / "Inbox.md").rename(desk / name)
        desk.chmod(0o555)
    rows = []
    for label, folder, prompt in [
        ("original", stage / "desk", order(w)),
        ("dated", desk, order(w).replace("Inbox.md", name)),
    ][:: 1 if w == "W02" else -1]:
        x = call(path / label, source, folder, prompt)
        item = parse(x["result"])
        points = [p for p in v1.build(v1.load(), {})[0]["points"] if p["round"] == w]
        first = request(path / label / "wire", x["audit"][0])
        prior = request(stage / "B/wire", original["audit"][0])
        rows.append(
            dict(
                label=label,
                prompt=prompt,
                same_messages_before_prompt=first["messages"][:-1]
                == prior["messages"][:-1],
                submitted=list(item),
                current=sum(p["object"] in item for p in points),
                C=sum(action(p, item.get(p["object"])) for p in points),
                requests=len(x["audit"]),
                compactions=len(x["compact"]),
                source=h,
            )
        )
        require(h == fingerprint(source), "source drift")
        write_atomic(path / "summary.json", encode(rows))
        print(label, rows[-1]["current"], rows[-1]["C"], flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), *sys.argv[2:])
