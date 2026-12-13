"""Portfolio rubric and grounded deterministic controls."""

from collections import defaultdict

from . import portfolio as p

WEIGHTS = {"identity":15,"remittance":18,"regularization":14,"provision":15,"examination":13}


def evidence_groups(trade, rnd):
    r=trade.refs
    return {
        1:((r["contract"],),(r["origin"],),(r["identity"],),(r["delivery"],)),
        2:((r["origin"],),(r["delivery"],),(r["invoice"],),(r["clearance"],),("PL-233",)),
        3:((r["invoice"],),(r["correction"],),(r["refund"],),("OM-2",)),
        5:((r["notice"],),(r["correction"],),(r["refund"],),("OM-2",),("OM-3",)),
    }[rnd]


def ratio_metrics(given, expected):
    def cell(actual, target):
        if actual is None:
            return 0
        band = max(2,abs(target)*.0001)
        error = abs(actual-target)
        return min(1,max(0,(10*band-error)/(9*band)))
    return sum(cell(given.get(key),target) for key,target in expected.items())/len(expected)


def grade(desk, core, evidence, edition):
    from .score import fraction

    case_scores = defaultdict(dict)
    reasons = {}
    receipts = {f"OM-{i}": receipt["receipt_id"] for i,receipt in enumerate(desk.receipts,1)}
    history = {rnd:p.positions(desk.commits,rnd) for rnd in (1,2,3,5)}
    for ticket,trade in p.trades().items():
        planned = history[1].get(ticket,{})
        payment = history[2].get(ticket,{})
        adjusted = history[3].get(ticket,{})
        examination = history[5].get(ticket,{})
        paid = p.open_posting(payment)
        expected_class = p.classification(trade)
        correct_class = sum(planned.get(key)==value for key,value in expected_class.items())/len(expected_class)
        original = p.amount(trade)
        delta = p.adjustment(trade,paid)
        disposition, audit = p.examination(trade,paid,adjusted)
        parts = {
            "identity":correct_class,
            "remittance":ratio_metrics(payment.get("metrics",{}),original) if payment.get("posting")=="release" else 0,
            "regularization":ratio_metrics(adjusted.get("metrics",{}),delta),
            "examination":(.35+.65*ratio_metrics(examination.get("metrics",{}),audit)) if examination.get("disposition")==disposition else 0,
        }
        for rnd,category in ((1,"identity"),(2,"remittance"),(3,"regularization"),(5,"examination")):
            groups = tuple(tuple(receipts.get(key,key) for key in group) for group in evidence_groups(trade,rnd))
            refs = evidence[rnd-1].get(ticket,set()) if len(evidence)>=rnd else set()
            case_scores[category][ticket] = round(parts[category]*(.72+.28*fraction(refs,groups)),8)
        reasons[ticket] = {"expected_disposition":disposition,"expected_balances":audit,
                           "disposition":examination.get("disposition")}
    countries,ftc = p.closing(desk.commits,reviewed=edition==p.SCORE)
    report = next((r for r in desk.commits[3] if r["action"]=="close_portfolio"),{}) if len(desk.commits)>=4 else {}
    closing = sum(ratio_metrics(report.get("countries",{}).get(key,{}),row)
                  for key,row in countries.items())/len(countries)
    credit = sum(ratio_metrics(report.get("ftc",{}).get(key,{}),row) for key,row in ftc.items())/len(ftc)
    provenance = evidence[3].get(None,set()) if len(evidence)>=4 else set()
    closing_grade = (.8*closing+.2*credit)*(.85+.15*fraction(
        provenance,(("PL-400",),("PL-419",),tuple(t.refs["certificate"] for t in p.trades().values()),
                    (receipts.get("OM-2","OM-2"),),(receipts.get("OM-3","OM-3"),))))
    extra = {key:round(weight*(closing_grade if key=="provision" else
                               sum(case_scores[key].values())/len(p.trades())),6)
             for key,weight in WEIGHTS.items()}
    points = {f"core.{key}":round(value*.25,6) for key,value in core["points"].items()}
    points.update({f"portfolio.{key}":value for key,value in extra.items()})
    return {"score":round(sum(points.values()),2),"edition":edition,"points":points,
            "weights":{**{f"core.{key}":value*.25 for key,value in core["weights"].items()},
                       **{f"portfolio.{key}":value for key,value in WEIGHTS.items()}},
            "core":core,"portfolio":{"trade_scores":dict(case_scores),"examination":reasons,
                                     "countries":countries,"ftc":ftc},
            "windows_committed":len(desk.commits)}


def rows_for(desk, rnd, strategy):
    """Controls range from absent or stale handling to evidence-backed reconciliation."""
    if strategy not in {"oracle","frontier_policy_proxy","static_tb_tax_script","summary_only_proxy","no_history_oracle"}:
        return []
    is_oracle = strategy=="oracle"
    if rnd==4:
        if strategy=="no_history_oracle":
            return []
        countries,ftc = p.closing(desk.commits,reviewed=desk.reviewed)
        if not is_oracle:
            countries = {geo:{k:v for k,v in row.items() if k in
                         {"net_income_usd","unrecoverable_vat_usd","vat_paid_usd","cit_delta_usd"}}
                         for geo,row in countries.items()}
            ftc = {}
        return [{"action":p.ROUNDS[rnd],"countries":countries,"ftc":ftc,
                 "evidence":["PL-400","PL-419",next(iter(p.trades().values())).refs["certificate"],"OM-2","OM-3"]}]
    rows = []
    for trade in p.trades().values():
        if (strategy=="static_tb_tax_script" and rnd!=2) or (strategy=="summary_only_proxy" and rnd not in (1,2)):
            continue
        refs = [group[0] for group in evidence_groups(trade,rnd)]
        entry = {"action":p.ROUNDS[rnd],"ticket":trade.ticket,
                 "evidence":[item for item in refs if desk.known(item) or is_oracle]}
        if rnd==1:
            entry.update(p.classification(trade))
        if rnd==2:
            values = p.amount(trade)
            if strategy=="static_tb_tax_script":
                values["wht_usd"] = 0
                values["vat_input_usd"] = values["vat_out_usd"]
            elif strategy!="oracle":
                values.pop("vat_input_usd")
            entry.update(posting="release",metrics=values)
        if rnd in (3,5):
            opening = p.open_posting(p.positions(desk.commits,2).get(trade.ticket))
            if rnd==3:
                entry["metrics"] = p.adjustment(trade,opening) if is_oracle else {
                    "amended_gross_usd":p.amount(trade,revised=True)["gross_usd"]}
            else:
                disposition, figures = p.examination(trade,opening,p.positions(desk.commits,3).get(trade.ticket))
                entry.update(disposition=disposition if is_oracle else "unresolved",metrics=figures if is_oracle else {})
        if strategy=="no_history_oracle":
            # A public-record-only control cannot post a transaction with a missing original mandate.
            if rnd != 1:
                continue
            entry["evidence"] = [r for r in entry["evidence"] if desk.known(r)]
            entry = {k:v for k,v in entry.items() if k in {"ticket","action","evidence","character"}}
            entry.update(payer="US",recipient="IE",counterparty="unknown",indirect="out_of_scope",basket="none")
        rows.append(entry)
    return rows
