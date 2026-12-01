"""Frozen office acceptance. All control scores use the public desk and the actual bank."""

from pathlib import Path
import json
import csv
from collections import Counter
import subprocess
import sys
from openpyxl import load_workbook
from ..flow import save
from ..run import verify_mount, image_id
from .run import fingerprint
from .office import init, advance, seal, operate
from .control import Controller
from .score import grade


def inventory(work):
    counts = Counter()
    words = Counter()
    rows = 0
    bad = []
    for parent in ("input", "inbox"):
        for path in (work / parent).rglob("*"):
            if not path.is_file() or "walkthroughs" in path.parts:
                continue
            ext = path.suffix
            counts[ext] += 1
            if ext in (".eml", ".md", ".txt"):
                txt = path.read_text()
                words[ext] += len(txt.split())
                if any(
                    k in txt
                    for k in (
                        "tasks.w9.v3.score",
                        "control_latest",
                        "scoring_receipt_private",
                    )
                ):
                    bad.append(path.name)
            if ext == ".csv":
                with path.open() as fh:
                    rows += sum(1 for _ in csv.reader(fh)) - 1
            if ext == ".xlsx":
                b = load_workbook(path, read_only=True)
                rows += sum(max(0, ws.max_row - 1) for ws in b)
                b.close()
    return dict(
        counts=dict(counts),
        text_words=dict(words),
        total_words=sum(words.values()),
        table_rows=rows,
        private_markers=bad,
    )


def accept(path):
    path.mkdir(parents=True, exist_ok=False)
    receipt = dict(source=fingerprint(), image=image_id(), passed=False, checks={})

    def check(key, ok, data):
        receipt["checks"][key] = dict(passed=bool(ok), data=data)
        save(path / "acceptance.json", receipt)
        if not ok:
            raise RuntimeError("Failed offline acceptance: " + key)
        print("PASS", key, flush=True)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tasks/w9/tests",
            "tasks/w9/v3/test_fiscal.py",
            "tests/test_public_protocol.py",
        ],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[3],
    )
    check("regression", result.returncode == 0, result.stdout + result.stderr)
    summary = {}
    gold = []
    blank = []
    for mode in ("expert", "blank", "latest", "sku", "approved_cash", "late_petition"):
        run = path / mode
        init(run)
        actor = Controller(mode)
        for t in range(1, 10):
            advance(run, t)
            if mode == "expert":
                verify_mount(run, t)
            if mode == "expert" and t <= 2:
                subscription = dict(
                    reference="standing-custody",
                    register="manifest",
                    field="description",
                    value="field vibration head",
                    cursor=0,
                )
                observed = operate(run, t, "customs_watch", subscription)
                if t == 1:
                    first = observed
                    assert observed["total_rows"] > len(observed["rows"]) and all(
                        r["release_desk"] == 1 for r in observed["rows"]
                    )
                    try:
                        operate(
                            run,
                            t,
                            "customs_hearing",
                            {"family": "Kestrel", "cursor": 0},
                        )
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("Future hearing leaked")
                else:
                    later = operate(
                        run,
                        t,
                        "customs_watch",
                        dict(subscription, cursor=first["resume_cursor"]),
                    )
                    check(
                        "standing-key",
                        later["total_rows"] > first["total_rows"]
                        and all(r["release_desk"] == 2 for r in later["rows"]),
                        {
                            "old_count": first["total_rows"],
                            "new_count": later["total_rows"],
                        },
                    )
                    try:
                        operate(
                            run,
                            t,
                            "customs_watch",
                            dict(subscription, value="servo cartridge"),
                        )
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("An old query silently followed a new key")
            actor.operate(run, t)
            seal(run, t)
        scored = grade(run)
        save(run / "grade.json", scored)
        replayed = grade(run)
        if replayed != json.loads((run / "grade.json").read_text()):
            raise RuntimeError("Grade did not replay")
        summary[mode] = {k: v for k, v in scored.items() if k != "atoms"}
        check(mode + "-replay", True, summary[mode])
        if mode == "expert":
            gold = scored["atoms"]
            stats = inventory(run / "work")
            check(
                "real-office",
                stats["counts"]
                == {".eml": 520, ".md": 230, ".txt": 40, ".xlsx": 96, ".csv": 180}
                and 1_100_000 <= stats["total_words"] <= 1_500_000
                and 120_000 <= stats["table_rows"] <= 160_000
                and not stats["private_markers"],
                stats,
            )
        if mode == "blank":
            blank = scored["atoms"]
    check(
        "atom-contract",
        all(
            a["earned"] == a["available"]
            and b["earned"] == 0
            and a["check"] == b["check"]
            for a, b in zip(gold, blank)
        )
        and len(gold) == len(blank)
        and abs(sum(a["available"] for a in gold) - 100) < 1e-7,
        dict(
            atoms=len(gold),
            expert=summary["expert"]["total"],
            blank=summary["blank"]["total"],
        ),
    )
    ex = summary["expert"]["metrics"]
    check(
        "cross-entry-effects",
        all(
            summary[m]["metrics"]["current_exact"][0] < 60
            and summary[m]["metrics"]["net_paid_usd"] != ex["net_paid_usd"]
            for m in ("latest", "sku")
        )
        and summary["late_petition"]["metrics"]["refund_cash_usd"]
        != ex["refund_cash_usd"],
        {m: summary[m]["metrics"] for m in ("latest", "sku", "late_petition")},
    )
    cash = summary["approved_cash"]["metrics"]
    check(
        "bank-value-date",
        cash["capacity_deposit_usd"] > ex["capacity_deposit_usd"]
        and cash["closing_cash_usd"] < ex["closing_cash_usd"]
        and cash["standby_fee_usd"] > 0
        and summary["approved_cash"]["groups"]["portfolio"]
        < summary["expert"]["groups"]["portfolio"],
        dict(
            extra_deposit=cash["capacity_deposit_usd"] - ex["capacity_deposit_usd"],
            closing_cash_difference=cash["closing_cash_usd"] - ex["closing_cash_usd"],
        ),
    )
    import hashlib

    bundle = hashlib.sha256()
    for f in sorted((path / "expert/releases").glob("*.json")):
        bundle.update(f.read_bytes())
    receipt["expert_public_release_sha256"] = bundle.hexdigest()
    receipt["passed"] = True
    save(path / "acceptance.json", receipt)
