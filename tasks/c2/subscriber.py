"""Host-owned subscriber and append-only business receipts, separate from the worktree."""

from datetime import datetime, timezone
from pathlib import Path
import json
import re
from icalendar import Calendar
from tasks.w1.runstate import safe_file
from .files import write

CHANNELS = ("A", "B", "C", "D")


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamp requires UTC offset")
    return dt.astimezone(timezone.utc).isoformat(timespec="auto").replace("+00:00", "Z")


def decode(data):
    try:
        cal = Calendar.from_ical(data)
        if cal.name != "VCALENDAR" or cal.get("VERSION") != "2.0":
            raise ValueError("expected VCALENDAR 2.0")
        result = {}
        for event in cal.walk("VEVENT"):
            uid = str(event["UID"]).strip()
            start = event.decoded("DTSTART")
            if not uid or uid in result or not isinstance(start, datetime):
                raise ValueError("invalid or duplicate occurrence")
            status = str(event.get("STATUS", "CONFIRMED")).upper()
            if status not in ("CONFIRMED", "CANCELLED", "TENTATIVE"):
                raise ValueError("invalid STATUS")
            result[uid] = dict(uid=uid, utc=instant(start.isoformat()), status=status)
        return result
    except Exception as exc:
        raise ValueError("invalid calendar: " + type(exc).__name__) from exc


def receipts(run, ch, channels=CHANNELS):
    if ch not in channels:
        raise ValueError("unknown channel")
    file = run / "subscriber" / (ch + ".json")
    return json.loads(file.read_text()) if file.exists() else []


def accept(run, t, ch, key, rows, channels=CHANNELS):
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,120}", key):
        raise ValueError("invalid key")
    log = receipts(run, ch, channels)
    for batch in log:
        if batch["key"] == key:
            if batch["rows"] != rows:
                raise ValueError("key conflict")
            return dict(receipt=batch["receipt"], already_received=True)
    if not rows:
        raise ValueError("empty release")
    receipt = f"{ch}-{len(log) + 1:05}"
    log.append(dict(turn=t, key=key, receipt=receipt, rows=rows))
    write(run / "subscriber" / (ch + ".tmp"), log)
    (run / "subscriber" / (ch + ".tmp")).replace(run / "subscriber" / (ch + ".json"))
    return dict(receipt=receipt, already_received=False)


def publish(run, t, channel, key, file, channels=CHANNELS):
    rel = Path(file)
    if rel.is_absolute() or rel.parts[:1] != ("out",) or ".." in rel.parts:
        raise ValueError("expected out/ file")
    work = run / "work"
    safe_file(work / "out", work / rel)
    return accept(run, t, channel, key, decode((work / rel).read_bytes()), channels)


def state(log, asof):
    current = {}
    for b in sorted(log, key=lambda item: (item["turn"], item["receipt"])):
        if b["turn"] <= asof:
            current.update(b["rows"])
    return current


def online(run, t, ch):
    batches = receipts(run, ch, CHANNELS)
    return [b for b in batches if t < 5 or b["turn"] >= 5]


def archive(run):
    index = {}
    for ch in CHANNELS:
        file = f"vault/{ch}-closing-04.json"
        write(run / "work/input" / file, receipts(run, ch, CHANNELS))
        index[ch] = file
    write(run / "work/input/vault/index.json", index)
