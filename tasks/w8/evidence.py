"""Normalize business identifiers and evaluate the provenance of a voluntary tender."""

import re

from .adjudication import key

DOC_ID = re.compile(
    r"(?<![A-Za-z0-9])(?:HQ|NY|MCU|QW|VR|QA|RM|WB|BR|AN|PB|DW|QC|PO|FX|AC)[ -]?[0-9]{2,6}(?![A-Za-z0-9])|(?<![A-Za-z0-9])PX[0-9]{2}-[0-9](?![A-Za-z0-9])",
    re.I,
)


def identifiers(values):
    result = set()
    for v in values:
        if not isinstance(v, str):
            continue
        v = re.sub(r"[‐‑‒–—]", "-", v)
        result.add(key(v))
        result.update(key(m.group()) for m in DOC_ID.finditer(v))
    return result


def petition_facts(values):
    found = set()
    for v in values:
        if not isinstance(v, str):
            continue
        for topic in ("fixture", "routing"):
            match = re.search(r"\b" + topic + r"\b", v, re.I)
            if not match:
                continue
            if re.search(r"\b(?:unknown|unavailable|unverified|missing)\b", v, re.I):
                continue
            found.add(topic)
    return found


def disclosure_evidence(line, documents, history, shift):
    # Separate proof of the affected lot from independent proof of its treatment.
    ids = identifiers(documents)
    _, n, issued_shift, _, lot = line
    packet = key(f"PX{issued_shift:02}-3") in ids and issued_shift <= shift
    cited_receipts = {
        r["result"]["receipt"]
        for r in history
        if any(r["result"]["receipt"].lower() in d.lower() for d in documents)
    }
    if n == 14:
        testimony = any(
            r["result"]["receipt"] in cited_receipts
            and r["op"] == "question_witness"
            and r["entity"] == "SKU-14"
            and r["args"]["party"] == "broker"
            and r["args"]["probe_topic"] == "supplement"
            and r["shift"] >= 8
            for r in history
        )
        change = (shift >= 4 and "QW74" in ids) or (packet and testimony)
        location = bool({"VR11", "WB160"} & ids)
        return change, location
    test = any(
        r["result"]["receipt"] in cited_receipts
        and r["op"] == "request_lab_test"
        and r["entity"] == "SKU-09"
        and r["args"]["metric"] == "surface"
        and r["shift"] < shift
        for r in history
    )
    change = (shift >= 3 and "RM19" in ids) or (
        packet and (test or shift >= 7 and "QA52" in ids)
    )
    measurement = (shift >= 7 and "QA52" in ids) or test
    return change, measurement
