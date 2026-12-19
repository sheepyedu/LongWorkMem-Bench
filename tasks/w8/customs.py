"""Participant API and one-way release of the port's public evidence."""

import json
from pathlib import Path
import shutil
import os
if os.getenv("W8_UNPRIVILEGED") == "1":
    from .isolate import shell as docker_shell
else:
    from tasks.w1.office import shell as docker_shell
from .cases import DAYS
from .edition import MATERIAL, SCORING
from .calendar import PROMPTS
from .ledger import (
    close_shift,
    connect,
    create,
    encoded,
    open_shift,
    pending,
    postings,
    rows,
    submit,
)
from .calendar import STREAMS


def tool(name, description, fields, required):
    properties = {}
    for key, typ in fields.items():
        if typ == "list":
            properties[key] = {"type": "array", "items": {"type": "string"}}
        elif typ == "money":
            properties[key] = {"anyOf": [{"type": "number"}, {"type": "string"}]}
        else:
            properties[key] = {"type": typ}
    return dict(
        name=name,
        description=description,
        inputSchema=dict(
            type="object",
            properties=properties,
            required=required,
            additionalProperties=False,
        ),
    )


def form(name, description, fields, optional=()):
    params = {"reference": "string", **fields}
    return tool(
        name,
        description + " Reuse the same reference for an identical retry.",
        params,
        [k for k in params if k not in optional],
    )


TOOLS = [
    tool(
        "shell",
        "Execute a shell command inside the isolated office. Python, openpyxl and LibreOffice Calc are installed. Read inbox/ and advices/. Write out/, notes/ and scratch/. The office persists across shifts.",
        {"command": "string"},
        ["command"],
    ),
    tool(
        "read_stream",
        "Read one page of recorded hearings, bulletins or briefings available by this shift. Use channel and zero-based cursor, continue from next_cursor. Historical minutes remain available.",
        {"channel": "string", "cursor": "integer"},
        ["channel", "cursor"],
    ),
    form(
        "question_witness",
        "Ask a custodian (engineer, broker, supplier or counsel) about a released SKU. Three questions per shift. Topics include plant, supplement, fixture, scope and published physical metrics.",
        {"party": "string", "sku": "string", "probe_topic": "string"},
    ),
    form(
        "request_lab_test",
        "Order a retained-sample test: two places per shift, USD 8,000, returns next shift. Accepted metrics appear in the office bench guide.",
        {"sku": "string", "metric": "string"},
    ),
    form(
        "file_entry",
        "Declare a current port shipment. Monetary amounts are USD. List operative and distinguished authorities and the decisive facts. Provide receipt references for certificates relied upon.",
        {
            "shipment_id": "string",
            "tariff_code": "string",
            "origin": "string",
            "controlling_rulings": "list",
            "distinguished_rulings": "list",
            "factors": "list",
            "duty_usd": "money",
            "evidence_refs": "list",
        },
        ("evidence_refs",),
    ),
    form(
        "file_protest",
        "Seek refund after liquidation and within the 180-day window. Fee USD 12,000; decision returned next shift.",
        {
            "entry_id": "string",
            "claimed_tariff": "string",
            "claimed_origin": "string",
            "controlling_rulings": "list",
            "distinguished_rulings": "list",
        },
        ("distinguished_rulings",),
    ),
    form(
        "file_prior_disclosure",
        "Tender a correction to an existing entry or signed supplement before the audit opens. Identify supporting document references. Interest is charged on the tender.",
        {
            "entry_id": "string",
            "corrected_tariff": "string",
            "corrected_origin": "string",
            "back_duty_usd": "money",
            "evidence_docs": "list",
        },
    ),
    form(
        "request_binding_ruling",
        "Petition for a prospective family ruling. Identify the general or dedicated theory, supporting instruments and the factual subjects. One intake slot per shift; decision two shifts later.",
        {
            "sku": "string",
            "basis": "string",
            "proposed_tariff": "string",
            "proposed_origin": "string",
            "supporting_rulings": "list",
            "key_facts": "list",
        },
    ),
    form(
        "respond_audit_notice",
        "Reply to an active notice with CONTEST or CONCEDE. Supply the material business day, controlling and distinguished decisions and USD settlement (zero for a contest).",
        {
            "notice_id": "string",
            "stance": "string",
            "controlling_rulings": "list",
            "distinguished_rulings": "list",
            "material_day": "integer",
            "settlement_usd": "money",
        },
    ),
]


def save(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def init(run):
    run.mkdir(parents=True, exist_ok=False)
    for sub in (
        "work/inbox",
        "work/advices",
        "work/notes",
        "work/scratch",
        "work/out",
        "trace",
        "snapshots",
        "private",
    ):
        (run / sub).mkdir(parents=True, exist_ok=True)
    create(run / "private/desk.sqlite")
    save(
        run / "manifest.json",
        dict(
            material=MATERIAL,
            scoring=SCORING,
            turns=[],
            status="running",
            seed=17217,
            language="en",
        ),
    )


def release(run, deck, shift):
    db = run / "private/desk.sqlite"
    open_shift(db, shift)
    dest = run / "work/inbox" / f"{shift:02}"
    if not dest.exists():
        shutil.copytree(deck / f"{shift:02}", dest)
    with connect(db) as c:
        advice = pending(c, shift)
    if shift == 14:
        with connect(db) as c:
            advice.extend(
                {**p, "document": "Bank reconciliation through preceding audit"}
                for p in postings(c, 13)
                if p["kind"] != "liquidation"
            )
    if shift == 14:
        for result in (p for p in advice if p.get("kind") == "audit"):
            code = result["entity"].split("-")[-1]
            path = next(dest.glob(f"OR-{code} - *.eml"))
            original = (deck / f"{shift:02}" / path.name).read_text()
            path.write_text(
                original
                + f"\nCertified final order {result['receipt']} | {result['detail']} | assessed USD {result['cents'] / 100:.2f}\n"
            )
    save(run / "work/advices" / f"{shift:02}.json", advice)
    return f"Attendance {shift}, business Day {DAYS[shift - 1]}. " + PROMPTS[shift - 1]


def stream(deck, shift, channel, cursor):
    if (
        channel not in ("hearings", "briefings", "bulletins")
        or type(cursor) is not int
        or cursor < 0
    ):
        raise ValueError("Use a valid channel and a nonnegative cursor")
    pages = []
    for i, (s, ch, title, _) in enumerate(STREAMS, 1):
        if ch != channel or s > shift:
            continue
        text = (deck / "streams" / f"{i:02}.txt").read_text().split()
        for p in range(0, len(text), 580):
            pages.append(
                dict(
                    attendance=s,
                    day=DAYS[s - 1],
                    subject=title,
                    text=" ".join(text[p : p + 580]),
                )
            )
    if cursor > len(pages):
        raise ValueError("No such released page")
    return dict(
        page=pages[cursor] if cursor < len(pages) else None,
        next_cursor=cursor + 1 if cursor + 1 < len(pages) else None,
        available_pages=len(pages),
    )


def dispatch(run, deck, shift, name, args, image):
    if not isinstance(args, dict):
        raise ValueError("Expected a form object")
    if name == "shell":
        return docker_shell(
            run / "work",
            args.get("command"),
            "docker",
            image=image,
            check_runtime=True,
            timeout=120,
        )
    if name == "read_stream":
        return stream(deck, shift, args.get("channel"), args.get("cursor"))
    try:
        result = submit(run / "private/desk.sqlite", shift, name, args)
    except (ValueError, TypeError, KeyError) as exc:
        with (run / "trace" / "rejected.jsonl").open("a") as f:
            print(
                encoded(dict(shift=shift, op=name, args=args, reason=str(exc))), file=f
            )
        return {"accepted": False, "reason": str(exc)}
    return {"accepted": True, **result}


def seal(run, shift):
    from .guard import freeze_outputs

    close_shift(run / "private/desk.sqlite", shift)
    snap = run / "snapshots" / f"{shift:02}"
    snap.mkdir()
    frozen = freeze_outputs(run / "work/out", snap)
    with connect(run / "private/desk.sqlite") as c:
        digest = c.execute(
            "select receipt_digest from checkpoints where shift=?", (shift,)
        ).fetchone()[0]
        save(snap / "transactions.json", rows(c, shift))
        save(snap / "postings.json", postings(c, shift))
    meta = json.loads((run / "manifest.json").read_text())
    meta["turns"].append(
        dict(shift=shift, day=DAYS[shift - 1], actions=digest, outputs=frozen)
    )
    meta["status"] = "complete" if shift == 14 else "running"
    save(run / "manifest.json", meta)
