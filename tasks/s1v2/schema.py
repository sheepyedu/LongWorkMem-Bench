"""Shared vocabulary and the participant submission contract (no answer keys)."""
import json
import re
from .rules import BASE_RULES

FIELDS = ("kit", "crate_tag", "badge_clerk", "handoff_desk")
DOMAINS = (("P1", "P4", "F1", "F4"), tuple(str(i) for i in range(10, 100)),
           ("Pine", "Cypress", "Fir", "Elm", "Willow", "Locust", "Peach", "Apricot"),
           ("East", "West", "South", "North"))
PHASES = ("all season", "qualifier", "invitational", "final")
REGISTER_PHASE = {1: "qualifier", 2: "final", 3: "invitational", 6: "final"}
PHASE_SHIFT = {"qualifier": 4, "invitational": 5, "final": 7}
WEIGHTS = {4: 14, 5: 22, 7: 28}
CHANNELS = ("email", "chat", "phone", "radio", "slip")
RULES = BASE_RULES
NOTE_BUDGETS = {
    "free": dict(max_keys=64, max_key_chars=200000, max_total_chars=1000000),
    "squeeze": dict(max_keys=64, max_key_chars=200000, max_total_chars=10800),
    "tight": dict(max_keys=64, max_key_chars=200000, max_total_chars=14100),
    "target": dict(max_keys=64, max_key_chars=200000, max_total_chars=16900),
    "loose_120": dict(max_keys=64, max_key_chars=200000, max_total_chars=49100),
}
DEFAULT_NOTE_BUDGET = "free"
LOT_IDS = tuple(f"{kit}-L{i}" for kit in DOMAINS[0] for i in range(1, 5))

def note_limits(budget=DEFAULT_NOTE_BUDGET):
    limits = NOTE_BUDGETS.get(budget) if isinstance(budget, str) else budget
    if not isinstance(limits, dict) or set(limits) != {"max_keys", "max_key_chars", "max_total_chars"} or any(type(v) is not int or v < 1 for v in limits.values()):
        raise ValueError("Invalid note budget")
    return dict(limits)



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


def normalize(command, requests, section, *, physical=False, historical=False):
    command = read_command(command)
    if set(command) - {"orders", "register", "verify", "note", "quarantine_lots"}:
        raise ValueError("Only orders, register, verify, note and quarantine_lots are accepted.")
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
            if not isinstance(values, list) or len(values) != (5 if physical or historical else 4) or any(type(v) is not str or v not in DOMAINS[i] for i, v in enumerate(values[:4])):
                raise ValueError("Registration needs four canonical strings; shipping and historical audits need five.")
            if physical or historical:
                if type(values[4]) is not str or values[4] not in LOT_IDS:
                    raise ValueError("lot_id must use <kit>-L1 through <kit>-L4: P1-L1..P1-L4, P4-L1..P4-L4, F1-L1..F1-L4, F4-L1..F4-L4")
                if physical and not values[4].startswith(values[0] + "-"):
                    raise ValueError("Shipping lot_id must belong to the submitted kit")
        normalized[team] = row
    quarantine = command.get("quarantine_lots", [])
    if not isinstance(quarantine, list) or any(not isinstance(x, str) or x not in LOT_IDS for x in quarantine) or len(set(quarantine)) != len(quarantine):
        raise ValueError("quarantine_lots must contain unique lot IDs")
    return {section: normalized, "quarantine_lots": quarantine, "verify": verify, "note": command.get("note", "")}


def retry_message(error):
    return "Invalid form: " + str(error) + "\nCorrect and resubmit in the same window; no state changed."
