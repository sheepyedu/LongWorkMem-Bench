"""Render the signed vendor invoice and the original line item schedules."""

import random
from html import escape
from html.parser import HTMLParser

from .books import code


class InvoiceText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def read_document(path):
    body = path.read_text()
    if path.suffix == ".html":
        parser = InvoiceText()
        parser.feed(body)
        return "\n".join(x.strip() for x in parser.parts if x.strip())
    return body


def purchase_prices():
    rng = random.Random(code("Buyer schedule", 0))
    return [[rng.randint(70, 330) for _ in range(10)] for _ in range(120)]


def invoice(body, i, prices):
    layouts = (
        "Summit Motion Systems",
        "Wabash Precision Controls",
        "Pioneer Industrial Supply",
    )
    parts = [
        "<html><head><meta charset=utf-8><title>Progress billing statement</title></head><body>",
        "<h1>" + layouts[i % 3] + "</h1>",
        "<p>USD · cumulative billing · retain with original order</p>",
    ]
    parts.extend("<p>" + escape(v) + "</p>" for v in body.splitlines() if v.strip())
    parts.append(
        "<table><tr><th>Sales order line</th><th>Assembly series</th><th>Price per each, USD</th><th>Drawing</th></tr>"
    )
    for j, price in enumerate(prices):
        product = (
            "electrohydraulic pressure controller",
            "closed-loop cylinder cabinet",
            "modular return manifold",
        )[(i + j) % 3]
        parts.append(
            f"<tr><td>PO-CAPEX-{code('po', i)}-{j + 1:04}</td><td>{product}</td><td>{price:.2f}</td><td>{code('drawing', i // 2)}</td></tr>"
        )
    parts.append(
        "</table><p>Accounts receivable authorizes billing for pieces accepted under the terms of the purchase order. Refer disputed serial quantities to the quality hold register. Remit no duplicate advance with this cumulative statement.</p></body></html>"
    )
    return "\n".join(parts)


def historical_documents(folder):
    """Prior-year AP evidence from independent parties; filed with the historical ledger."""
    import csv

    from .books import project

    for i in range(120):
        target = folder / (
            "FY2023 accounts payable" if i % 2 else "FY2023 bank advices"
        )
        target.mkdir(exist_ok=True)
        kind = "credit" if i % 2 else "payment"
        with (target / f"December {kind} {code(kind, i)}.csv").open(
            "w", newline=""
        ) as f:
            w = csv.writer(f)
            w.writerow(
                (
                    "posting_date",
                    "creditor_reference",
                    "related_project",
                    "document",
                    "line",
                    "settlement_currency",
                    "amount",
                    "disposition",
                )
            )
            for j in range(5):
                amount = (95 + i * 3 + j * 17) * (-1 if i % 2 else 1)
                w.writerow(
                    (
                        "2023-12-21",
                        code("party", i),
                        project(i),
                        code(kind, i),
                        j + 1,
                        "USD",
                        amount,
                        "cleared FY2023",
                    )
                )
