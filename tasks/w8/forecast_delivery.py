import hashlib
from openpyxl import load_workbook
from .guard import workbook_valid
from . import forecast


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
