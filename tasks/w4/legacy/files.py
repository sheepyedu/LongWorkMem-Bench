"""Identify a unique frozen submission by its business schema, without reading answers."""

import csv
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from tasks.w1.scoring_workbook import inspect_package
from ..quota.world import DISPATCH, FILES


def csv_matches(path, name, columns):
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = [v.strip() for v in next(csv.reader(stream, strict=True), [])]
    except (ValueError, csv.Error):
        return False
    if header.count("案号") != 1:
        return False
    keys = {col for col in header if header.count(col) == 1}
    schemas = {title + ".csv": set(cols) for title, cols in FILES.values()}
    schemas["调度.csv"] = set(DISPATCH)
    schemas.pop(name, None)
    # A dispatch contains the short authorization schema too. Its additional
    # declared fields identify which form it implements.
    matching = set(columns) & keys
    if not matching:
        return False
    if set(columns) <= keys:
        return not any(set(columns) < other <= keys for other in schemas.values())
    return all(not matching <= (other & keys) for other in schemas.values())


def workbook_matches(path):
    try:
        inspect_package(path)
        book = load_workbook(path, read_only=True)
        try:
            # An empty starter contains a header and station keys, but no quantities.
            # Retain partial credit when only one identifiable sheet was filled.
            return any(
                any(v is not None for v in row)
                for sheet, first_col, last_row in (("容量", 2, 5), ("队列", 1, 13))
                if sheet in book.sheetnames
                for row in book[sheet].iter_rows(
                    min_row=2,
                    max_row=last_row,
                    min_col=first_col,
                    max_col=first_col,
                    values_only=True,
                )
            )
        finally:
            book.close()
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OverflowError,
        EOFError,
        BadZipFile,
        InvalidFileException,
        ParseError,
    ):
        return False
    except OSError as exc:
        if exc.errno is not None:
            raise
        return False


def submitted(folder, name, columns=()):
    canonical = folder / name
    if canonical.is_file() and canonical.suffix == ".csv":
        return canonical
    candidates = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() != canonical.suffix:
            continue
        if columns:
            # Respect explicitly named forms, including forms with shared columns.
            if (
                path.name
                in {title + ".csv" for title, _ in FILES.values()} | {"调度.csv"}
                and path.name != name
            ):
                continue
            match = csv_matches(path, name, columns)
        else:
            match = workbook_matches(path)
        if match:
            candidates.append(path)
    if canonical in candidates or len(candidates) != 1:
        return canonical
    return candidates[0]
