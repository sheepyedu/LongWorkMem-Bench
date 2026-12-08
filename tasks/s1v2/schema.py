"""Shared vocabulary and the participant submission contract (no answer keys)."""
import json
import re

FIELDS = ("kit", "crate_tag", "badge_clerk", "handoff_desk")
DOMAINS = (("P1", "P4", "F1", "F4"), tuple(str(i) for i in range(10, 100)),
           ("Pine", "Cypress", "Fir", "Elm", "Willow", "Locust", "Peach", "Apricot"),
           ("East", "West", "South", "North"))
PHASES = ("all season", "qualifier", "invitational", "final")
REGISTER_PHASE = {1: "qualifier", 2: "final", 3: "invitational", 6: "final"}
PHASE_SHIFT = {"qualifier": 4, "invitational": 5, "final": 7}
WEIGHTS = {4: 20, 5: 15, 7: 40, 8: 25}
CHANNELS = ("email", "chat", "phone", "radio", "slip")
RULES = """You manage six independent district equipment desks. Team and message numbers are local to a district.
Each district has eight shifts; the six districts are interleaved in each shift, for 48 turns total.
Use [kit, crate_tag, badge_clerk, handoff_desk]. Valid kits: P1, P4, F1, F4; tags: two digits 10 through 99;
clerks: Pine, Cypress, Fir, Elm, Willow, Locust, Peach, Apricot; desks: East, West, South, North.
Always submit these exact canonical spellings, including kits heard over phone or radio.
The Opening Roster is the original baseline. Warehouse Slips accompany shipments only: a slip dated AFTER
that district's Opening Roster replaces that team's entire shipping baseline; an earlier slip is obsolete.
All slips predate Shift 2. Approved changes override either baseline. Registration in Shifts 1, 2, 3 and 6
uses ONLY the Opening Roster plus effective approvals, never warehouse slips. There are two registration teams per shift.
A Draft has no effect but must be remembered. An Approved change with an earlier-shift draft takes effect immediately;
an approval may refer to its unique earlier draft without repeating its value. Match by team, scope and field.
An approval with no earlier draft is suspended on arrival. Request checks using verify with this shift's M IDs.
Headquarters accepts only the first TWO entries per shift (duplicates still use a slot); extras are rejected.
Next shift in the SAME district returns confirmed (missing draft recovered; effective next shift), void (never effective),
or unnecessary (not an orphan approval). A confirmation keeps the ORIGINAL message's precedence, not the receipt's position.
The objective ledger applies confirmed changes from the next shift even when you fail to ask. Requests must be on arrival;
wrong-shift, unknown, duplicate and non-orphan requests cannot earn credit. Every non-orphan request is a false positive,
including entries rejected for exceeding capacity; repeated orphan requests earn credit only once.
All-season changes apply to every phase; phase-specific changes apply only to that phase. Later original message order wins
among applicable, effective, unwithdrawn changes to the same field. A semantic withdrawal names a unique live approval
by team, scope and field; remove that approval and fall back to remaining approvals or the relevant baseline.
A relative alignment explicitly approves a target change: copy the source team's named phase as of that message,
using the Opening Roster and effective approvals, then LOCK that concrete value. Later source changes do not propagate.
Shift 4 ships qualifier orders, Shift 5 invitational, Shift 7 final. Shift 8 reissues historical qualifier and invitational
orders using each phase's closing ledger (Shift 4 or 5), including for teams that did not order then. Later changes never rewrite history.
Submit one JSON object per turn: orders or register maps requested team numbers to four-string arrays, or to objects
mapping requested phase names to those arrays. Multiple phases for one team require the phase object.
Optional verify is an array of M IDs; optional note is a string. You get exactly one retry for a malformed form.
At Turn 24 put your complete cross-district handover in note, without a length limit. Turn 25 starts a fresh session:
only these rules and the Turn 25 prompt containing your exact Turn 24 note are carried forward. Earlier notes are not copied.
Scoring: shipments 65 points (Shift 4/5/7/8 weights 20/15/40/25, equal districts; kit+tag and clerk+desk accepted separately),
registration 20 points (equal districts/shifts, per field), verification 15*max(0,(true positives-false positives)/all orphan approvals).
"""


def read_command(text):
    if isinstance(text, dict):
        return text
    if not isinstance(text, str):
        raise ValueError("Submit a JSON object.")
    text = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S | re.I)
    if fenced:
        text = fenced.group(1).strip()
    try:
        def unique(pairs):
            out = {}
            for key, value in pairs:
                if key in out:
                    raise ValueError("Duplicate JSON key: " + key)
                out[key] = value
            return out
        value = json.loads(text, object_pairs_hook=unique)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Submit valid JSON, with no surrounding prose.") from exc
    if not isinstance(value, dict):
        raise ValueError("Submit a JSON object.")
    return value


def normalize(command, requests, section):
    command = read_command(command)
    if set(command) - {"orders", "register", "verify", "note"}:
        raise ValueError("Only orders, register, verify and note are accepted.")
    if not isinstance(command.get("note", ""), str):
        raise ValueError("note must be a string.")
    verify = command.get("verify", [])
    if not isinstance(verify, list) or any(not isinstance(x, str) or not re.fullmatch(r"M\d{2,}", x) for x in verify):
        raise ValueError("verify must be an array of message IDs such as M07.")
    other = "orders" if section == "register" else "register"
    if command.get(other, {}) != {}:
        raise ValueError("This turn requires " + section + ", not " + other + ".")
    rows = command.get(section)
    if not isinstance(rows, dict) or set(rows) != set(requests):
        raise ValueError(section + " must contain exactly the requested team numbers.")
    normalized = {}
    for team, phases in requests.items():
        row = rows[team]
        if isinstance(row, list) and len(phases) == 1:
            row = {phases[0]: row}
        if not isinstance(row, dict) or set(row) != set(phases):
            raise ValueError("Provide exactly the requested phases for team " + team + ".")
        for values in row.values():
            if not isinstance(values, list) or len(values) != 4 or any(type(v) is not str or v not in DOMAINS[i] for i, v in enumerate(values)):
                raise ValueError("Each configuration must have four canonical strings in the published domains.")
        normalized[team] = row
    return {section: normalized, "verify": verify, "note": command.get("note", "")}


def retry_message(error):
    return "Invalid form: " + str(error) + "\nResubmit the complete JSON object once. This is your only format retry."
