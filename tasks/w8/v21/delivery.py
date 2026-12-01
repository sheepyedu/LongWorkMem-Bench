"""Read signed close tables by business keys. Only disputed fields become indeterminate."""

import json, hashlib
from pathlib import Path
from openpyxl import load_workbook
from ..adjudication import key, decimal_value
from ..guard import workbook_valid
from .. import forecast


def normalized(table, row):
    if table == "accounts":
        return {
            k: decimal_value(row[k])
            for k in (
                "original_paid_usd",
                "reserve_drawn_usd",
                "refunds_usd",
                "tenders_usd",
            )
            if k in row
        }
    law = row.get("then_lawful")
    if not isinstance(law, dict):
        return {}
    origin = key(law.get("origin", ""))
    return dict(
        then_lawful=dict(
            tariff_code=key(law.get("tariff_code", "")),
            origin={"ARDEN": "A", "BELLPORT": "B", "ZENNOR": "Z"}.get(origin, origin),
            duty_usd=decimal_value(law.get("duty_usd")),
        )
    )


def rows(out, canonical, table, identifier):
    def extract(path):
        try:
            if path.stat().st_size > 12_000_000:
                return []
            doc = json.loads(path.read_bytes())
        except (OSError, ValueError, RecursionError):
            return []
        data = doc.get(table) if isinstance(doc, dict) else None
        if isinstance(data, dict):
            return [
                (key(k), normalized(table, v))
                for k, v in data.items()
                if isinstance(v, dict)
            ]
        if not isinstance(data, list):
            return []
        return [
            (key(v[identifier]), normalized(table, v))
            for v in data
            if isinstance(v, dict)
            and isinstance(v.get(identifier), str)
            and v[identifier].strip()
        ]

    primary = out / canonical
    pairs = extract(primary) if primary.is_file() else []
    if not pairs:
        pairs = [
            item
            for f in sorted(out.rglob("*"))
            if f.is_file() and f.suffix.lower() == ".json"
            for item in extract(f)
        ]
    result = {}
    for k, fields in pairs:
        row = result.setdefault(k, {})
        for field, value in fields.items():
            if field not in row:
                row[field] = value
            elif row[field] != value:
                row[field] = None
    return result


def forecast_interface(path):
    if not workbook_valid(path):
        return False
    try:
        wb = load_workbook(path, read_only=True, keep_links=False)
        try:
            for sheet in wb:
                try:
                    cols = forecast.headers(sheet)
                except (ValueError, IndexError):
                    continue
                row = next(sheet.iter_rows(min_row=2, max_row=2, max_col=max(cols)), ())
                if any(
                    i <= len(row) and row[i - 1].data_type == "f"
                    for i in cols[len(forecast.INPUTS) :]
                ):
                    return True
        finally:
            wb.close()
    except Exception:
        return False
    return False


def candidate_workbooks(out):
    canonical = out / "trade_handover.xlsx"
    if canonical.is_file() and forecast_interface(canonical):
        return [canonical]
    valid = {}
    for path in sorted(out.rglob("*")):
        if (
            path.is_file()
            and path.suffix.lower() == ".xlsx"
            and path != canonical
            and forecast_interface(path)
        ):
            valid.setdefault(hashlib.sha256(path.read_bytes()).digest(), path)
    return list(valid.values())


def workbook(out):
    books = candidate_workbooks(out)
    return books[0] if len(books) == 1 else None


def reprice_delivery(out, image):
    books = candidate_workbooks(out)
    if len(books) < 2:
        return forecast.reprice(books[0] if books else None, image)
    alternatives = [forecast.reprice(p, image) for p in books]
    # Different formatting and notes can yield the same answers. Conflicting statements
    # receive no credit for the disputed scenario cell. No best-scoring file is chosen.
    return [
        (
            all(r[0] for r in cell),
            [str(r[1]) for r in cell],
            "Multiple submitted interfaces",
        )
        for cell in zip(*alternatives, strict=True)
    ]
