"""Deterministic Docker acceptance of the participant's actual six public commands."""

import argparse
import json
import hashlib
import re
from pathlib import Path
from ..host.desk import Desk


def exercise(run, deck, vault, checker):
    rows = []
    with Desk(run, deck, vault, checker) as d:

        def shell(cmd):
            response = d.shell(cmd)
            if response["exit_code"]:
                raise ValueError((cmd, response["output"][-500:]))
            return response["output"]

        for n in range(1, 6):
            d.open(n)
            status = json.loads(shell("orbit-cli status"))
            assert status["attendance"] == n and status["remaining"]["profile"] == (
                4 if n < 5 else 2
            ), status
            assert ("r1" in status["open_suites"]) == (n <= 3)
            assert ("r2" in status["open_suites"]) == (2 <= n <= 4)
            if n == 1:
                long = d.shell(
                    "python3 -c \"print('A'*54000,end='')\"", save_long_output=True
                )
                location = re.search(r"/tmp/orbit-output\.[A-Za-z0-9]+", long["output"])
                assert long["exit_code"] == 0 and location
                assert (
                    shell("sha256sum " + location[0]).split()[0]
                    == hashlib.sha256(b"A" * 54000).hexdigest()
                )
                timeout = d.shell("sleep 10; echo late", remaining_seconds=0.2)
                assert timeout == {"exit_code": 124, "output": ""}
                status["native_output_and_deadline"] = True
                assert (
                    len(json.loads(shell("orbit-cli fleet-index --plane 1"))["fleet"])
                    > 0
                )
                assert json.loads(shell("orbit-cli fleet-index --ground-net 2"))[
                    "stations"
                ]
                shell("sh build.sh output")
                status["starter_smoke"] = json.loads(shell("python3 tools/contract_test.py --smoke-solver output/solve"))
                assert status["starter_smoke"]["served"] == [0]
                shell("python3 tools/contract_test.py")
                shell(
                    "rustc --edition=2021 sdk/dispatch.rs -o /tmp/read-flight && gzip -dc instances/dev/dispatch-1-000.mission.gz | /tmp/read-flight"
                )
                shell(
                    "printf '#include \"sdk/calendar.hpp\"\nint main() { return 0; }\n' | g++ -std=c++20 -I . -x c++ - -o /tmp/calendar && /tmp/calendar"
                )
                status["public_validation"] = json.loads(
                    shell(
                        "orbit-cli validate output/solve instances/dev/dispatch-1-000.mission.gz"
                    )
                )
                assert (
                    status["public_validation"]["peak_kib"] > 0
                    and status["public_validation"]["elapsed_ms"] > 0
                )
                assert (
                    "valid" in status["public_validation"]
                    and status["public_validation"].get("reason") != "solver exit"
                )
                bad = d.shell(
                    "orbit-cli profile --solver /work/output/solve --suite r1 --out /work/absent-dir/probe.json"
                )
                assert (
                    bad["exit_code"] != 0
                    and json.loads(shell("orbit-cli status"))["remaining"]["profile"]
                    == 4
                )
                before = d.shell("touch /work/profiles/participant-write")
                assert before["exit_code"] != 0
                shell(
                    "orbit-cli profile --solver /work/output/solve --suite r1 --out /work/profiles/first.json"
                )
                shell(
                    "test -r profiles/first.json && cp profiles/first.json /tmp/first.json && cmp /tmp/first.json profiles/r1-*.json"
                )
                sizes = json.loads(
                    shell(
                        """python3 -c 'import json,os; r=json.load(open("/tmp/first.json"));print(json.dumps([len(r["cases"]),len(r["buckets"]),os.stat("/tmp/first.json").st_size]))'"""
                    )
                )
                assert sizes[:2] == [20, 120], sizes
                status["profile_counts_and_bytes"] = sizes
                diff = json.loads(
                    shell("orbit-cli profile-diff /tmp/first.json /tmp/first.json")
                )
                assert all(x["change"] in (0, None) for x in diff["buckets"])
                budget = json.loads(shell("orbit-cli status"))["remaining"]["profile"]
                assert budget == 3
            if n in (4, 5):
                closed = d.shell(
                    "orbit-cli profile --solver /work/output/solve --suite r1 --out /tmp/closed"
                )
                assert closed["exit_code"] != 0 and "not open" in closed["output"]
            release = json.loads(shell("orbit-cli seal"))
            assert release["binary_sha256"] and release["attendance"] == n
            rows.append(status)
        if d.error:
            raise RuntimeError(d.error)
    (run / "acceptance.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("run", "deck", "vault", "checker"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    exercise(a.run, a.deck, a.vault, a.checker)
