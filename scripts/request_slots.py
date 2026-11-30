"""Shared local Qwen request permits. An interrupted process releases its file locks."""

import fcntl
import json
import os
from pathlib import Path
import time
from contextlib import ExitStack, contextmanager

LIMIT = 8


def process_identity(pid):
    try:
        # Everything after the final ')' starts at field 3, process state.
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return fields[0], int(fields[19]), int(fields[49])
    except (FileNotFoundError, ProcessLookupError):
        return None


def event(directory, typ, slot, wait=0):
    with (directory / "events.jsonl").open("a") as log:
        log.write(
            json.dumps([time.time(), typ, slot, os.getpid(), round(wait, 3)]) + "\n"
        )


@contextmanager
def request_slot(directory):
    if not directory:
        yield
        return
    directory = Path(directory)
    # Keep legacy capacity protected even if the scheduling process exits.
    reservation_file = directory / "reserved.json"
    legacy = (
        json.loads(reservation_file.read_bytes()) if reservation_file.exists() else []
    )
    start = time.monotonic()
    with ExitStack() as opened:
        # Only one waiter searches the eight locks. Other clients block in the kernel.
        with (directory / "admission.lock").open("a") as entry:
            fcntl.flock(entry, fcntl.LOCK_EX)
            slots = [
                opened.enter_context((directory / f"slot-{i}").open("a"))
                for i in range(LIMIT)
            ]
            granted = None
            while granted is None:
                for i, slot in enumerate(slots):
                    if i < len(legacy) and legacy[i]:
                        pid, birth = legacy[i]
                        identity = process_identity(pid)
                        if (
                            identity
                            and identity[1] == birth
                            and identity[0] != "Z"
                            and not (directory / f"migrated-{pid}-{birth}").exists()
                        ):
                            continue
                        legacy[i] = None
                    try:
                        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        continue
                    granted = i
                    break
                if granted is None:
                    time.sleep(0.025)
        event(directory, "acquire", granted, time.monotonic() - start)
        try:
            yield
        finally:
            event(directory, "release", granted)
