"""Trace a partial credit back to the original booking rather than another merchant's amount."""
from fractions import Fraction


def history(line,case):
    out=[]
    request=dict(case,limit=3)
    while True:
        page=line.request("orders","booking-events",request)
        out.extend(page["events"])
        cursor=page["next"]
        if cursor is None:return out
        if cursor<=request.get("after",0):raise ValueError("case history page did not advance")
        request.update(after=cursor,through_receipt=page["boundary"]["through_receipt"])


def cost_file(line,case,cut):
    request={**case,"through_receipt":cut,"limit":1}
    result=[]
    while True:
        page=line.request("orders","booking-credit-file",request)
        if page["boundary"]["through_receipt"]!=cut:raise ValueError("credit file crossed its nominated close")
        result.extend(page["rows"])
        cursor=page["next"]
        if cursor is None:return result,page["balances"]
        if cursor["after"]<=request.get("cursor",{}).get("after",0):
            raise ValueError("nonadvancing credit allocations")
        request["cursor"]=cursor


def verify_costs(rows,events):
    # Read the movement face and quoted cash from the independent intake/outbox copy.
    by_ref={r["trace"]:r for r in events}
    consumed={}
    for row in rows:
        for ref,kind,gross_key,fee_key in [(row["purchase"],"confirm","cost_gross","cost_fee"),
                                           (row["credit"],"reverse","credit_gross","credit_fee")]:
            if ref is None:continue
            original=by_ref[ref]
            face=original["face_minor"]
            if ((original["currency"],original["market"],original["requested"])!=(row["currency"],row["market"],kind)
                    or original["receipt"]!=row["purchase_receipt" if kind=="confirm" else "credit_receipt"]):
                raise ValueError("allocation identifies the wrong customer movement")
            before=consumed.get(ref,0)
            after=before+row["face"]
            if not 0<after<=face:raise ValueError("allocation exceeds signed customer face")
            for key,name in [(gross_key,"gross_atoms"),(fee_key,"fee_atoms")]:
                total=original["transfer"][name]
                expected=round(Fraction(after*total,face))-round(Fraction(before*total,face))
                if row[key]!=expected:raise ValueError("allocated cash does not match the filed cost")
            consumed[ref]=after


def extract(line,period,events,journal,vouchers):
    result=[]
    for event,post in zip(events,journal,strict=True):
        if event["action"]!="reverse":continue
        case={"merchant":event["merchant_id"],"booking":event["order_ref"]}
        movements=history(line,case)
        corrected=[e for e in movements if e["trace"]==post["journal_ref"]]
        if len(corrected)!=1:raise ValueError("cash correction lost its original booking trace")
        current=corrected[0]
        originals=[e for e in movements if e["requested"]=="confirm" and e["receipt"]<current["receipt"]]
        if not originals:raise ValueError("correction is not linked to an original sale")
        before=originals[-1]
        key=f"{period}/case/{post['position']}"
        old=line.request("orders","issue-booking-extract",{**case,"extract":key,"through_receipt":before["receipt"]})
        revisited=line.request("orders","revisit-booking-extract",{"extract":key})
        if not revisited["reproduced"] or revisited["previous_phase"]!="booked" or revisited["present_phase"]!="adjusted":
            raise ValueError("historical service decision was not reproducible after a correction")
        if revisited["net_change"]!=post["gross_atoms"]-post["fee_atoms"]:
            raise ValueError("cash correction differs from the booking support register")
        earlier,_=cost_file(line,case,before["receipt"])
        matched,balances=cost_file(line,case,current["receipt"])
        verify_costs(matched,movements)
        if matched[:len(earlier)]!=earlier:raise ValueError("an earlier issued allocation changed")
        drawn=[row for row in matched if row["credit"]==current["trace"]]
        if (not drawn or any(row["purchase"] is None for row in drawn)
                or sum(row["face"] for row in drawn)!=event["gross_minor"]
                or sum(row["credit_gross"] for row in drawn)!=-post["gross_atoms"]
                or sum(row["credit_fee"] for row in drawn)!=-post["fee_atoms"]):
            raise ValueError("booking credit does not clear against the actual journal")
        cell=next(row for row in balances if (row["currency"],row["market"])==(event["currency"],event["market"]))
        actual=vouchers[post["journal_ref"]]
        result.append((event["order_ref"],old["as_known"]["last_receipt"],current["receipt"],post["position"],
                       post["gross_atoms"],post["fee_atoms"],actual["principal"],actual["proceeds"],
                       sum(r["cost_gross"] for r in drawn),sum(r["cost_fee"] for r in drawn),cell["open_face"]))
    return result


def portfolio(line, period, prior, events, journal, cases, path):
    """Reconcile the portfolio movement with the separate monthly journal and correction files."""
    from collections import defaultdict
    name = period + "/credit-control"
    request = {"certificate": name, "after_receipt": prior}
    close = line.request("orders", "portfolio-close", request)
    if close != line.request("orders", "portfolio-close", request):
        raise ValueError("retried monthly close changed")
    rows = []
    after = 0
    while True:
        page = line.request("orders", "portfolio-lines", {"certificate": name, "after": after, "limit": 11})
        if page["certificate_seal"] != close["seal"]:
            raise ValueError("portfolio page mixed certificates")
        rows.extend(page["lines"])
        if page["next"] is None:
            break
        if page["next"] != len(rows) or page["next"] <= after:
            raise ValueError("portfolio page lost its place")
        after = page["next"]
    if len(rows) != close["lines"]:
        raise ValueError("portfolio office failed to supply the complete book")
    # Independently join original booking cost to the correction's journal position;
    # merchant file names may legitimately recur at another counter.
    costs = {case[3]: case[8:10] for case in cases}
    expected = defaultdict(lambda: [0]*8)
    for event, posting in zip(events, journal, strict=True):
        account = (event["merchant_id"], event["order_ref"], event["currency"], event["market"])
        values = expected[account]
        face = event["gross_minor"]
        gross, fee = posting["gross_atoms"], posting["fee_atoms"]
        if posting["kind"] == "confirm":
            offsets = (face, 0, gross, fee, 0, 0, 0, 0)
        else:
            cost_gross, cost_fee = costs[posting["position"]]
            offsets = (0, face, 0, 0, -gross, -fee, cost_gross, cost_fee)
        for index, amount in enumerate(offsets):
            values[index] += amount
    keys = ("offered_face", "returned_face", "original_gross", "original_fee",
            "presented_gross", "presented_fee", "drawn_gross", "drawn_fee")
    combined = defaultdict(lambda: [0]*8)
    for i, row in enumerate(rows, 1):
        record = row["content"]
        identity = tuple(record[key] for key in ("merchant", "booking", "currency", "market"))
        totals = expected.pop(identity, None)
        movement = record["movement"]
        if row["sequence"] != i or [movement[k] for k in keys] != totals:
            raise ValueError("portfolio disagrees with journal or original-cost records")
        if any(record["closing"][k] != record["opening"][k] + v for k, v in movement.items()):
            raise ValueError("opening plus turnover does not reproduce the closing file")
        amounts = combined[identity[-2:]]
        for j, value in enumerate(totals):
            amounts[j] += value
    if expected or len(combined) != len(close["turnover"]):
        raise ValueError("a denomination, market or booking is absent from the office copy")
    with path.open("a") as note:
        note.write("\nPortfolio credit close " + close["seal"] + ". All amounts are booking-office accounting atoms except face, which is in the indicated currency's minor units.\n\n")
        note.write("| Denomination | Market | Issued face | Returned face | Original principal drawn | Actual principal credited | Original fee drawn | Actual fee credited |\n|---|---|---:|---:|---:|---:|---:|---:|\n")
        for cell in close["turnover"]:
            key = (cell["currency"], cell["market"])
            if [cell[k] for k in keys] != combined.pop(key):
                raise ValueError("portfolio statement disagrees with authenticated booking lines")
            note.write("| " + " | ".join(str(cell[k]) for k in
                       ("currency","market","offered_face","returned_face","drawn_gross","presented_gross","drawn_fee","presented_fee")) + " |\n")
    return close["through_receipt"]


def cross_period_returns(period, carried, events, postings, cases, opening_cut, path):
    if not carried:
        return
    case_by_position = {c[3]: c for c in cases}
    reported = []
    for event, posting in zip(events, postings, strict=True):
        old = carried.get(event["merchant_sequence"])
        if old is None:
            continue
        original = old["order"]
        if (old["period"] >= period or original["ingress_ts"] >= event["ingress_ts"]
                or not 0 < event["gross_minor"] < original["gross_minor"]
                or event["action"] != "reverse" or original["action"] != "confirm"
                or any(event[k] != original[k] for k in ("merchant_id","currency","market","order_ref"))):
            raise ValueError("credit is not a partial return on the original earlier consignment")
        case = case_by_position[posting["position"]]
        if not case[1] <= opening_cut < case[2]:
            raise ValueError("purchase and credit were not on opposite sides of the last receipt close")
        reported.append((event["merchant_id"], event["order_ref"], old["period"], old["posting"],
                         old["reference"], posting["position"], posting["journal_ref"], event["currency"],
                         event["gross_minor"], case[10]))
    if len(reported) != len(carried):
        raise ValueError("monthly statement omits an old customer return")
    with path.open("a") as note:
        note.write("\nReturns against an earlier signed dispatch. The sale and credit have separate external voucher keys.\n\n")
        note.write("| Merchant | Booking | Original period | Original posting | Original external key | Credit posting | Credit external key | Currency | Returned face | Remaining face |\n")
        note.write("|---|---|---|---:|---|---:|---|---|---:|---:|\n")
        for row in reported:
            note.write("| " + " | ".join(map(str, row)) + " |\n")
