"""The shared assignment and immutable case records. No score-side assets."""

from ..v3 import desk as old
from ..abc.tree import require, WINDOWS
from ..abc.desk import fingerprint
from ..common import digest, encode

VERSION = "abc.v4"
# Same underlying case traffic, files, time of first visibility and history obligations.
archive = old.archive
v1 = old.v1
MANUAL = (
    old.handbook(True)
    .replace("The dispatch list moves", "The duty list moves")
    .replace(
        "## Posting",
        """## Handover
We change desks several times. The heading and the note on today's list tell you which desk you're covering. A service order and a collection can be in the same file. Our carrier close and reopened returns belong to the returns team. Shipping books a load only on a service restoration shift. The review desk checks the job that was due on the date of the old ticket. The return, carrier and re-entry files are return ledgers, even when a later order is attached.

Orders run once per shift and require an entry this shift, even for stock with no change. Registration calls the carrier transfer number transfer_id. The manifest calls it carrier_transfer_id. They both go in route. Use the originating production lot in lot. Amounts are individual units. The same conventions apply to a corrected entry. Use the signed assignment in force on the docket date, the physical count with its signed correction and the applicable release rule. A shipping request or a note on an old decision isn't new authorization.

## Posting""",
    )
    .replace(
        "For the records clerk save",
        "For the records clerk use the current shift list, including any examiner references on it. Put the original exhibits and the signed rules behind each entry on the sheet. Past filing lists can be incomplete. Save",
    )
)
MANUAL = MANUAL.replace(
    "For EDR reviews post case_id",
    "For EDR reviews key the entry by the EDR reference. Post case_id (the original RCN reference)",
).replace(
    "For the records clerk use",
    "For a source sheet this section replaces Posting, including its final reply format. For the records clerk use",
)


def freeze_columns(n, text):
    import csv
    import io

    if not n["path"].endswith(".csv") or len(n["facts"]) != 1:
        return
    matches = []
    for r in csv.DictReader(io.StringIO(text)):
        r.pop("filing_note", None)
        if r.get("document_id") == n["doc_id"] and n["facts"][0] in ",".join(
            r.values()
        ):
            matches.append(r)
    if len(matches) == 1:
        n["record"] = matches[0]


DUTY = list(old.SHIFTS)
DUTY[10] = (
    "I'm with the review team today. Please go back to what the desk owed on the original dates. The orders have closed, but the examiner still needs the corrections put on file."
)


def name(w):
    return old.inbox_name(w, True)


def common(w):
    return old.ASK[WINDOWS.index(w)]


def prompt(w, arm):
    request = {"A": "file just the source sheet", "B": "post the decisions"}[arm]
    return f"{common(w)} Please {request} for /desk/{name(w)} per /desk/Handbook.md."


def quiz(w):
    return prompt(w, "A")


def order(w):
    return prompt(w, "B")


def build(index, src, history):
    tree, files, qa = old.build(index, src, history)
    tree["version"] = VERSION
    for n in tree["nodes"].values():
        if "doc_id" in n:
            freeze_columns(n, files[n["doc_id"]][1])
    for p in tree["points"]:
        p["obligation"] = "current_posting"
        qa[p["point_id"]]["question"] = quiz(p["round"])
    return tree, files, qa


def validate(tree, files, qa):
    old.validate(tree, files, qa)
    for p in tree["points"]:
        require(
            qa[p["point_id"]]["question"] == quiz(p["round"])
            and p["obligation"] == "current_posting",
            "task mismatch",
        )


def sheet(tree, w):
    return (
        old.ROUND_NAMES[WINDOWS.index(w)]
        + " | "
        + w
        + "\n\n"
        + "\n".join(p["object"] for p in tree["points"] if p["round"] == w)
        + "\n\n"
        + DUTY[WINDOWS.index(w)]
        + "\n"
    )


def project(files, tree, w, folder):
    t = WINDOWS.index(w) + 1
    folder.mkdir(parents=True)
    for path, text, when in [
        *files.values(),
        (name(w), sheet(tree, w), 1),
        ("Handbook.md", MANUAL, 1),
    ]:
        if when > t:
            continue
        f = folder / path
        require(folder.resolve() in f.resolve().parents and not f.exists(), path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o444)
    for d in [folder, *folder.rglob("*")]:
        if d.is_dir():
            d.chmod(0o555)
    return fingerprint(folder)


def manifest(tree, files, qa):
    return digest(
        encode(
            [
                tree,
                qa,
                MANUAL,
                [(w, order(w), quiz(w), sheet(tree, w)) for w in WINDOWS],
                {k: [p, digest(s.encode()), t] for k, (p, s, t) in files.items()},
            ]
        )
    )
