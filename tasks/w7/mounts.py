"""Wait for the office container and scorer to observe the same released or delivered files."""

import hashlib
import json
import time
from pathlib import Path

from tasks.w1.office import shell

from . import mount_scan
from .flow import save


def digest(entries):
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


def verify(run, day, image, *, delivery=False):
    root = run / "work"
    roots = (
        ["out"] if delivery else [f"inbox/{day:02}"] + (["input"] if day == 1 else [])
    )
    if not delivery:
        released = json.loads((run / "trace" / f"release-{day:02}.json").read_text())
        expected = digest(released)
    command = (
        "python3 -I - <<'PYCHECK'\n"
        + Path(mount_scan.__file__).read_text()
        + "\nimport json\nwork=Path.cwd()\n"
        + "assert os.access('out', os.W_OK)\n"
        + "assert not any(Path('..',n).exists() for n in ('desk.db','trace','snapshots','custody'))\n"
        + ('if Path("input/loan").exists(): raise SystemExit(75)\n' if day > 2 else "")
        + f"entries=scan(work,{roots!r},{delivery!r})\n"
        + "print(hashlib.sha256(json.dumps(entries,sort_keys=True).encode()).hexdigest())\nPYCHECK"
    )
    attempts = []
    deadline = time.monotonic() + 300
    while True:
        result = shell(
            root, command, "docker", image=image, check_runtime=True, timeout=180
        )
        if delivery:
            expected = digest(mount_scan.scan(root, roots, True))
        observed = result["output"].strip()
        attempts.append(
            dict(
                status=result["status"],
                digest=observed if result["status"] == 0 else None,
            )
        )
        save(
            run / "trace" / f"mount-{day:02}-{'close' if delivery else 'open'}.json",
            dict(expected=expected, attempts=attempts),
        )
        if result["status"] == 0 and observed == expected:
            return
        if result["status"] not in (0, 75) or time.monotonic() >= deadline:
            raise RuntimeError(
                f"Office file visibility failed at shift {day}: {result['status']} {observed[:160]}"
            )
        time.sleep(5)
