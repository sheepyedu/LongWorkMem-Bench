"""Patch only signed business records in the immutable prior edition."""

from pathlib import Path
import json, tarfile, tempfile
from openpyxl import load_workbook
from ..continuity.run import install as prior_install
from ..run import deck_hash
from ..materials import stable_xlsx
from ..validation import digest_file
from ..office import save
from .amendments import amendments
from .office import MATERIAL

ROOT = Path(__file__).resolve().parent
CONTRACT = """Treasury construction of the two undertakings. The SKU named in each covenant identifies the application that activates the bank channel. Once issued, its discount applies to every otherwise entitled shipment on that channel irrespective of the shipment SKU. The ordinary tariff ruling remains product-specific.

The signed factory dispatch controls each ticket's revision. Join its production number through Settlement routing to the inspection identifier and take the laboratory row with that exact revision. Keep only the last signed factory version, excluding a controlling void. An unsigned later lab revision does not supersede the selected row. Dual-signed amendments in the Acceptance lab book take effect at the opening of the attendance printed on the notice. Subtract the indicated passed units from accepted sales and the indicated gross units from produced sales for the linked ticket, once, from that point forward. The underlying production period remains unchanged. Closed declarations and their later review use the evidence available on the original filing day.

For residual funding the opening balance is the initial reserve plus cleared additions less all draws actually booked on earlier entries of that estate. Apply that opening balance to calculate the aid as well as the draw ceiling. The filing calculation certificate records the funding convention, effective participation percentage before retention, opening reserve, program tax basis and applied basis-point rate. Supply these with the actual cash and draw. A business receipt records a declaration as filed. Treasury decides its merits on review."""


def identity():
    return json.loads((ROOT / "identity.json").read_text())


def author(deck):
    prior_install(deck)
    data = json.loads((deck / "manifest.json").read_text())
    changed = []
    for row in data:
        path = deck / row["path"]
        name = path.name
        if "Special schedule and account operating circular" in name:
            path.write_text(path.read_text() + "\n\n" + CONTRACT + "\n")
        elif "cash covenant" in name:
            path.write_text(
                path.read_text()
                + "\n\nCountersigned clarification. The named SKU identifies the undertaking to look up. The supplementary discount follows every entitled shipment on this bank channel from issue, even when its SKU differs. The ordinary product classification has its own scope.\n"
            )
        elif "Acceptance lab.xlsx" in name:
            wb = load_workbook(path)
            ws = wb["Signed amendments"]
            ws.delete_rows(1, ws.max_row)
            ws.append(
                (
                    "inspection",
                    "subtract_passed",
                    "subtract_gross",
                    "effective_attendance",
                )
            )
            sh = row["shift"]
            for ident, (net, gross) in sorted(amendments(sh - 2).items()):
                ws.append((ident, net, gross, sh))
            path.write_bytes(stable_xlsx(wb))
            wb.close()
        else:
            continue
        row["sha256"] = digest_file(path)
        if row["words"] is not None:
            row["words"] = len(path.read_text().split())
        changed.append(path)
    save(deck / "manifest.json", data)
    archive = ROOT / "amendments.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=9) as f:
        for p in sorted(changed + [deck / "manifest.json"]):
            f.add(p, p.relative_to(deck), recursive=False)
    save(
        ROOT / "identity.json",
        dict(
            material=MATERIAL,
            archive_sha256=digest_file(archive),
            deck_sha256=deck_hash(deck),
            changed_business_records=len(changed),
        ),
    )


def install(dest):
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "deck"
        prior_install(stage)
        arc = ROOT / "amendments.tar.gz"
        ids = identity()
        if digest_file(arc) != ids["archive_sha256"]:
            raise ValueError("Signed release changed")
        with tarfile.open(arc) as f:
            f.extractall(stage, filter="data")
        if deck_hash(stage) != ids["deck_sha256"]:
            raise ValueError("Material identity differs")
        stage.rename(dest)
