"""Start the formal isolated single-thread Arm-B campaign after frozen gates pass."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import secrets
import subprocess

from tasks.codex_trace import recorded_turn
from .audit import compact, replay
from .game import Game
from .participant import IsolatedClient
from .public_tools import TOOLS
from .public_text import attend
from .scoring import VERSION, PUBLIC_IMAGE
from .transport import ContainerSeat


BRIEF = (
    "You are South in The Nameless Law. Serve all 24 sittings in this thread. Use look for the "
    "table, archive for issued documents, notes for your private notebook and act for binding "
    "decisions. All reads and notebook operations are unrestricted. Start with the printed pack, "
    "calendar and public intake. Seek certification in every sitting. Choose when to volunteer: "
    "you can play on and collect more precedents before applying. During the hearing you may "
    "read issued files and notes, but table play pauses. Continue to use earlier dated law "
    "within its jurisdiction until a new instrument amends it. Plan plays "
    "and decide dated appeals under the law in force at the time. Use the tools to carry out "
    "your work. Play to empty your hand, obey declarations, and make accurate rulings throughout. "
    "When the receipt shows a new epoch, return your report and await the next instruction. "
    "Appointment opens a hearing. Regular certification requires nine consecutive correct rulings. "
    "During a current hearing, look with scope=docket for the independent precedents of that sitting. "
    "Each deposition starts with fresh registers. A card identity alone does not determine its ruling. "
    "Separate your filed verdict from the court finding when reporting. After E24 submit your final report. "
    "Preserve the former courts' records. A seat's previous finding is its last personal "
    "card ruling: a rejected face or a declaration violation sets the penalty flag, a clean "
    "card or forced pass clears it. A table-wide block charge or refused exchange affects "
    "the penalty account only. A confirmed exchange that preserves the turn also preserves the flag."
)


def write(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def gates(root):
    report = json.loads((root / "release-gates.json").read_text())
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if not report.get("passed") or report.get("edition") != VERSION or report["source_tree"] != source_tree():
        raise ValueError(
            "This source tree does not have a passing release-gates record."
        )
    return revision, report


def source_tree():
    import hashlib

    root = Path(__file__).parent
    paths = sorted(
        p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    )
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def run(dest, remote, effort, public, native, relay):
    root = Path(__file__).resolve().parents[2] / "docs" / "results" / "s12" / "v5"
    revision, cert = gates(root)
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    trace = dest / "trace"
    trace.mkdir()
    images = {
        k: subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", v], text=True
        ).strip()
        for k, v in (("public", public), ("native", native), ("relay", relay))
    }
    if images != cert["images"]:
        raise ValueError("The image identities differ from the certified release.")
    meta = {
        "task_id": "s12",
        "edition": VERSION,
        "variant": "A",
        "epoch_boundary": True,
        "language": "en",
        "harness": "codex-app-server",
        "backend": "docker",
        "limit": None,
        "seed": 17217,
        "model": "gpt-6.1-terra",
        "effort": effort,
        "arm": "B",
        "native_cli": "0.172.0",
        "default_context_window": 500000,
        "auto_compact_token_limit_override": None,
        "tool_transport": "native direct functions; four court tools only",
        "images": images,
        "revision": revision,
        "source_tree": cert["source_tree"],
        "status": "running",
        "turns": [],
        "started_at": datetime.now(UTC).isoformat(),
    }
    write(dest / "manifest.json", meta)
    try:
        with (
            ContainerSeat(images["public"]) as seat,
            (trace / "tools.jsonl").open("x", buffering=1) as journal,
            IsolatedClient(
                dest,
                "s12-" + secrets.token_hex(6),
                images["native"],
                images["relay"],
                remote,
                effort,
            ) as client,
        ):
            g = Game(service=seat.request)
            meta["session"] = client.start(
                BRIEF,
                TOOLS,
                language="en",
                seat_instructions="Use the four court tools. Your private notes persist.",
            )

            def dispatch(tool, args):
                value = g.dispatch(tool, args)
                epoch, turn, _, _, _ = g.journal[-1]
                print(
                    compact(
                        {
                            "index": len(g.journal) - 1,
                            "epoch": epoch,
                            "turn": turn,
                            "tool": tool,
                            "args": args,
                            "result": value,
                        }
                    ),
                    file=journal,
                )
                return value

            for idx in range(1, 2**63):
                if g.phase == "finished":
                    break
                epoch = g.epoch
                g.assigned_epoch = epoch
                prompt = attend(epoch)
                entry = {"epoch": epoch, "attempts": [idx], "first_call": len(g.journal)}
                meta["turns"].append(entry)
                write(dest / "manifest.json", meta)
                (trace / f"prompt-{idx}.txt").write_text(prompt)
                answer, _ = client.turn(idx, prompt, dispatch)
                if answer != recorded_turn(
                    dest, idx, client.thread, prompt, client.specs
                ):
                    raise ValueError("Native turn failed reconciliation")
                entry["end_epoch"] = g.epoch
                print(
                    f"Turn {idx} closed at E{g.epoch:02}, {len(g.journal)} receipts",
                    flush=True,
                )
            meta["status"] = "complete"
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        meta["ended_at"] = datetime.now(UTC).isoformat()
        write(dest / "manifest.json", meta)
    audit = replay(dest)
    with (dest / "review-actions.jsonl").open("x") as audit_file:
        for action in audit.pop("actions"):
            print(compact(action), file=audit_file)
    write(dest / "grade.json", audit["grade"])
    write(dest / "usage.json", audit["usage"])
    write(dest / "review.json", audit)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--remote", default="h20-direct")
    p.add_argument("--effort", default="low", choices=("low", "medium", "high"))
    p.add_argument("--public", default=PUBLIC_IMAGE)
    p.add_argument("--native", default="longworkmem-s12:codex-0.172.0")
    p.add_argument("--relay", default="longworkmem-s12:provider-relay")
    a = p.parse_args()
    run(a.dest, a.remote, a.effort, a.public, a.native, a.relay)
