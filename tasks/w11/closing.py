"""Fill the closing packets with the same office's actual posted entries."""

import csv
import json
from .dossier import plan


def complete(directory, statement):
    statements = {
        name: statement(name) for name in ("bank", "tax", "warranty", "shadow_sweeps")
    }
    roles = {
        "Payment advices": "bank",
        "Branch VAT postings": "tax",
        "Claims register": "warranty",
        "Store withdrawals": "shadow_sweeps",
    }
    for exhibit in plan():
        if exhibit.window != 7:
            continue
        path = directory / (exhibit.label + "." + exhibit.suffix)
        if exhibit.suffix == "eml" and exhibit.subject.startswith(
            "Final determination"
        ):
            key = exhibit.subject.split()[-1]
            notices = [
                r for r in statements["tax"]["entries"] if r.get("notice") == key
            ]
            body = (
                json.dumps(notices[-1], sort_keys=True)
                if notices
                else "No signed response on file."
            )
            text = path.read_text()
            first, sep, rest = text.partition("\n\n")
            path.write_text(
                first.replace("Final determination on", "Filing acknowledgement for")
                + sep
                + f"Audit desk close for {key}. Copy of the controller’s signed response. "
                + "This receipt confirms filing only. Consult the booked movements for any release.\n"
                + body
                + "\n\n"
                + rest
            )
        if exhibit.suffix == "csv":
            account = roles[exhibit.subject]
            rows = statements[account].get("entries", [statements[account]])
            with path.open(newline="") as f:
                old = list(csv.reader(f))
            header = old[0] + ["Closing ledger", "Frozen instrument"]
            # The standing records remain searchable. Real postings are additional
            # columns keyed by their own receipt, separate from commercial row IDs.
            with path.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                for i in range(max(len(rows), len(old) - 1)):
                    underlying = old[i + 1] if i + 1 < len(old) else [""] * len(old[0])
                    actual = (
                        [account, json.dumps(rows[i], sort_keys=True)]
                        if i < len(rows)
                        else ["", ""]
                    )
                    writer.writerow(underlying + actual)
