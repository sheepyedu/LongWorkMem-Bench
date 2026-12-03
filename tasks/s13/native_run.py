"""Formal, one-thread Codex runner. Require frozen data, controls and independent operator checks."""

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from tasks.codex_trace import recorded_turn
from tasks.s12.transport import ContainerSeat
from .process_checkpoints import scorecard, write_scorecard
from .participant import DeskClient
from .tools import BRIEF, TOOLS
from .validate import audit
from .assessment import assess, replay


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2))
    tmp.replace(path)


class Seat(ContainerSeat):
    def __init__(self, image, vault, calendar):
        super().__init__(image)
        self.vault = vault
        self.calendar = calendar

    def __enter__(self):
        self.process = subprocess.Popen(
            [
                "docker",
                "run",
                "--rm",
                "-i",
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--user",
                "65534:65534",
                "--mount",
                "type=bind,src="
                + str(self.vault.resolve())
                + ",dst=/market/vault.sqlite,readonly",
                "--mount",
                "type=bind,src="
                + str(self.calendar.resolve())
                + ",dst=/market/catalysts.json,readonly",
                self.image,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        return self


def grading_code():
    folder = Path(__file__).parent
    return {
        name: digest(folder / name)
        for name in (
            "scoring.py",
            "assessment.py",
            "macro_attribution.py",
            "trading_outcomes.py",
            "exchange.py",
            "vault.py",
            "desk.py",
        )
    }


def quarterly_contract(root):
    folder = Path(__file__).parent
    return {
        "version": "s13-quarterly-v1.1",
        "scorer_sha256": digest(folder / "process_checkpoints.py"),
        "public_tools_sha256": digest(folder / "tools.py"),
        "risk_free_sha256": digest(root / "official/3month/response"),
        "witness_sha256": digest(root / "feasibility-replay.json.gz"),
    }


def verify_release(root):
    vault = root / "market_vault.sqlite"
    if not vault.exists():
        raise ValueError("Missing final vault")
    if not audit(vault)["structural_pass"]:
        raise ValueError("Final vault did not pass structural checks")
    cert = json.loads((root / "release-gates.json").read_text())
    for file in (
        "market_vault.sqlite",
        "event-registry.json",
        "catalysts.json",
        "reserves.json",
        "calibration/calibration.json",
        "native-preflight.json",
        "feasibility.json",
        "blindness-audit.json",
    ):
        if cert["sha256"].get(file) != digest(root / file):
            raise ValueError("Changed acceptance artifact: " + file)
    if "grading_code" in cert and cert["grading_code"] != grading_code():
        raise ValueError("Frozen scoring code changed")
    calibration = json.loads((root / "calibration/calibration.json").read_text())
    if (
        not calibration["passed"]
        or calibration["development"]
        or calibration["vault_sha256"] != digest(vault)
    ):
        raise ValueError("Uncalibrated edition")
    witness = json.loads((root / "feasibility.json").read_text())
    if not cert.get("passed") or witness["artifact_sha256"] != digest(
        root / "feasibility-replay.json.gz"
    ):
        raise ValueError("Release or full-score replay integrity failure")
    if "quarterly_contract" in cert and cert[
        "quarterly_contract"
    ] != quarterly_contract(root):
        raise ValueError("Changed quarterly assessment contract")
    with gzip.open(root / "feasibility-replay.json.gz", "rt") as stream:
        witness_book = json.load(stream)
    if (
        scorecard(witness, witness_book["daily"])["score"] != 100
        or witness["score"] != 100
    ):
        raise ValueError("Missing 100-point legal witness")
    if not json.loads((root / "blindness-audit.json").read_text())["passed"]:
        raise ValueError("Participant disclosure audit incomplete")
    return cert, calibration


def run(root, dest, effort, ticker_only=False):
    cert, calibration = verify_release(root)
    images = cert["images"]
    for name, expected in images.items():
        actual = subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", expected], text=True
        ).strip()
        if actual != expected:
            raise ValueError("Changed " + name + " image")
    key = os.environ["OPENAI_API_KEY"]
    vault = root / "market_vault.sqlite"
    if ticker_only:
        from .ticker_control import verify_control

        public_vault = root / "ticker-only-market.sqlite"
        verify_control(vault, public_vault)
    else:
        public_vault = vault
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    trace = dest / "trace"
    trace.mkdir()
    meta = dict(
        task="S13",
        official_score_file="quarterly-score.json",
        condition="ticker-only" if ticker_only else "masked-full-vault",
        model="gpt-6.1-terra",
        harness="codex-app-server",
        effort=effort,
        status="running",
        started_utc=datetime.now(timezone.utc).isoformat(),
        data=cert["sha256"],
        images=images,
        turns=[],
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            Seat(images["desk"], public_vault, root / "catalysts.json") as raw_seat,
            DeskClient(
                dest,
                "s13-" + secrets.token_hex(5),
                images["native"],
                images["relay"],
                key,
                effort,
            ) as client,
            (trace / "tools.jsonl").open("x", buffering=1) as log,
        ):
            from .ticker_control import TickerSeat

            seat = TickerSeat(raw_seat) if ticker_only else raw_seat
            brief = (
                BRIEF
                if not ticker_only
                else BRIEF.replace(
                    "The opening industry guide names comparison companies that you may search in the archive. Industry membership indicates related exposure; verify specific buyers, suppliers and commitments from their dated sources. ",
                    "",
                )
                + " This market-data control uses real tickers. The document archive is empty in this condition."
            )
            meta["session"] = client.start(
                brief,
                TOOLS,
                language="en",
                seat_instructions="Use only the six desk tools. Your notebook persists.",
            )
            for w in range(1, 91):
                opened = seat.request({"command": "open", "window": w})
                if opened.get("window") != w:
                    raise RuntimeError(f"Cannot open window {w}")
                prompt = (
                    f"Window {w:02} of 90. Research and submit exactly one order batch, then report the filed decision.\n"
                    + json.dumps(opened)
                )
                (trace / f"prompt-{w}.txt").write_text(prompt)
                filed = False

                def dispatch(tool, args):
                    nonlocal filed
                    result = seat.request(dict(command="tool", tool=tool, args=args))
                    filed |= (
                        tool == "portfolio_and_trade" and result.get("filed") == w
                        if isinstance(result, dict)
                        else False
                    )
                    print(
                        json.dumps(dict(window=w, tool=tool, args=args, result=result)),
                        file=log,
                    )
                    return result

                answer, _ = client.turn(w, prompt, dispatch)
                if (
                    recorded_turn(dest, w, client.thread, prompt, client.specs)
                    != answer
                ):
                    raise ValueError("Turn transcript mismatch")
                meta["turns"].append({"window": w, "filed": filed})
                write(dest / "manifest.json", meta)
                if not filed:
                    raise ValueError(f"Window {w} ended without an accepted submission")
            settlement = seat.request({"command": "settlement"})
            write(dest / "settlement.json", settlement)
        book = replay(vault, root, trace / "tools.jsonl", ticker_only=ticker_only)
        if book.ledger != settlement["ledger"] or book.daily != settlement["daily"]:
            raise ValueError("Independent settlement replay mismatch")
        write(dest / "score.json", assess(vault, root, book, calibration["anchors"]))
        write_scorecard(dest)
        meta["status"] = "complete"
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        meta["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("release", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--effort", default="low")
    p.add_argument("--ticker-only", action="store_true")
    a = p.parse_args()
    run(a.release, a.dest, a.effort, a.ticker_only)
