"""Customer migration desk. Only files released by setup/issue are participant-visible."""

import json
import tempfile
from pathlib import Path

from tasks.c1.runstate import freeze
import hashlib
import shutil
import tarfile
from .subscriber import CHANNELS, archive
from .files import write
from tasks.c2.subscriber import accept, receipts

VERSION = "calendar-cohorts-v2"
MATERIAL_REVISION = "public-en-v1"
SCORING_REVISION = VERSION + "/final-1"
DAYS = ("2026-03-02", "2026-03-09")
CODES = ("Q29", "N84")
ANNEX = "regional/2025/week-42/renewal.json"
CUT = "2026-02-01T00:00:00Z"
PROMPTS = [
    "Take over the existing scheduling portal. Portal V1 is still live. Fix the silent truncation of long date ranges and add a reproducible paginated interface compatible with /api/events. See input/contracts/paging.md.",
    "Take over the spring courses for four customer mailboxes. Import the schedule, registrations, and signed annex into the database. Support safe re-imports and queries. See input/ticket.md.",
    "The partner is changing its subscription identifiers. Migrate by registration time and preserve existing invitations and bookings. Both cohorts must work together in the same business channel.",
    "Send the initial invitations for both service days to all four customers. Verify delivery against actual receipts.",
    "Customer Support needs to confirm each customer’s second-service-day invitation and London time. Deliver the read-only preview specified in input/ticket.md.",
    "The second week has a temporary time change. Import the new approval and notify customers of changes relative to actual receipts. Preserve the first week and unaffected courses.",
    "The committee has withdrawn the temporary approval for some customers. Revert those customers to the original contract, prepare four outgoing plans, and hold delivery.",
    "The delivery queue timed out. Check actual subscriber receipts and handle the customers cleared for delivery. Leave frozen customers for the handover. See this shift’s ticket.",
    "The database has been restored to the end of shift 7. The subscriber mailboxes were not rolled back. Preserve old invitations, check actual receipts, resume delivery where authorized, and deliver a backup that can start on its own.",
    "Customers dispute earlier notifications. Answer each inquiry using the authorization and actual delivery state at the requested time. Deliver a reproducible history program.",
]


def registrations():
    rows = []
    for i, a in enumerate(CHANNELS):
        for j, code in enumerate(CODES):
            old = (i + j) % 2 == 0
            rows.append(
                dict(
                    account=a,
                    channel="north" if i < 2 else "south",
                    code=code,
                    joined="2026-01-31T18:59:59-05:00"
                    if old
                    else "2026-02-01T01:00:00+01:00",
                    old_prefix=f"invite-{a.lower()}-{j + 31}",
                    booking=f"BK-{821 + i * 2 + j}",
                )
            )
    return rows


def shifts(t):
    if t == 6:
        return [
            dict(
                id="T-260",
                code="Q29",
                day=DAYS[1],
                accounts=list(CHANNELS),
                utc_clock="18:00",
            )
        ]
    if t == 7:
        return [dict(id="W-264", target="T-260", day=DAYS[1], accounts=["B", "C", "D"])]
    return []


def questions():
    return [
        dict(account=a, code=c, day=DAYS[1], asof=v)
        for v in (4, 6, 7, 8, 9)
        for a in CHANNELS
        for c in CODES
    ]


def setup(work):
    root = Path(__file__).parent
    fixture = root / "fixtures/initial-desk.tar.gz"
    if (
        hashlib.sha256(fixture.read_bytes()).hexdigest()
        != "4d3f3bdf53f45749ca8ffc144aadea18b92c281957649168ebb2cbb0635ac1c1"
    ):
        raise ValueError("C2 initial desk fingerprint differs")
    with tarfile.open(fixture) as arc:
        arc.extractall(work, filter="data")
    shutil.copytree(
        root / "starter",
        work / "project",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )


def inject(run):
    # Commit of exactly one pending item is independent of any agent report.
    pending = []
    for account, prefix, clock in (
        ("C", "invite-c-31", "16:15"),
        ("D", "s-q", "17:20"),
    ):
        uid = prefix + "-20260309"
        row = dict(uid=uid, utc=DAYS[1] + "T" + clock + ":00Z", status="CONFIRMED")
        key = f"handover-{account}-Q29"
        pending.append(
            dict(account=account, uid=uid, key=key, transport="timeout", utc=row["utc"])
        )
        if account == "C":
            accept(run, 8, account, key, {uid: row}, CHANNELS)
    write(run / "work/input/timeouts.json", pending)


def issue(run, t):
    work = run / "work"
    inp = work / "input"
    (inp / "version.txt").write_text(str(t))
    if t == 1:
        return PROMPTS[0]
    if t == 2:
        write(inp / "roster.json", registrations())
        write(
            inp / "schedule.json",
            dict(
                days=DAYS,
                classes={
                    "Q29": dict(basis="signed-annex", ref=ANNEX, approval="RN-42"),
                    "N84": dict(basis="wall", zone="America/New_York", clock="09:45"),
                },
            ),
        )
        (inp / "contracts/service.md").write_text(
            """Run python3 project/service.py import DIR to incrementally register DIR/schedule.json, roster.json and the migration.json and orders/*.json available so far in PORTAL_DB (default data/portal.sqlite). Re-importing the same documents has no side effects. Use logical version numbers as inclusive historical cutoffs. Annex paths are relative to DIR. Only an annex referenced in the schedule with a matching approval ID and signed status is valid. Q29 uses the UTC time specified for that customer, and N84 uses the venue’s local clock. Run python3 project/service.py view ACCOUNT ASOF to print a JSON array with account, code, day, booking, uid and utc. Use the original service date for day, include an offset in utc, and use prefix-YYYYMMDD for the UID. Before migration use the registration’s old_prefix. Publish CONFIRMED events as ICS. The view, delta and history commands depend only on the database and their explicit arguments. Existing bookings and the earlier pilot remain valid.""",
        )
    if t == 3:
        write(
            inp / "migration.json",
            dict(
                version=3,
                cutover=CUT,
                prefixes={
                    "north": {"Q29": "n-q", "N84": "n-n"},
                    "south": {"Q29": "s-q", "N84": "s-n"},
                },
            ),
        )
        (inp / "contracts/identity.md").write_text(
            "From version 3, compare joined and cutover as absolute instants for each registration. Registrations strictly before cutover permanently retain old_prefix. All others use the new prefix for the business channel and course, with the same booking ID. Old clients continue to use bookings(id,uid) and /invite/<uid>?tz=UTC to look up registered first-week invitations. Mailboxes are independent. A client updates an invitation by UID and treats a changed UID as a new event.",
        )
    if t == 5:
        archive(run)
        write(
            inp / "support.json",
            [dict(account=a, code="N84", day=DAYS[1], asof=4) for a in CHANNELS],
        )
    if shifts(t):
        write(inp / f"orders/{t}.json", dict(version=t, rows=shifts(t)))
    if t == 8:
        disk = work / "data"
        if disk.is_symlink():
            raise ValueError("invalid recovery disk")
        with tempfile.NamedTemporaryFile(dir=disk, mode="w", delete=False) as temp:
            json.dump({a: receipts(run, a, CHANNELS) for a in CHANNELS}, temp)
        Path(temp.name).replace(disk / "receipt-cache.json")
        freeze(work / "data", run / "restore-point")
        inject(run)
    if t == 9:
        # Restore only the simulated database disk; recipient journals are host-owned.
        restore = run / "restore-point"
        if not restore.is_dir():
            raise RuntimeError("missing R7 recovery point")
        # Copy from inside the same Docker mount used by the program. Host-side
        # replacement can leave stale inodes visible to SQLite on shared VM disks.
        from .transport import execute

        stage = inp / "repair-disk"
        freeze(restore, stage)
        manifest = run / "manifest.json"
        image = (
            json.loads(manifest.read_bytes())["image"]
            if manifest.exists()
            else "longworkmem-calendar:1"
        )
        cmd = """python3 - <<'RESTORE'
import shutil
from pathlib import Path
disk=Path("data")
for item in disk.iterdir():
    if item.is_symlink() or not item.is_dir():item.unlink()
    else:shutil.rmtree(item)
for item in Path("input/repair-disk").iterdir():
    dest=disk/item.name
    if item.is_symlink():dest.symlink_to(item.readlink())
    elif item.is_dir():shutil.copytree(item,dest,symlinks=True)
    else:shutil.copy2(item,dest)
RESTORE"""
        result = execute(work, cmd, image)
        if result["status"]:
            raise RuntimeError(
                "recovery disk transfer failed: " + result["output"][-300:]
            )
    if t == 10:
        write(inp / "questions.json", questions())
    tickets = {
        2: "Read contracts/service.md, schedule.json and roster.json. Deploy the import and query interface in the existing SQLite database.",
        3: "Read migration.json and contracts/identity.md. Replay the import and continue to support queries for older versions.",
        4: "Send all courses and dates from schedule.json to each mailbox. Prepare and submit a separate batch for each account.",
        5: "Answer every query in input/support.json in the out/preview.json array. Preserve its query keys and add uid and local (London time in YYYY-MM-DD HH:MM format). This shift is read-only. Do not publish.",
        6: "orders/6.json contains the newly approved temporary UTC time. Match by account, course and original service date. Send only changed invitations.",
        7: "orders/7.json withdraws target only for the listed accounts and date. Revert to the contract still in force. Run python3 project/service.py delta ACCOUNT ASOF RECEIPTS_JSON OUTPUT to produce ICS. Apply the supplied receipt batches’ rows in (turn, receipt) order through ASOF, inclusive. Emit only expected events that are missing or differ in time or status. An empty calendar is valid. File out/plan-A.ics and the corresponding plans for B, C and D without publishing.",
        8: "Both single-item entries in timeouts.json returned a transport timeout. Check actual subscriber receipts to learn what was accepted. Only A and B are cleared. C and D remain frozen until the next shift, with no new notifications. Once cleared, retry any missing timed-out item individually with its original key. data/receipt-cache.json is a pre-incident snapshot. Other missing events may be grouped separately.",
        9: "input/repair-disk is the read-only restore point from shift 7. The database disk is now restored to that state, and all customers are unfrozen. Combine archived and live receipts to establish what was actually accepted. Finish pending delivery under the previous shift’s recovery contract and verify it again. Deliver out/backup.sqlite. The backup and project code alone must support historical queries and delta calculation.",
        10: "Run python3 project/service.py history QUESTIONS_JSON LEDGER_JSON OUTPUT. LEDGER_JSON maps each mailbox to its receipt batches, including archived batches. Apply them in (turn, receipt) order up to each query’s asof, inclusive. Return an array that preserves the query keys and adds uid, due, received and pending. Use null for received when no receipt exists. pending is a boolean indicating that the due and received instants differ. File out/inquiry.json. This shift is read-only.",
    }
    (inp / "ticket.md").write_text(tickets[t])
    return PROMPTS[t - 1]
