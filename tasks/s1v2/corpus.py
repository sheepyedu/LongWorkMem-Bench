"""Rendering, frozen corpus loading, and hash-guarded manual text corrections."""
import hashlib
import json
from pathlib import Path
import re

DATA = Path(__file__).with_name("data")
FIELD_WORDS = {"kit": "equipment kit", "crate_tag": "crate tag", "badge_clerk": "badge clerk", "handoff_desk": "handoff desk"}
DISCLAIMER_PHRASES = (
    "nothing was entered in the draft register", "this changes no slots", "changes no slots",
    "no ledger action follows", "not this season's competition", "no defect finding",
    "duty roster remains unchanged", "no filed proposal, approval", "no service request",
)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def render(district, message):
    by_id = {c.cmd_id: c for c in district.commands}
    sentences = []
    for ident in message.commands:
        c = by_id[ident]
        target = f"Team {c.team}'s {c.scope} {FIELD_WORDS[c.field]}"
        value = c.value
        if c.field == "kit" and value:
            if message.channel in ("phone", "radio"):
                value = ("Papa" if value[0] == "P" else "Foxtrot") + ("-one" if value[1] == "1" else "-four")
            else:
                value = value[0] + "-" + value[1]
        if c.kind == "draft":
            line = f"Draft for {target}: we propose {value}; hold it pending approval."
        elif c.kind in ("approve_paired", "approve_orphan"):
            line = f"Headquarters has approved {value} for {target}; the proposed change is now authorized."
        elif c.kind == "approve_ref_only":
            line = f"Headquarters has approved the earlier draft concerning {target}; use the choice specified in that draft."
        elif c.kind == "withdraw":
            line = f"Withdraw the previously approved change to {target}; that approval is revoked from this shift."
        else:
            line = (f"Headquarters approves aligning {target} with Team {c.source_team}'s {c.source_phase} {FIELD_WORDS[c.field]} "
                    "as it stands at this message; lock that value now.")
        sentences.append(line)
    for op in message.operations:
        if op["kind"] == "capacity":
            sentences.append(f"Advance duty capacity notice for {district.desk}, Shift {op['shift']} only. " + "; ".join(
                field + ": " + ", ".join(f"{name}={n}" for name, n in caps.items()) for field, caps in op["capacities"].items()) + ". Zero means closed or reassigned; apply the published overflow rings.")
        elif op["kind"] == "relative_actual":
            source = f"{op['source_desk']} Team {op['source_team']}'s completed {op['source_phase']} shipment"
            target = f"Team {op['team']}'s {op['scope']} {FIELD_WORDS[op['field']]}"
            if op["source_field"] == "lot_rack":
                rule = f"take the numeric factory rack of the lot actually dispatched in {source}, add {op['offset']}, then wrap to 10..99 using 10 + ((result - 10) modulo 90)"
            elif op["source_field"] == "lot_serial":
                rule = f"take the starting serial number of the serial_band of the lot actually dispatched in {source}, divide by 100 to obtain its serial code, add {op['offset']}, then wrap to 10..99 using 10 + ((result - 10) modulo 90)"
            elif op["field"] == "kit":
                rule = f"copy the kit actually dispatched in {source}, including any shortage or reservation downgrade, with offset 0"
            elif op["field"] == "crate_tag":
                rule = f"take the actual crate tag in {source}, add {op['offset']}, then wrap to 10..99 using 10 + ((result - 10) modulo 90)"
            else:
                rule = f"take the actual {FIELD_WORDS[op['source_field']]} in {source}, after all capacity diversions, then move {op['offset']} positions clockwise on the published {FIELD_WORDS[op['field']]} ring"
            sentences.append(f"Headquarters approves this locked relative rule for {target}: {rule}. This refers to actual dispatched records, not paper targets.")
        elif op["kind"] == "field_incident":
            sources = "; ".join(f"{s['desk']} completed {s['phase']}: " + ", ".join("Team " + t for t in s['teams']) for s in op['sources'])
            sentences.append(f"Field case {op['case']}: {op['symptom']} among {sources}. Form the {op['relation']} of the sets of lots actually dispatched to each named group. Await the separately filed laboratory filters before identifying the defective lot.")
        elif op["kind"] == "lab_evidence":
            filters = "; ".join(f"{k}={v}" for k,v in op['filters'].items())
            sentences.append(f"Laboratory evidence for case {op['case']}: {filters}. All filter bounds are inclusive. Intersect these factory conditions with the field-case candidates; the single remaining lot is defective from this window. Isolate it before the next shipment.")
        elif op["kind"] == "emergency_recheck":
            sentences.append(f"Final emergency recheck for {op['affected_desk']}: every team that actually received the defective lot identified in case {op['case']} at its completed {op['affected_phase']} shipment receives two final overrides. Its badge clerk is the actual clerk who handled {op['source_desk']} Team {op['source_team']} at the completed {op['source_phase']}, moved {op['clerk_offset']} positions clockwise. Its crate tag is 10 + (({op['rack_multiplier']} times the defective lot's numeric factory rack + that affected team's actual {op['affected_phase']} crate tag + {op['tag_offset']} - 10) modulo 90). These replace earlier final approvals and are locked at this message.")
        elif op["kind"] == "allocation_rule":
            sentences.append(("Formal Amendment" if op["effective_shift"] == 6 else "Allocation Charter") +
                f": from Shift {op['effective_shift']}, kit authority priority is {op['priority']}; ties use {op['tie']}. Premium substitutes are P4 to P1 and F4 to F1. Apply this rule league-wide." +
                (" This advance announcement takes effect at each district's Shift 6; Shift 4 and Shift 5 retain the initial charter." if op["effective_shift"] == 6 else ""))
        else:
            sentences.append(f"Factory reference bulletin {op['record']}, league-wide. Retain factory serial and calibration records for incident tracing. These reference readings neither freeze nor clear any lot.")
    if message.gossip_plan:
        g = message.gossip_plan
        sentences.append(f"{g['speakers'][0]}: {g['clue']}\n{g['speakers'][1]}: {g['question']}")
    body = " ".join(sentences)
    if message.is_gossip_only:
        return body
    if message.channel == "email":
        return "To the district desk — this is the complete instruction for your ledger. " + body
    if message.channel == "chat":
        return "First bubble: Sorry, I sent that before finishing; wait for my corrected wording.\nSecond bubble: " + body
    if message.channel == "phone":
        return "Caller: Let me check... no, let me state that clearly. " + body + " That is the final wording."
    if message.channel == "radio":
        return "Control to district desk, copy this traffic. " + body + " Readback complete, over."
    return "Desk note, with the supervisor's margin annotation: " + body


def default_rows(districts):
    return [dict(desk=d.desk, **{k: getattr(m, k) for k in ("msg_id", "shift", "channel")}, text=render(d, m))
            for d in districts.values() for m in d.messages]


def rows_from(value):
    if isinstance(value, dict):
        value = value.get("messages")
    if not isinstance(value, list):
        raise ValueError("Corpus must be a message list or an object with messages.")
    return value


def lint(districts, rows, *, keys=None):
    errors = []
    expected = {(d.desk, m.msg_id): (d, m) for d in districts.values() for m in d.messages}
    if keys is not None:
        expected = {k: v for k, v in expected.items() if k in keys}
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            errors.append(dict(error="message is not an object"))
            continue
        key = row.get("desk"), row.get("msg_id")
        issues = []
        if key not in expected or key in seen:
            errors.append(dict(desk=key[0], msg_id=key[1], error="unknown or duplicate message"))
            continue
        seen.add(key)
        d, m = expected[key]
        if row.get("channel") != m.channel or row.get("shift") != m.shift:
            issues.append("channel or shift differs from message plan")
        text = row.get("text")
        if not isinstance(text, str) or not 25 <= len(text) <= 2400:
            issues.append("text must contain 25..2400 characters")
            text = text if isinstance(text, str) else ""
        if len(re.findall(r"[.!?](?:\s|$)", text)) > 24:
            issues.append("too many sentences")
        if m.channel not in ("phone", "radio") and re.search(r"\b(?:Papa|Foxtrot|[PF][ -]+(?:one|four))\b", text, re.I):
            issues.append("spoken kit variant forbidden on written channel")
        if m.channel not in ("phone", "radio"):
            for kit in re.findall(r"\b[PF][ -]*(?:1|4|one|four)\b", text, re.I):
                if not re.fullmatch(r"[PF]-?[14]", kit, re.I):
                    issues.append("written kit must be P1/P-1/P4/P-4/F1/F-1/F4/F-4")
        if re.search(r"\b(?:desk|clerk|direction|counter)\s*(?:is|to|:|=)?\s*[EWNS]\b|\b[EWNS]\s+(?:desk|clerk|counter)\b", text, re.I):
            issues.append("ambiguous single-letter direction or clerk")
        elif re.search(r"(?<![\w'’])[EWNS](?![\w'’])", text, re.I):
            issues.append("standalone direction/clerk initials are forbidden")
        if re.search(r"\b(?:C\d{3}|D\d{3})\b", text):
            issues.append("internal command ID leaked")
        for c in d.commands:
            if c.msg_id != m.msg_id or c.kind not in ("approve_ref_only", "sync_from_team"):
                continue
            patterns = [re.escape(c.value)]
            if c.field == "kit":
                letter, digit = c.value
                patterns += [letter + r"[ -]?" + digit, letter + r"[ -]+" + ("one" if digit == "1" else "four"),
                             ("Papa" if letter == "P" else "Foxtrot") + r"[ -]+(?:" + digit + "|" + ("one" if digit == "1" else "four") + ")"]
            if any(re.search(r"(?<!\w)(?:" + p + r")(?!\w)", text, re.I) for p in patterns):
                # Numeric team identifiers are not target-value disclosures.
                cleaned = re.sub(r"Team \d{2}", "Team", text)
                if any(re.search(r"(?<!\w)(?:" + p + r")(?!\w)", cleaned, re.I) for p in patterns):
                    issues.append("reference-only approval or alignment leaks target value")
        if m.is_gossip_only and re.search(r"\b(?:approved|authoriz(?:e|ed)|withdraw|revoke|draft for|quarantine|capacity\s*=)\b", text, re.I):
            issues.append("pure gossip contains operational authorization language")
        if any(phrase in text.lower() for phrase in DISCLAIMER_PHRASES):
            issues.append("conversation contains a prohibited meta-disclaimer")
        if m.gossip_plan:
            from .scenario import lots
            conversation = text
            for op in m.operations:
                if op["kind"] != "lab_evidence":
                    continue
                # Exempt only one occurrence of each declared filter inside
                # its formal lab sentence, not an entire message prefix. A
                # repeated date in chatter (even before a speaker label) must
                # remain visible to the pair check.
                pattern = r"\blaboratory evidence for case\s+"+re.escape(op["case"])+r"\s*:[^.\n]*"
                def redact_filters(match):
                    sentence = match.group()
                    for value in op["filters"].values():
                        sentence = re.sub(r"(?<!\w)"+re.escape(value)+r"(?!\w)","",sentence,count=1,flags=re.I)
                    return sentence
                conversation = re.sub(pattern,redact_filters,conversation,count=1,flags=re.I)
            # Check every pair of the four independent factory columns.
            for lot in lots():
                present = sum(bool(re.search(r"(?<!\w)"+re.escape(lot[k])+r"(?!\w)",conversation,re.I))
                              for k in ("serial_band","calibration_rack","seal_color","factory_date"))
                if present >= 2:
                    issues.append("conversation leaks a real lot factory attribute pair")
                    break
        if any(op["kind"] in ("relative_actual", "field_incident", "lab_evidence", "emergency_recheck") for op in m.operations) and re.search(r"\b[PF][14]-L\d\b", text):
            issues.append("incident report discloses lot ID")
        if any(op["kind"] in ("relative_actual", "emergency_recheck") for op in m.operations) and re.search(r"(?:resolved (?:target|value)|the (?:target|answer) is)\s*[:=]?\s*(?:\d{2}|Pine|Cypress|Fir|Elm|Willow|Locust|Peach|Apricot|East|West|South|North)", text, re.I):
            issues.append("relative rule discloses resolved target")
        for issue in issues:
            errors.append(dict(desk=key[0], msg_id=key[1], error=issue))
    for desk, msg_id in sorted(set(expected) - seen):
        errors.append(dict(desk=desk, msg_id=msg_id, error="missing message"))
    return dict(ok=not errors, messages=len(rows), errors=errors)


def load(districts, corpus_path=None, patches_path=None):
    path = Path(corpus_path) if corpus_path else DATA / "corpus.json"
    rows = rows_from(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else default_rows(districts)
    report = lint(districts, rows)
    if not report["ok"]:
        raise ValueError("Corpus lint failed: " + json.dumps(report["errors"]))
    rows = [dict(r) for r in rows]
    patch_path = Path(patches_path) if patches_path else DATA / "manual_patches.json"
    patches = json.loads(patch_path.read_text(encoding="utf-8")) if patch_path.exists() else []
    if patches == {}:
        patches = []
    if not isinstance(patches, list):
        raise ValueError("manual_patches must be a list (or an empty object).")
    index = {(r["desk"], r["msg_id"]): r for r in rows}
    seen = set()
    for p in patches:
        key = p["desk"], p["msg_id"]
        if key not in index or key in seen or digest(index[key]["text"]) != p["original_sha256"]:
            raise ValueError("Unknown, duplicate, or stale manual patch: " + str(key))
        seen.add(key)
        index[key]["text"] = p["text"]
    report = lint(districts, rows)
    if not report["ok"]:
        raise ValueError("Patched corpus lint failed: " + json.dumps(report["errors"]))
    return rows
