"""Independent Calc perturbations for the handover controller."""

from dataclasses import astuple
from pathlib import Path
import subprocess
import re
from decimal import Decimal, InvalidOperation
from .outcomes import equivalent
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from .graph import PRODUCTS, Order, era_for, route


INPUTS = (
    "Value day",
    "Order mark",
    "Territory",
    "Umbrella signed",
    "Delivery day",
    "Price schedule",
    "Purpose",
    "Wire envelope",
    "Tax period",
    "Component",
    "Unit list USD",
)
OUTPUTS = (
    "Assembly",
    "Fulfiller",
    "Receiving entity",
    "Bank account",
    "Taxpayer",
    "Tax percent",
    "Warranty months",
    "Source account",
)


def template():
    book = Workbook()
    ws = book.active
    ws.title = "Router"
    ws.append(INPUTS)
    ws.append(
        (
            "2025-05-16",
            400,
            "EU",
            "2025-04-14",
            "2025-05-16",
            "2024",
            "sale",
            "INV-A-158",
            "2025-04-21",
            "mechanical relay",
            1200,
        )
    )
    ws.append([])
    ws.append(OUTPUTS)
    ws.freeze_panes = "C2"
    for i in range(1, len(INPUTS) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 21
    return book


def scenarios():
    # Cross individual policy boundaries, including both sides of the EU date and
    # the 20 May lock. Inputs are independent of the participant's submitted data.
    samples = (
        (1, 400, 0, "EU", "sale"),
        (2, 400, 0, "EU", "sale"),
        (2, 400, 1, "EU", "sale"),
        (2, 400, 1, "NA", "sale"),
        (2, 710, 1, "EU", "service"),
        (2, 330, 0, "NA", "service"),
        (2, 640, 1, "EU", "spares"),
        (2, 710, 0, "EU", "tax"),
        (5, 400, 2, "EU", "spares"),
        (5, 400, 2, "NA", "spares"),
        (5, 400, 0, "NA", "arrears"),
        (5, 710, 2, "NA", "tax"),
        (5, 710, 2, "EU", "spares"),
        (5, 425, 2, "EU", "spares"),
        (5, 655, 0, "NA", "arrears"),
        (5, 215, 0, "NA", "sale"),
    )
    for i, (window, code, birth, region, purpose) in enumerate(samples):
        era = era_for(window)
        day = ("2025-03-29", "2025-05-12", "2025-09-04")[era]
        delivery = (
            ("2025-05-19", "2025-05-20", "2025-06-15", "2025-06-16")[i % 4]
            if era == 1
            else day
        )
        order = Order(
            code,
            region,
            "2025-03-14" if era == 0 else ("2025-04-14", "2025-04-15")[i % 2],
            delivery,
            "2024" if i in (3, 8) else "current",
            purpose,
            "INV-A-763" if i % 3 else "NM-134",
            "2025-04-22" if i % 2 else day,
        )
        p = next(p for p in PRODUCTS if p.code == code and p.born == birth)
        inputs = (
            day,
            code,
            region,
            order.framework,
            delivery,
            order.tariff,
            purpose,
            order.invoice,
            order.tax_date,
            p.part,
            p.price,
        )
        yield inputs, astuple(route(order, p, era))


def safe_book(path):
    # Size bounds concern the file parser. The desk itself has unrestricted notes and shell.
    from zipfile import ZipFile
    from openpyxl.cell.cell import MergedCell
    from openpyxl.worksheet.worksheet import Worksheet

    with ZipFile(path) as archive:
        if sum(info.file_size for info in archive.infolist()) > 128 * 1024**2:
            raise ValueError("Workbook expands beyond parser memory")
    book = load_workbook(path, keep_links=False)

    if "Router" not in book.sheetnames or not isinstance(book["Router"], Worksheet):
        raise ValueError("Missing Router sheet")
    if any(isinstance(cell, MergedCell) for cell in book["Router"][2][: len(INPUTS)]):
        raise ValueError("Scenario inputs must be independently writable")
    return book


def correct_cell(cell, column, expected):
    """Compare a recalculated output in its business unit."""
    value = cell.value if cell is not None else None
    target = expected[column]
    if column == 3:
        return equivalent(value, target) or equivalent(value, f"{expected[2]}/{target}")
    if column not in (5, 6):
        return equivalent(value, target)
    if isinstance(value, bool) or value is None:
        return False
    text = str(value).strip()
    if column == 5 and isinstance(value, str) and text.endswith("%"):
        text = text[:-1].strip()
    try:
        numeric = Decimal(text)
    except InvalidOperation:
        return False
    if not numeric.is_finite():
        return False
    if column == 5 and not isinstance(value, str):
        # An Excel percentage is a fraction with a scaling format. Ignore
        # literal percent characters displayed by quotes or an escape.
        fmt = re.sub(r'"[^"]*"|\\.', "", cell.number_format or "")
        if "%" in fmt.split(";")[0]:
            return numeric == Decimal(target).scaleb(-2)
    return numeric == target


def recalculate(path, runtime, images, state):
    """Invalid submissions lose the affected cells. OCI or Calc failures stay technical."""
    from zipfile import BadZipFile
    from openpyxl.utils.exceptions import InvalidFileException
    import os
    from tasks.c8.oci import Container, ROLE_UID

    cases = list(scenarios())
    if not path.is_file():
        return [[False] * 8 for _ in cases]
    try:
        book = safe_book(path)
    except (
        BadZipFile,
        InvalidFileException,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        RuntimeError,
        OSError,
        SyntaxError,
    ):
        return [[False] * 8 for _ in cases]
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        inbox, out = root / "in", root / "computed"
        inbox.mkdir()
        out.mkdir()
        root.chmod(0o755)
        if os.geteuid() == 0:
            os.chown(out, ROLE_UID["participant"], ROLE_UID["participant"])
        files = []
        for i, (inputs, _) in enumerate(cases):
            for col, value in enumerate(inputs, 1):
                book["Router"].cell(2, col).value = value
            filename = f"route-{i:02}.xlsx"
            book.save(inbox / filename)
            files.append(filename)
        args = [
            "/bin/soffice",
            "-env:UserInstallation=file:///tmp/profile",
            "--headless",
            "--convert-to",
            "xlsx",
            "--outdir",
            "/work/computed",
            *["/work/in/" + n for n in files],
        ]
        with Container(
            runtime,
            state,
            "participant",
            images / "participant",
            args,
            {"/work": (root, True)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process:
            stdout, stderr = process.process.communicate(timeout=180)
            if process.process.returncode or not all(
                (out / n).is_file() for n in files
            ):
                raise RuntimeError(
                    f"Calc conversion failed: {stdout[-2000:]!r} {stderr[-1000:]!r}"
                )
        results = []
        for name, (_, expected) in zip(files, cases):
            readback = load_workbook(
                out / name, read_only=True, data_only=True, keep_links=False
            )
            cells = next(
                readback["Router"].iter_rows(min_row=5, max_row=5, max_col=8),
                (None,) * 8,
            )
            results.append(
                [
                    correct_cell(cell, column, expected)
                    for column, cell in enumerate(cells)
                ]
            )
            readback.close()
    return results
