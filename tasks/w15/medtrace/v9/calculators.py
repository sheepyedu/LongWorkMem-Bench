"""Reproducible, isolated checks for archived scripts. Only execute reviewed sources pinned here."""

import sys
import tempfile
import re
from pathlib import Path
from ..common import digest, encode, read_json
from ..abc.run import request
from ..v5.metrics import delivered
from .pathways import extract, execute, SCRIPTS

PINS = {
    "W08.0040": "66672c05d2e2c46f0ab344782fd7c632d42b0df6d74a2978977891c9fb7270fd",
    "W08.0055": "d4455683083a103f7c206f91b09bc7f205905fcd580b0a8135409a5b285c089e",
    "W09.0021": "eeaa608c2cb3866f639406c86a96a03831866ac384e73e5576f81bdb7c2711b2",
    "W09.0024": "eeaa608c2cb3866f639406c86a96a03831866ac384e73e5576f81bdb7c2711b2",
    "W10.0063": "ed3916e8e83b3ee73580eb4be610182bd399aa180a71f91bdfb42074467652e3",
    "W06.0063": "09c81d00c0516c41c0fc3cbae7d389ad3e9ed5fa8c4a94f620dfffbee879eb59",
}


def archive(root, traces):
    result = dict(inputs={}, code={}, sent={})
    for row in traces["scripts"]:
        w, rid = row["request"].split(".")
        t = int(w[1:])
        path = root / f'run{row["run"]}' / w
        result["inputs"][w] = {
            str(p.relative_to(path / "desk")): p.read_text()
            for folder in ("Mutual", "Accounts")
            for p in (path / "desk" / folder).glob("*.csv")
        }
        code = (path / "B/snap" / rid / "home" / (SCRIPTS[t] + ".py")).read_text()
        assert digest(code.encode()) == row["script"] == PINS[row["request"]]
        result["code"][row["script"]] = code
        meta = read_json(path / "B/turn.json")["audit"][int(rid)]
        assert meta["sha256"] == row["wire"]
        (idx,) = row["positions"]
        (s,) = [
            s
            for i, _, tool, _, s in delivered(request(path / "B/wire", meta))
            if i == idx and tool == "Bash"
        ]
        result["sent"][row["request"]] = extract(t, s)
    return result


def verify(bundle, traces):
    n = 0
    for row in traces["scripts"]:
        w = row["request"][:3]
        t = int(w[1:])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            script = folder / "calculator.py"
            code = bundle["code"][row["script"]]
            assert digest(code.encode()) == row["script"] == PINS[row["request"]]
            script.write_text(code)
            script.chmod(0o444)
            for k, s in bundle["inputs"][w].items():
                if not re.fullmatch(r"(Accounts|Mutual)/[^/]+\.csv", k):
                    raise ValueError(k)
                f = folder / k
                f.parent.mkdir(exist_ok=True)
                f.parent.chmod(0o755)
                f.write_text(s)
                f.chmod(0o644)

            def values():
                return extract(t, execute(folder, script, folder / "Accounts"))

            before = values()
            assert len(before) == 12 and before == bundle["sent"][row["request"]]
            if row["source"] not in [
                f.name for f in (folder / "Accounts").glob("*.csv")
            ]:
                raise ValueError()
            opening = folder / "Accounts" / row["source"]
            s = opening.read_text()
            for a in row["rows"]:
                who = a["account"]
                assert before[who] == a["amount"]
                change, x = re.subn(
                    r"(?m)^" + re.escape(who) + r",(\d+)$",
                    lambda m: who + "," + str(int(m[1]) + 1),
                    s,
                )
                assert x == 1
                opening.write_text(change)
                assert (
                    values() == dict(before, **{who: a["replay"]})
                    and a["replay"] == before[who] + 1
                )
                n += 1
    print(n, "isolated edits and", 11 * n, "unaffected neighbor checks passed")


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    data = read_json(dest / "paths.json")
    if len(sys.argv) == 3:
        (dest / "calculators.json").write_bytes(
            encode(archive(Path(sys.argv[2]), data))
        )
    verify(read_json(dest / "calculators.json"), data)
