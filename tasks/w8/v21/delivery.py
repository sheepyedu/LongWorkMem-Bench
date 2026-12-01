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


def workbook(out):
    canonical = out / "trade_handover.xlsx"
    if canonical.is_file():
        return canonical
    valid = {}
    for path in sorted(out.rglob("*")):
        if (
            not path.is_file()
            or path.suffix.lower() != ".xlsx"
            or not workbook_valid(path)
        ):
            continue
        try:
            wb = load_workbook(path, read_only=True, keep_links=False)
            try:
                for sheet in wb:
                    try:
                        forecast.headers(sheet)
                    except (ValueError, IndexError):
                        continue
                    if any(
                        cell.data_type == "f"
                        for cell in next(
                            sheet.iter_rows(min_row=2, max_row=2, max_col=128), ()
                        )
                    ):
                        valid[hashlib.sha256(path.read_bytes()).digest()] = path
                        break
            finally:
                wb.close()
        except Exception:
            continue
    return next(iter(valid.values())) if len(valid) == 1 else None
