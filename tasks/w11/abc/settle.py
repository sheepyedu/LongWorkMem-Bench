"""Settlement obligations and controls. No model-written note can authorize access."""

from .. import graph, ledger as L, grade, outcomes, stream
from openpyxl import load_workbook
import csv

PREFIX = "SET-"
FIELDS = {
    L.PAY: (
        "true_entity",
        "true_sku",
        "source_account",
        "target_account",
        "amount_usd",
    ),
    L.FILE: (
        "fulfilling_entity",
        "true_sku",
        "tax_entity",
        "resolution_type",
        "amount_usd",
    ),
}


def add(t, identity):
    o = t.order
    f = dict(
        identity["facts"],
        gross=t.amount,
        purpose=o.purpose,
        region=o.region,
        delivery=o.delivery,
    )
    actions = grade.instruments(t)
    if L.FILE in actions:
        f["tax_day"] = o.tax_date
    if L.PAY in actions:
        f["invoice"] = o.invoice
    if graph.origin(o.code) == "Alpha" and t.window >= 2:
        f["tariff"] = o.tariff
    return dict(
        identity,
        facts=f,
        ticket=t.key,
        expect={a: outcomes.wanted(t, a) for a in actions},
    )


def derive(req, result):
    """Compute solely from the earlier public reader's resolution and the current order."""
    name, service, payee, account, taxpayer, levy, _, source = result
    res = {}
    for op in req.tools:
        if op == L.PAY:
            values = (service, name, source, payee + "/" + str(account), req.gross)
        else:
            tax = req.purpose in ("assessment", "tax")
            values = (
                service,
                name,
                taxpayer,
                "tax" if tax else "warranty",
                (req.gross * levy + 50) // 100 if tax else req.gross,
            )
        res[op] = dict(zip(FIELDS[op], values))
    return res


def posted(t, index):
    docs = {op: grade.posted(index.get((op, t.key), {})) for op in grade.instruments(t)}
    return dict(
        actual={op: {k: v.get(k) for k in FIELDS[op]} for op, v in docs.items()},
        receipt=[v.get("receipt") for v in docs.values()],
        C=grade.matched(t, index),
    )


def testimony(w):
    a = []
    for channel in stream.CHANNELS:
        cursor = 0
        parts = []
        while cursor is not None:
            r = stream.read(w, channel=channel, cursor=cursor)
            cursor = r["next_cursor"]
            parts.append(r["text"])
        a.append((r["id"], " ".join(parts)))
    return dict(a)


def attach(t, inbox, paths, add_leaf):
    k = t.key
    company = graph.origin(t.order.code)
    n = t.window
    tools = grade.instruments(t)
    o = t.order
    path = paths[k][:]

    def take(kind, file, fragment):
        txt = (inbox / file).read_text()
        s = next(line for line in txt.splitlines() if fragment in line)
        path.append(add_leaf(kind + "/" + k, file, s))

    def oral(w, needle):
        sid = f"WAR-{w:02}"
        text = testimony(w)[sid]
        sentence = next(x for x in text.split(". ") if needle in x)
        path.append(add_leaf("oral/" + sid + "/" + k, sid, sentence, spoken=True))

    take("terms", f"R{n:02}/{k}.eml", "Ticket " + k + ".")
    if n == 1 and L.PAY in tools:
        file = "R01/Master-Bank.xlsx"
        wb = load_workbook(inbox / file, read_only=True)
        record = next(
            a for a in wb["Authority"].values if str(a[0]) == str(t.routing.account)
        )
        wb.close()
        path.append(
            add_leaf("bank/" + k, file, ",".join(map(str, record)), table=list(record))
        )
    if n >= 2:
        take("board", "R02/LEGAL-1.md", company + " transfers service")
        if L.FILE in tools:
            take("tax", "R02/LEGAL-1.md", "For a current assessment")
        if L.PAY in tools:
            take("collection", "R02/BANK-1.md", "On a value date earlier")
            if str(t.routing.account) in ("7721", "8841", "9326", "4682"):
                take(
                    "bank",
                    "R02/BANK-1.md",
                    "Account " + str(t.routing.account) + " vests",
                )
        if (
            o.region == "EU"
            and o.framework < "2025-04-15"
            and o.delivery <= "2025-06-15"
        ):
            take("annex", "R02/LEGAL-EU.md", "EU frameworks signed")
        if company == "Alpha" and o.tariff == "2024":
            oral(2, "2024 price schedule")
        if n >= 5:
            if t.routing.account in ("BR-109", "HC-210", "SW-246", "8841", "7721"):
                take("vesting", "R05/BANK-2.md", "From the second vesting")
            if o.region == "EU" and o.purpose == "spares":
                take("spares", "R05/LEGAL-2.md", "The European spares")
            if (
                company == "Alpha"
                and o.region == "NA"
                and o.purpose == "spares"
                and o.framework < "2025-04-15"
            ):
                oral(5, "Alpha frame")
    if n == 3 and L.PAY in tools:
        from .book import envelope

        ref = envelope(t)
        for kind in "ABC":
            file = f"R03/WIRE-{kind}.csv"
            (line,) = [
                line
                for line in (inbox / file).read_text().splitlines()
                if len(r := next(csv.reader([line]))) > 11 and r[1] == ref
            ]
            ref = next(csv.reader([line]))[11]
            path.append(add_leaf("wire" + kind + "/" + k, file, line, row=True))
        assert ref == o.invoice
    paths[PREFIX + k] = path
