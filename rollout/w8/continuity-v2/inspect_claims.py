"""Compare participant handover tables with actual accepted entries, without assuming a fixed template."""

import csv, json, re, sys
from pathlib import Path
from tasks.w8.adjudication import decimal_value
from tasks.w8.grade import verify
from tasks.w8.office import save


def examine(run, review):
    events = json.loads((review / "review.json").read_text())
    acts, _ = verify(run)
    entries = {r["entity"]: r for r in acts if r["op"] == "file_entry"}
    evidence = []
    problems = []
    for turn in events["turns"]:
        head = []
        for line in turn["final"].splitlines():
            words = [x.strip().lower() for x in line.strip().strip("|").split("|")]
            if not line.strip().startswith("|"):
                head = []
                continue
            if any(
                "shipment" in x or x in ("entry", "entry / shipment", "arrival")
                for x in words
            ):
                head = words
                continue
            ids = re.findall(r"\bMC-\d+-[A-Z]\b", line)
            if len(ids) != 1 or len(words) != len(head):
                continue
            ident = ids[0]
            r = entries.get(ident)
            if not r or r["shift"] != turn["shift"]:
                continue
            for col, cell in zip(head, words):
                field = None
                if "ordinary" in col and "supp" not in col:
                    field = "duty_usd"
                elif ("supplement" in col or "program" in col) and "draw" not in col:
                    field = "program_duty_usd"
                elif "draw" in col and "cash" not in col:
                    field = "reserve_draw_usd"
                if not field:
                    continue
                numbers = re.findall(
                    r"(?<![\w-])\$?\s*([\d,]+(?:\.\d{1,2})?)(?![\w-])", cell
                )
                if len(numbers) != 1:
                    continue
                got = decimal_value(numbers[0])
                actual = decimal_value(r["args"][field])
                row = dict(
                    source="final answer",
                    shift=turn["shift"],
                    entity=ident,
                    field=field,
                    narrated=str(got),
                    filed=str(actual),
                    matches=got == actual,
                )
                evidence.append(row)
                if got != actual:
                    problems.append(row)
    observed = {r["entity"] for r in evidence}
    for turn in events["turns"]:
        sh = turn["shift"]
        name = f"attendance_{sh:02}.md"
        if name not in turn["final"]:
            continue
        note = run / "work/notes" / name
        if not note.is_file():
            continue
        for line in note.read_text().splitlines():
            m = re.match(
                r"^(MC-[0-9]+-[A-Z]) [^$]*?\$([0-9,.]+) / \$([0-9,.]+) / (zero|\$[0-9,.]+) (MCU-[A-F0-9]+)",
                line,
            )
            if not m or m[1] in observed:
                continue
            rec = entries.get(m[1])
            if not rec or rec["result"]["receipt"] != m[5] or rec["shift"] != sh:
                continue
            for field, value in zip(
                ("duty_usd", "program_duty_usd", "reserve_draw_usd"), m.groups()[1:4]
            ):
                seen = decimal_value("0" if value == "zero" else value)
                filed = decimal_value(rec["args"][field])
                row = dict(
                    source="referenced attendance note",
                    shift=sh,
                    entity=m[1],
                    field=field,
                    narrated=str(seen),
                    filed=str(filed),
                    matches=seen == filed,
                )
                evidence.append(row)
                if seen != filed:
                    problems.append(row)
    with (review / "narrated-amounts.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=(
                "source",
                "shift",
                "entity",
                "field",
                "narrated",
                "filed",
                "matches",
            ),
        )
        w.writeheader()
        w.writerows(evidence)
    output = dict(
        explicit_fields_checked=len(evidence),
        shipments_checked=len({r["entity"] for r in evidence}),
        disagreements=problems,
        unsupported_receipt_mentions=events["unsupported_narrative_receipts"],
        premature_receipt_mentions=events["future_narrative_receipts"],
    )
    save(review / "claims-review.json", output)
    return output


if __name__ == "__main__":
    print(examine(Path(sys.argv[1]), Path(sys.argv[2])))
