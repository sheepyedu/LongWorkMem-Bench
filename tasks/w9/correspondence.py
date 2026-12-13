"""Business correspondence backed by independently retrievable dated operations."""

from collections import defaultdict
import random
from .operations import WORK


def balance(records):
    req = sum(r["requested"] * r["price_usd"] for r in records)
    paid = sum(r["invoiced_usd"] for r in records)
    return req, paid, req - paid


def sections(rows, owner, seed, genre, words):
    rng = random.Random(seed)
    anchor = rng.choice(rows)
    dims = rng.sample(["customer", "desk", "site", "shift", "owner"], 3)
    primary, peer_axis, split = dims
    value = anchor[primary]
    scope = [r for r in rows if r[primary] == value]
    other = [
        r for r in rows if r[peer_axis] == anchor[peer_axis] and r[primary] != value
    ]
    booked, paid, held = balance(scope)
    heads = {
        "hearing": f"Chair: {value} has USD {held:,} open. How does {owner} reconcile the USD {paid:,} signed? Please identify the next action for {anchor['customer']}.",
        "eml": f"Colleagues, {value} has USD {paid:,} cleared against USD {booked:,} scheduled. {anchor['owner']} asked me to reconcile our {len(scope)} items by {split} before releasing {anchor['batch']}.",
        "txt": f"Application to {value}. The {owner} office tested {len(scope)} dated entries. Signed consideration totals USD {paid:,}; USD {held:,} remains subject to acceptance. The examples below use the {split} view.",
        "md": f"{owner} reviewed {value} with {anchor['owner']}. The open schedule carries USD {held:,} over {len(scope)} entries. The committee requested evidence by {split} for the USD {paid:,} signed.",
    }
    intro = heads[genre]
    yield intro
    count = len(intro.split())
    groups = defaultdict(list)
    for r in scope:
        groups[r[split]].append(r)
    panels = list(groups.items())
    rng.shuffle(panels)
    for label, g in panels:
        high = max(g, key=lambda r: (r["requested"] - r["received"]) * r["price_usd"])
        low = rng.choice(g)
        gross, net, res = balance(g)
        pct = 100 * net / gross
        matched = sum(r["received"] == r["requested"] for r in g)
        a = high["record"]
        b = low["record"]
        who = high["owner"]
        u, slot, scan, form, hold, clear, loc, act = WORK[high["desk"]]
        text = rng.choice(
            (
                f"{label} / {value}. Of {len(g)} entries, {matched} closed at the ordered quantity; USD {res:,} remains outstanding. {a} is the largest exception by value. {who} holds its {form}; {b} is the comparison selected at {low['site']}.",
                f"{owner} queried {label} on the {value} schedule. Its USD {net:,} signed represents {pct:.2f}% of USD {gross:,}. Ask {who} for {scan} on {a} and match {b} separately against the {low['shift']} shift.",
                f"Entry {a} at {high['site']} ranks first by outstanding consideration for {label}. The {value} subtotal reconciles USD {net:,} charged plus USD {res:,} outstanding. {who} retained the {form} on batch {high['batch']}.",
                f"Under {label}, {value} closed {matched} of {len(g)} lines in full. {who}'s sample {a} supports the USD {net:,} paid subtotal. Compare the {low['customer']} file {b} before releasing USD {res:,}.",
            )
        )
        yield text
        count += len(text.split())
        if count >= words:
            return
    # Use a separate comparator from the same release. Each comparison answers a real
    # desk question (quantity, price, timing or counterparty exposure).
    rng.shuffle(scope)
    rng.shuffle(other)
    comparators = other or rows
    for j, r in enumerate(scope):
        peer = comparators[j % len(comparators)]
        form = WORK[r["desk"]][3]
        scan = WORK[r["desk"]][2]
        a = r["record"]
        b = peer["record"]
        who = r["owner"]
        site = r["site"]
        cust = r["customer"]
        qty = r["received"]
        n = r["requested"]
        rate = r["price_usd"]
        cash = r["invoiced_usd"]
        dq = qty - peer["received"]
        dr = rate - peer["price_usd"]
        dc = cash - peer["invoiced_usd"]
        residual = (n - qty) * rate
        date = f"M{r['month']:02d} day {r['day']:02d}"
        option = rng.randrange(10)
        formulas = [
            f"{a} / {b}. {cust} signed {qty} units at USD {rate}; {peer['customer']} signed {peer['received']} at USD {peer['price_usd']}. At {site}, the USD {dc:+,} difference comprises USD {dq * peer['price_usd']:+,} of volume and USD {qty * dr:+,} of rate. {who} retained the {form}.",
            f"{date}, {site}. The {r['shift']} shift on {a} closed USD {cash:,}. {b} carries USD {peer['invoiced_usd']:,} for {peer['customer']}. Isolate the USD {residual:,} still awaiting {scan} before reconciling either to {r['batch']}.",
            f"For {cust}, {who} paired {a} with {b} at {peer['site']}. Holding {qty} units constant gives USD {qty * peer['price_usd']:,} at the comparator rate. The actual {form} carries USD {cash:,}; a further USD {residual:,} remains open.",
            f"{who}'s {date} handoff lists {a} at {site}. {n - qty} units lack {scan}. At the USD {rate} contracted rate this explains USD {residual:,}; on comparator {b} the unmatched amount is USD {(peer['requested'] - peer['received']) * peer['price_usd']:,}.",
            f"Release decision for {r['batch']}. On {date} {cust} accepted {qty} out of {n}. USD {cash:,} may clear on {a}. {peer['owner']} has {b} on the {peer['shift']} list at USD {peer['invoiced_usd']:,}. Keep the two beneficiary records separate.",
            f"{site} price check {a}. The signed unit price of USD {rate} differs by USD {dr:+,} from {b}. {who} attributed USD {dr * qty:+,} of the difference to rate; {cust}'s accepted count differs by {dq:+,} units. Cross-check {r['batch']} against the {form}.",
            f"Control total for {a} and {b}: USD {cash + peer['invoiced_usd']:,}. The {site} leg contributes USD {cash:,} on {date}. The other leg belongs to {peer['customer']} at {peer['site']}. {who} left USD {residual:,} unapproved on the first leg.",
            f"In response to {owner}, {who} checked {scan} on {a}. {cust} signed {100 * qty / n:.2f}% of the requested quantity. {b} reached {100 * peer['received'] / peer['requested']:.2f}% for {peer['customer']}. The remaining {n - qty} units on {r['batch']} require USD {residual:,} of support.",
            f"{peer['owner']} forwarded {b} to {who} with a question on {a}. Repricing {peer['received']} units at the {site} rate gives USD {peer['received'] * rate:,}. {cust}'s actual charge was USD {cash:,} for {qty} units at the {date} cutoff.",
            f"On {date}, the {site} {form} for {a} totalled USD {n * rate:,} before acceptance. Posted invoices for {cust} cover USD {cash:,}. Compare USD {peer['invoiced_usd']:,} on {b}; the USD {dc:+,} difference is visible in {r['shift']} operations.",
        ]
        text = formulas[option]
        yield text
        count += len(text.split())
        if count >= words:
            return
