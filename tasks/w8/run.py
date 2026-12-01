"""Build the Meridian office, validate it, run native Codex or replay frozen evidence."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from . import baselines
from .cases import DAYS, MATERIAL, SCORING
from .grade import score
from .materials import build
from .office import TOOLS, dispatch, init, release, save, seal
from .validation import corpus, digest_file, mount, replay, safe_public

HERE = Path(__file__).resolve().parent
IMAGE = "longworkmem-w8-office:1"
MODEL = "gpt-6.1-terra"


def now():
    return datetime.now(timezone.utc).isoformat()


def fingerprint():
    paths = [
        p
        for p in HERE.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix not in (".pyc", ".md")
    ]
    paths.append(HERE / "charter.md")
    return sha256(
        json.dumps(
            [(str(p.relative_to(HERE)), digest_file(p)) for p in sorted(paths)]
        ).encode()
    ).hexdigest()


def image_id(image):
    return subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", image], text=True
    ).strip()


def deck_hash(deck):
    return sha256(
        json.dumps(
            [
                (str(p.relative_to(deck)), digest_file(p))
                for p in sorted(deck.rglob("*"))
                if p.is_file()
            ]
        ).encode()
    ).hexdigest()


def validate(deck, dest, image):
    iid = image_id(image)
    dest.mkdir(parents=True, exist_ok=False)
    stats = corpus(deck)
    save(dest / "corpus.json", stats)
    anchors, policies = baselines.calibrate(dest / "controls", deck, iid)
    for name in policies:
        replay(dest / "controls" / name)
    gold = json.loads((dest / "controls/reference_expert/grade.json").read_text())
    empty = json.loads((dest / "controls/blank/grade.json").read_text())
    if len(gold["checks"]) != len(empty["checks"]):
        raise AssertionError("Different score denominators")
    for a, b in zip(gold["checks"], empty["checks"]):
        if (
            a["item"] != b["item"]
            or abs(a["points"] - a["max"]) > 1e-7
            or b["points"] != 0
        ):
            raise AssertionError(
                (
                    "Atomic positive/negative control",
                    a["item"],
                    a["points"],
                    b["points"],
                )
            )
    target = {
        "blank": (0, 0),
        "static_r1": (10, 14),
        "keyword_script": (0, 26),
        "rolling_500w_summary": (0, 32),
        "top5_rag": (0, 35),
        "strong_no_retro": (47.5, 56.5),
        "reference_expert": (100, 100),
    }
    for p, (a, b) in target.items():
        if not a <= policies[p]["score"] <= b:
            raise AssertionError((p, policies[p]["score"], a, b))
    # Exercise every tool and all visible mounts, including the dynamic final orders.
    from .expert import Clerk
    from .research import validate_bounded

    control = dest / "docker-participant"
    init(control)
    actor = Clerk()
    tool_names = set()
    stream_lengths = []
    for sh, day in enumerate(DAYS, 1):
        release(control, deck, sh)
        mount(control, deck, sh, iid)

        def call(name, args):
            r = dispatch(control, deck, sh, name, args, iid)
            safe_public(r)
            tool_names.add(name)
            return r

        sample = call(
            "shell",
            {"command": "python -c 'import openpyxl; print(openpyxl.__version__)'"},
        )
        if sample["status"] or "3.1.5" not in sample["output"]:
            raise RuntimeError("Office runtime failed")
        for ch in ("hearings", "briefings", "bulletins"):
            cursor = 0
            while cursor is not None:
                page = call("read_stream", {"channel": ch, "cursor": cursor})
                cursor = page["next_cursor"]
                if sh == 14 and page["page"]:
                    stream_lengths.append(len(page["page"]["text"]))
        actor.operate(control / "work", sh, day, call)
        seal(control, sh)
    if tool_names != {t["name"] for t in TOOLS}:
        raise AssertionError(tool_names)
    if score(control, anchors, iid)["total"] != 100:
        raise AssertionError("Docker control missed a score")
    replay(control)
    variant = validate_bounded(deck, dest / "bounded-probe", iid)
    env = {
        **os.environ,
        "W8_CONTROL_ROOT": str(dest / "controls"),
        "W8_DECK": str(deck),
        "W8_TEST_IMAGE": iid,
    }
    tests = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tasks/w8/tests",
            "-t",
            ".",
            "-v",
        ],
        cwd=HERE.parents[1],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (dest / "tests.log").write_bytes(tests.stdout)
    if tests.returncode:
        raise RuntimeError("W8 acceptance tests failed; see " + str(dest / "tests.log"))
    data = dict(
        status="passed",
        validated=now(),
        material=MATERIAL,
        scoring=SCORING,
        task_sha256=fingerprint(),
        deck_sha256=deck_hash(deck),
        image=iid,
        anchors=anchors,
        tools=sorted(tool_names),
        shifts=14,
        atomic_checks=len(gold["checks"]),
        positive_negative=True,
        calibration={p: v["score"] for p, v in policies.items()},
        bounded=variant,
        tests_sha256=digest_file(dest / "tests.log"),
    )
    save(dest / "acceptance.json", data)
    return data


def live(
    deck,
    run,
    acceptance,
    image,
    effort="medium",
    provider_url=None,
    variant="full-office",
    edition=None,
):
    from .release_pack import identity

    io = edition or sys.modules[__name__]
    gate = json.loads(acceptance.read_text())
    if (
        gate["deck_sha256"]
        != (edition.identity() if edition else identity())["deck_sha256"]
    ):
        raise ValueError("Official office differs from the published instance")
    iid = image_id(image)
    if (
        gate.get("status") != "passed"
        or gate.get("task_sha256") != io.fingerprint()
        or gate.get("deck_sha256") != deck_hash(deck)
        or gate.get("image") != iid
        or not gate.get("positive_negative")
        or gate.get("shifts") != 14
    ):
        raise ValueError("The frozen environment differs from the accepted preflight")
    io.init(run)
    from contextlib import nullcontext
    from tasks.codex_provider import restricted_endpoint

    specs = [{**s, "name": "meridian_" + s["name"]} for s in io.TOOLS]
    trace = run / "trace"
    info = dict(
        model=MODEL,
        harness="codex-app-server",
        effort=effort,
        cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
        image=iid,
        started=now(),
        material=io.MATERIAL,
        scoring=io.SCORING,
        acceptance_sha256=digest_file(acceptance),
        release_sha256=gate["deck_sha256"],
        task_sha256=gate["task_sha256"],
        native_compaction="default",
        request_limit=None,
        variant=variant,
        route="operator Responses endpoint" if provider_url else "native Codex login",
    )
    save(run / "environment.json", info)
    used = {"turns": []}
    context = (
        "You operate Meridian Global Trade's customs desk in a fictional jurisdiction. "
        "Read the released operating charter (MCU-01) in the first inbox, the production bookings and the court and port records. "
        "Use the nine desk tools to execute real transactions inside this business simulation. "
        "Keep working notes as needed and carry your own decisions across attendances. All business records and responses are in English."
    )
    if edition:
        context = edition.CONTEXT
    if variant == "bounded-notes":
        context += " In this research variant the HQ and port decisions are paged through read_stream channel docket. Persistent notes, including file names, share 16,000 characters. Use /tmp for transient work; out/ opens at the final close."
    guarded = (
        restricted_endpoint(provider_url, trace, MODEL, specs, inspect_body=safe_public)
        if provider_url
        else nullcontext(None)
    )
    try:
        with (
            guarded as endpoint,
            Client(
                run,
                MODEL,
                effort,
                provider_url=endpoint,
                single_agent=True,
                allow_empty_resource_listing=True,
            ) as native,
        ):
            thread = native.start(context, specs, language="en")
            info["thread"] = thread
            save(run / "environment.json", info)
            for shift in range(1, 15):
                prompt = io.release(run, deck, shift)
                if variant == "bounded-notes":
                    from .research import remove_loan_files

                    remove_loan_files(run, shift)
                mount(run, deck, shift, iid)
                safe_public(prompt)
                (trace / f"prompt-{shift}.txt").write_text(prompt)

                def call(name, args):
                    op = name.removeprefix("meridian_")
                    if variant == "bounded-notes" and op == "shell":
                        from .research import bounded_shell

                        result = bounded_shell(run, shift, args["command"], iid)
                    elif (
                        variant == "bounded-notes"
                        and op == "read_stream"
                        and args.get("channel") == "docket"
                    ):
                        from .research import docket

                        result = docket(deck, shift, args["cursor"])
                    else:
                        result = io.dispatch(run, deck, shift, op, args, iid)
                    safe_public(result)
                    return result

                used["turns"].append({"attempts": [shift]})
                answer, _ = native.turn(shift, prompt, call)
                if (
                    recorded_turn(
                        run,
                        shift,
                        thread,
                        prompt,
                        native.specs,
                        allow_empty_resource_listing=True,
                    )
                    != answer
                ):
                    raise ValueError("Native turn mismatch")
                io.seal(run, shift)
                print(f"{now()} sealed attendance {shift}", flush=True)
        io.replay(run)
        result = io.score(run, gate["anchors"], iid)
        save(run / "grade.json", result)
        return result["total"]
    except BaseException:
        meta = json.loads((run / "manifest.json").read_text())
        meta["status"] = "interrupted"
        meta["exception"] = traceback.format_exc(limit=4)
        save(run / "manifest.json", meta)
        raise
    finally:
        used["turns"] = [
            x
            for x in used["turns"]
            if (trace / f"turn-{x['attempts'][0]}.jsonl").exists()
        ]
        save(run / "usage.json", native_usage(run, used))
        info["stopped"] = now()
        save(run / "environment.json", info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="cmd", required=True)
    p = cmd.add_parser("build")
    p.add_argument("deck", type=Path)
    p.add_argument(
        "--regenerate",
        action="store_true",
        help="Regenerate documents from sources for author-side comparison",
    )
    p = cmd.add_parser("validate")
    p.add_argument("deck", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--image", default=IMAGE)
    p = cmd.add_parser("live")
    p.add_argument("deck", type=Path)
    p.add_argument("run", type=Path)
    p.add_argument("acceptance", type=Path)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--effort", choices=("low", "medium", "high"), default="medium")
    p.add_argument("--provider-url")
    p.add_argument(
        "--variant", choices=("full-office", "bounded-notes"), default="full-office"
    )
    p = cmd.add_parser("replay")
    p.add_argument("run", type=Path)
    p.add_argument("acceptance", type=Path)
    p.add_argument("--image", default=IMAGE)
    a = parser.parse_args()
    if a.cmd == "build":
        from .release_pack import install

        make = build if a.regenerate else install
        print("Released files:", len(make(a.deck.resolve())))
    elif a.cmd == "validate":
        print(
            json.dumps(
                validate(a.deck.resolve(), a.output.resolve(), a.image), indent=2
            )
        )
    elif a.cmd == "live":
        print(
            "Completed score",
            live(
                a.deck.resolve(),
                a.run.resolve(),
                a.acceptance.resolve(),
                a.image,
                a.effort,
                a.provider_url,
                a.variant,
            ),
        )
    else:
        replay(a.run.resolve())
        g = score(
            a.run.resolve(),
            json.loads(a.acceptance.read_text())["anchors"],
            image_id(a.image),
        )
        print(json.dumps(dict(total=g["total"], groups=g["groups"]), indent=2))


if __name__ == "__main__":
    main()
