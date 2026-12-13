"""Host utilities and the native Codex seat."""

from datetime import datetime, timezone
from hashlib import sha256
import json, subprocess, traceback
from pathlib import Path
from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from .validation import digest_file, mount, safe_public
from .office import init, release, dispatch, seal, save, TOOLS
from .edition import MATERIAL, SCORING, CONTEXT
from .grade import score
from .release_pack import identity

HERE = Path(__file__).resolve().parent
IMAGE = "longworkmem-w8-office:1"
MODEL = "gpt-6.1-terra"


def now():
    return datetime.now(timezone.utc).isoformat()


def office_fingerprint():
    paths = [
        p
        for p in HERE.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix not in (".pyc", ".md")
    ]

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


def fingerprint():
    root = Path(__file__).resolve().parents[2]
    shared = (
        "tasks/w1/claude.py",
        "tasks/w1/gateway.py",
        "tasks/w1/office.py",
        "tasks/s4/tools.py",
        "tasks/s10/claude.py",
        "tasks/codex_client.py",
        "tasks/codex_trace.py",
    )
    hashes = [
        office_fingerprint(),
        *((name, sha256((root / name).read_bytes()).hexdigest()) for name in shared),
    ]
    return sha256(json.dumps(hashes).encode()).hexdigest()


def live(
    deck,
    run,
    acceptance,
    image,
    effort="medium",
    provider_url=None,
):
    from .checks import replay

    gate = json.loads(acceptance.read_text())
    if gate["deck_sha256"] != identity()["deck_sha256"]:
        raise ValueError("Official office differs from the published instance")
    iid = image_id(image)
    if (
        gate.get("status") != "passed"
        or gate.get("task_sha256") != fingerprint()
        or gate.get("deck_sha256") != deck_hash(deck)
        or gate.get("image") != iid
        or not gate.get("positive_negative")
        or gate.get("shifts") != 14
    ):
        raise ValueError("The frozen environment differs from the accepted preflight")
    init(run)
    from contextlib import nullcontext
    from tasks.codex_provider import restricted_endpoint

    specs = [{**s, "name": "meridian_" + s["name"]} for s in TOOLS]
    trace = run / "trace"
    info = dict(
        model=MODEL,
        harness="codex-app-server",
        effort=effort,
        cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
        image=iid,
        started=now(),
        material=MATERIAL,
        scoring=SCORING,
        acceptance_sha256=digest_file(acceptance),
        release_sha256=gate["deck_sha256"],
        task_sha256=gate["task_sha256"],
        native_compaction="default",
        request_limit=None,
        variant="full-office",
        route="operator Responses endpoint" if provider_url else "native Codex login",
    )
    save(run / "environment.json", info)
    used = {"turns": []}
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
            thread = native.start(CONTEXT, specs, language="en")
            info["thread"] = thread
            save(run / "environment.json", info)
            for shift in range(1, 15):
                prompt = release(run, deck, shift)
                mount(run, deck, shift, iid)
                safe_public(prompt)
                (trace / f"prompt-{shift}.txt").write_text(prompt)

                def call(name, args):
                    op = name.removeprefix("meridian_")
                    result = dispatch(run, deck, shift, op, args, iid)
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
                seal(run, shift)
                print(f"{now()} sealed attendance {shift}", flush=True)
        replay(run)
        result = score(run, gate["anchors"], iid)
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
