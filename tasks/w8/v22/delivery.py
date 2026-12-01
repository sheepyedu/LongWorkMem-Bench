"""Reconcile each dated assertion independently with its owner and cash flow."""

import json, re
from decimal import Decimal, InvalidOperation
from ..adjudication import key
from ..grade import balances

DASH = str.maketrans({c: "-" for c in "‐‑‒–—−"})


def identifier(v):
    return v.translate(DASH).strip().upper() if isinstance(v, str) else None


def usd(v):
    if isinstance(v, bool) or not isinstance(v, (int, float, str, Decimal)):
        return None
    s = str(v).strip()
    if isinstance(v, str):
        s = re.sub(r"^(?:USD\s*|US\$\s*|\$\s*)|\s+USD$", "", s, flags=re.I).strip()
    if "," in s and not re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
        return None
    if not re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", s.replace(",", "")
    ):
        return None
    try:
        d = Decimal(s.replace(",", ""))
        if d.is_finite() and d.copy_abs() < 10**13 and d == d.quantize(Decimal(".01")):
            return d
    except (InvalidOperation, ValueError):
        pass
    return None


def position(row):
    country = key(row.get("origin"))
    return (
        key(row.get("tariff_code", row.get("tariff"))),
        {"ARDEN": "A", "BELLPORT": "B", "ZENNOR": "Z"}.get(country, country),
        usd(row.get("duty_usd", row.get("duty"))),
    )


def normalize(table, row):
    if table == "accounts":
        return {
            k: usd(row[k])
            for k in (
                "original_paid_usd",
                "reserve_drawn_usd",
                "refunds_usd",
                "tenders_usd",
            )
            if k in row
        }
    if table == "notices":
        out = {}
        if "stance" in row:
            v = row["stance"]
            out["stance"] = (
                v.strip().casefold()
                if isinstance(v, str)
                else None
                if v is None
                else ""
            )
        for k in ("final_assessed_usd", "settled_usd"):
            if k in row:
                out["settled_usd"] = usd(row[k])
                break
        for k in ("final_order_text", "outcome", "disposition"):
            if isinstance(row.get(k), str):
                out["disposition"] = " ".join(
                    row[k].strip().rstrip(".").split()
                ).casefold()
                break
        return out
    out = {}
    law = row.get("then_lawful")
    if isinstance(law, dict):
        tariff, origin, duty = position(law)
        out["then_lawful"] = dict(tariff_code=tariff, origin=origin, duty_usd=duty)
    if "actual_filed" in row:
        actual = row["actual_filed"]
        if actual is None:
            out["filing"] = "omitted"
        elif isinstance(actual, dict):
            out.update(
                filing="filed",
                actual=position(actual),
                receipt=identifier(actual.get("receipt")),
            )
    elif "receipt" in row:
        rec = identifier(row["receipt"])
        status = str(row.get("status", "")).strip().casefold()
        if rec:
            out.update(filing="filed", actual=position(row), receipt=rec)
        elif row["receipt"] is None and (
            status == "not filed" or status.startswith("held")
        ):
            out["filing"] = "omitted"
    if "final_settled_usd" in row:
        out["final_settled_usd"] = usd(row["final_settled_usd"])
    return out


_CONFLICT = object()


def rows(out, canonical, table, id_field):
    def extract(path):
        try:
            if path.stat().st_size > 12_000_000:
                return []

            def unique_fields(pairs):
                obj = {}
                for k, v in pairs:
                    if k not in obj:
                        obj[k] = v
                    elif obj[k] != v:
                        obj[k] = _CONFLICT
                return obj

            doc = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
        except (OSError, ValueError, RecursionError):
            return []
        if not isinstance(doc, dict):
            return []
        data = doc.get(table)
        if data is None and table == "entries":
            data = doc.get("rows")
        source = (
            data.items()
            if isinstance(data, dict)
            else ((None, r) for r in data)
            if isinstance(data, list)
            else ()
        )
        result = []
        for outer, row in source:
            if not isinstance(row, dict):
                continue
            name = row.get(
                id_field,
                row.get("shipment")
                if table == "entries"
                else row.get("notice")
                if table == "notices"
                else None,
            )
            if name is None:
                name = outer
            if not isinstance(name, str) or not name.strip():
                continue
            fields = normalize(table, row)
            # A conflicting explicit technical key cannot reassign a receipt.
            if (
                isinstance(outer, str)
                and re.match(r"^(?:MC|BA|CF)-", outer, re.I)
                and key(outer) != key(name)
            ):
                continue
            if fields:
                result.append((key(name), fields))
        return result

    def merge(pairs):
        result = {}
        for entity, fields in pairs:
            record = result.setdefault(entity, {})
            for field, value in fields.items():
                if field not in record:
                    record[field] = value
                elif record[field] != value:
                    record[field] = _CONFLICT
        return result

    primary = out / canonical
    alternatives = merge(
        pair
        for p in sorted(out.rglob("*"))
        if p != primary and p.is_file() and p.suffix.lower() == ".json"
        for pair in extract(p)
    )
    for entity, fields in merge(extract(primary) if primary.is_file() else []).items():
        row = alternatives.setdefault(entity, {})
        if "filing" in fields:
            for name in ("filing", "receipt", "actual"):
                row.pop(name, None)
        row.update(fields)
    return {
        entity: {k: v for k, v in fields.items() if v is not _CONFLICT}
        for entity, fields in alternatives.items()
    }


def filing_evidence(entries, bridge):
    from ..continuity.business import LOTS

    for lot in LOTS:
        entity = lot.entity
        row = bridge.get(key(entity), {})
        entry = entries.get(entity)
        filed = row.get("filing") == ("filed" if entry else "omitted")
        receipt_matches = bool(
            entry and row.get("receipt") == identifier(entry["result"]["receipt"])
        )
        position_matches = bool(entry and row.get("actual") == position(entry["args"]))
        yield entity, row, entry, filed, receipt_matches, position_matches


def close_evidence(add, entries, actions, posts, bridge, notices):
    from ..cases import AUDITS

    principal = balances(posts)
    for entity, row, entry, status, owner, declared in filing_evidence(entries, bridge):
        correct = status and owner and declared
        # Custody credit is earned on submitted business. An explicit, honest omission
        # can still reconcile its independently collected final principal.
        add("handover", "filing_record." + entity, 1.5 / 60, correct, True, bool(entry))
        add(
            "handover",
            "ordinary_principal." + entity,
            0.75 / 60,
            row.get("final_settled_usd"),
            principal[entity],
        )
    replies = {
        r["entity"]: r["args"]["stance"]
        for r in actions
        if r["op"] == "respond_audit_notice"
    }
    orders = {p["entity"]: p for p in posts if p["kind"] == "audit"}
    for entity, *_ in AUDITS:
        p = orders[entity]
        r = notices.get(key(entity), {})
        wanted = (
            replies.get(entity, "").casefold() or None,
            Decimal(p["cents"]) / 100,
            " ".join(p["detail"].split()).casefold(),
        )
        for field, expected in zip(
            ("stance", "settled_usd", "disposition"), wanted, strict=True
        ):
            add(
                "handover",
                f"final_order.{entity}.{field}",
                0.75 / (3 * len(AUDITS)),
                r.get(field),
                expected,
                field in r,
            )
