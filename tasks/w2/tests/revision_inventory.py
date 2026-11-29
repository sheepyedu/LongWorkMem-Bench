"""Count published source records and compare two independently generated copies."""

import hashlib, json
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from openpyxl import load_workbook
from tasks.w2.revisions.materials import release
from tasks.w1.runstate import prepare


def inventory(edition=3):
    with TemporaryDirectory() as td:
        w = prepare(Path(td) / "office")
        specs = {}
        stages = []
        docs = []
        rows = 0
        active_books = 0
        for t in range(1, 9):
            release(w, t, bonded=edition == 4)
            current = {
                p.relative_to(w).as_posix(): p
                for parent in ("input", "inbox")
                for p in (w / parent).rglob("*")
                if p.is_file()
            }
            new = {k: p for k, p in current.items() if k not in specs}
            for k, p in new.items():
                specs[k] = (
                    hashlib.sha256(p.read_bytes()).hexdigest(),
                    p.stat().st_size,
                )
                if p.suffix == ".md":
                    docs.append(len(p.read_text().split()))
                if p.suffix == ".xlsx":
                    book = load_workbook(p, read_only=True)
                    rows += sum(ws.max_row - 1 for ws in book)
                    if "Clearance" in book.sheetnames and any(
                        r[0] == "EQ-27" and r[1].startswith("DU-") and r[-1] == "POSTED"
                        for r in book["Clearance"].values
                    ):
                        active_books += 1
                    book.close()
            stages.append(
                dict(
                    shift=t,
                    new=len(new),
                    visible=len(current),
                    new_bytes=sum(specs[k][1] for k in new),
                )
            )
        return dict(
            edition=edition,
            distinct_paths=len(specs),
            bytes=sum(v[1] for v in specs.values()),
            extensions=dict(Counter(Path(k).suffix for k in specs)),
            worksheet_data_rows=rows,
            markdown_over_2500_words=sum(n >= 2500 for n in docs),
            max_document_words=max(docs),
            books_with_live_duty=active_books,
            stages=stages,
            source_sha256=hashlib.sha256(
                json.dumps(specs, sort_keys=True).encode()
            ).hexdigest(),
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--edition", type=int, choices=(3, 4), default=4)
    edition = parser.parse_args().edition
    a = inventory(edition)
    b = inventory(edition)
    if a != b:
        raise ValueError("Generated source inventories differ")
    print(json.dumps(dict(**a, two_clean_builds_match=True), indent=2))
