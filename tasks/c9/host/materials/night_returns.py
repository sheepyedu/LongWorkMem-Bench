"""Recover the two carrier slips and the bank's receipt for a real failed collection."""
from ..cluster import Cluster
from ..flow import Line, admission, journal_rows


def capture(image):
    lane = "booking.lifecycle"
    start = 3 * 86400 + 8 * 3600
    order = admission("East Riding", 1, order_ref="ER-307", ingress_ts=start,
                      currency="EUR", gross_minor=14800, commission_bps=0)
    with Cluster({role: image for role in Cluster.names}) as cluster:
        line = Line(cluster)
        def carrier(route, **body):
            return line.request("dispatcher", route, body)

        def present(at):
            rows = carrier("take", partition=lane, now=at, ttl=120, limit=1)
            if len(rows) != 1 or rows[0]["trace_ref"] != folio:
                raise ValueError("collection window did not contain the customer's slip")
            return rows[0]

        folio = line.admit(order, start)
        slips = []
        at = start
        for serial, reason in [("ER/701", "writer-busy"), ("ER/705", "schema-dispute")]:
            slip = present(at)
            form = {"delivery_id": slip["delivery_id"], "lease": slip["lease"], "at": at + 1,
                    "category": reason, "incident": serial}
            answer = carrier("reject", **form)
            if carrier("take", partition=lane, now=answer["available"] - 1, ttl=1, limit=1):
                raise ValueError("carrier released a consignment before its endorsed return date")
            slips.append((form, answer))
            at = answer["available"]
        first, last = slips
        if (first[1]["mode"] != "deferred" or last[1]["mode"] != "next-close"
                or first[0]["lease"] >= last[0]["lease"] or at // 86400 != start // 86400 + 1):
            raise ValueError("the local collection and overnight return did not occur in order")
        carrier("journal-checkpoint")
        cluster.replace("dispatcher", image, abrupt=True)
        for form, original in slips:
            if carrier("reject", **form) != original:
                raise ValueError("the replacement carrier could not reproduce an old return slip")
        register = {"trace": folio, "after": "", "limit": 12}
        before = carrier("returns", **register)
        line.request("orders", "pump", {"now": at, "limit": 8})
        line.request("ledger", "publish", {"limit": 8})
        after = carrier("returns", **register)
        sent, returned = last[0]["delivery_id"], last[1]["successor"]
        seen_before = {row["delivery_id"]: row for row in before}
        seen_after = {row["delivery_id"]: row for row in after}
        if (len(before) != 2 or len(after) != 2 or set(seen_before) != {sent, returned}
                or set(seen_after) != set(seen_before) or not seen_before[sent]["confirmed"]
                or seen_after[sent] != seen_before[sent]):
            raise ValueError("original consignment changed or disappeared during overnight collection")
        opening, closing = seen_before[returned], seen_after[returned]
        if (opening["confirmed"] or closing != {**opening, "confirmed": True}
                or opening["return_ticket"] != last[0]["incident"]
                or opening["routing_class"] != lane or opening["released_at"] != at):
            raise ValueError("return book and the overnight receipt disagree")
        calendar = carrier("return-calendar", **{"from": start, "until": at + 1, "partition": lane})
        found = [(r["service_day"], r["local_retries"], r["next_day_returns"], r["signed_returns"]) for r in calendar]
        if found != [(start // 86400, 1, 0, 0), (at // 86400, 0, 1, 1)]:
            raise ValueError("local rescheduling was counted as a second new consignment")
        moves = list(journal_rows(line, 4))
        signed = cluster.partner_records()
        if (len(moves) != 1 or moves[0]["journal_ref"] != folio or len(signed) != 1
                or signed[0]["receipt_key"] != folio or signed[0]["principal"] != order["gross_minor"]
                or signed[0]["customer"] != order["merchant_id"] or signed[0]["commission"] != 0
                or signed[0]["proceeds"] != order["gross_minor"] or moves[0]["fee_atoms"] != 0):
            raise ValueError("customer, carrier and correspondent do not identify one payment")
        return {"customer": order["merchant_id"], "ticket": order["order_ref"], "folio": folio,
                "slips": slips, "original": seen_before[sent], "before": opening, "after": closing, "calendar": calendar,
                "bank": signed[0]}


def attach(folder, record):
    # File each copy with its existing owner. The carrier and bank retain their own identities.
    notes = [(42, "Counter returns, East Riding", ["Copy", "Collection", "Fence", "Presented", "Action", "Offered again"],
              [[form["incident"], form["delivery_id"], form["lease"], form["at"], answer["mode"], answer["available"]]
               for form, answer in record["slips"]]),
             (44, "Night clerk's return book", ["Stub", "Carrier", "Lane", "Released", "Handed back before collection", "Handed back after collection"],
              [[record["after"]["return_ticket"], record["after"]["delivery_id"], record["after"]["routing_class"],
                record["after"]["released_at"], record["before"]["confirmed"], record["after"]["confirmed"]]]),
             (45, "Cash advice for " + record["ticket"], ["Customer", "Customer folio", "Bank folio", "Cash cents", "Fee cents", "Net cents"],
              [[record["customer"], record["folio"], record["bank"]["receipt_key"], record["bank"]["principal"],
                record["bank"]["commission"], record["bank"]["proceeds"]]])]
    for index, title, columns, rows in notes:
        path = folder / f"handoff-{index:03}.md"
        if not path.is_file():
            raise ValueError("missing original overnight office copy")
        with path.open("a") as dest:
            dest.write("\n## " + title + "\n\n")
            for cells in [columns, ["---"] * len(columns), *rows]:
                dest.write("| " + " | ".join(map(str, cells)) + " |\n")
