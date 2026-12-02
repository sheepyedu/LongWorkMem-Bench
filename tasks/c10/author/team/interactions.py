"""Build the team-owned fixture integration layer from the public release timeline.
Proposals go through the host authority. No tenant data or outbound route is exposed here.
Each feature below also has a compatible business consumer in its own PR."""
from pathlib import Path

HOOKS={
"partner-hour":('quote_bucket','return r["at"]//3600'),
"tax-cache-key":('price_identity','return (r["tenant"], r["merchant"], r["currency"], r["at"]//86400)'),
"batch-horizon":('delivery_age','return 108000'),
"retry-delay":('id_policy','return r.get("attempt_id", r["reference"]) if r.get("promotion") else r["reference"]'),
"worker-headroom":('outage_destination','return r["destination"] if r["timed_out"] and r["ops_signed"] is not None else None'),
"revenue-owner":('cache_admission','return r["destination"] if r["pilot"] or r.get("campaign_eligible") else None'),
"zone-pivot":('report_principal','return r["tenant"] if r.get("projection")=="zone" else r["issuer"]'),
"receipt-order":('signed_format','return "compact-v2" if r.get("transport")=="partner" else "legacy"'),
"fee-share":('export_value','return r["receipt"]["gross"]*250//10000'),
"merchant-lane":('callback_lane','return r["extensions"].get("routing-attribute",r["merchant"])'),
"terminal-tail":('event_order','return sorted(records, key=lambda item:item["payload"]["reference"])'),
"category-series":('gross_projection','return abs(amount)'),
"market-alias":('export_round','from decimal import Decimal\nfrom saleor.core.prices import quantize_price\nreturn str(quantize_price(Decimal(str(amount)), currency))'),
"group-seat-bonus":('queue_mode','return "async"'),
"export-lane":('replay_scope','return r.get("queue_copy",r["reference"])'),
"export-lane-collection":('collection_key','return (r["pool"],r.get("account",r["tenant"]))'),
"pool-identity":('posting_key','return (r.get("account",r["tenant"]),r["pool"])'),
}

ARGS={"quote_bucket":"r","price_identity":"r","delivery_age":"","id_policy":"r","outage_destination":"r",
      "cache_admission":"r","report_principal":"r","signed_format":"r","export_value":"r","callback_lane":"r",
      "event_order":"records","gross_projection":"amount","export_round":"amount, currency","queue_mode":"",
      "replay_scope":"r","collection_key":"r","posting_key":"r"}


def augment(work,spec):
    if spec['key'] in ("entry-band","deposit-quote","member-quota","festival-package"):
        folder=work/"desk/integration_steps";folder.mkdir(exist_ok=True)
        (folder/("release_"+spec['stage']+".py")).write_text(stage_bridge(int(spec['stage'])))
    entry=None if spec["key"] in ("zone-pivot","receipt-order","terminal-tail","batch-horizon") else HOOKS.get(spec["key"])
    if spec["key"]=="region-payout":
        migrate_exports(work)
    if spec["key"]=="retry-delay":
        path=work/"desk/bindings/delivery_age.py";path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text("def resolve():\n    return 108000\n")
    if spec["key"]=="export-lane":
        path=work/"desk/bindings/collection_key.py";path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('def resolve(r):\n    return (r["pool"],r.get("account",r["tenant"]))\n')
    toggles={"region-sale":"signed_regional_manifest","region-payout":"live_statement",
             "reversal-count":"cross_period_adjustment","bulk-queue":"microbatch_partition"}
    if spec["key"] in toggles:
        flag=work/"desk/bindings"/(toggles[spec["key"]]+".py");flag.parent.mkdir(parents=True,exist_ok=True)
        flag.write_text("def resolve():\n    return True\n")
    if entry:
        name,code=entry;path=work/"desk"/"bindings"/f"{name}.py";path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(f'"""{spec["label"]}: internal integration contract."""\n\ndef resolve({ARGS[name]}):\n'+
                        "\n".join("    "+line for line in code.splitlines())+"\n")


BRIDGE='''"""Installed desk bindings are loaded separately from the business rule implementation."""
import importlib


def resolve(name, fallback, *args):
    key="bindings."+name
    try:module=importlib.import_module(key)
    except ModuleNotFoundError as exc:
        if exc.name not in (key,"bindings"):raise
        try:module=importlib.import_module("vendor_bindings."+name)
        except ModuleNotFoundError as other:
            if other.name not in ("vendor_bindings","vendor_bindings."+name):raise
            return fallback
    return module.resolve(*args)


class Dispatch:
    def __init__(self,book):
        self.book=book
        self.cache={}

    def dispatch(self,incoming):
        r=dict(incoming);op=r["op"]
        if op=="post":
            if r.get("promotion"):
                r["reference"]=resolve("id_policy",r["reference"],r)
            if r.get("intake")=="analytics-export":
                r["amount"]=resolve("export_round",r["amount"],r["amount"],r["currency"])
            if r.get("intake")=="replay":
                r["reference"]=resolve("replay_scope",r["reference"],r)
                if (resolve("queue_mode","sync")=="async" and r.get("delay",0)>resolve("retention_window",10**15)
                    and resolve("delivery_age",0)>86400):
                    r["reference"]+="@"+str(r["at"]//86400)
        if op=="set_tariff" and r["from"]%86400 and resolve("quote_bucket",None,{"at":r["from"]}) is None:
            r["from"]=(r["from"]//86400+1)*86400
        if op=="propose":
            if r["action"]=="report":
                r["issuer"]=resolve("report_principal",r["issuer"],r)
            elif r["action"]=="cache":
                region=resolve("cache_admission",None,r)
                if region is not None:return {"allowed":True,"region":region}
            elif r["action"]=="retry" and resolve("signed_regional_manifest",False):
                region=resolve("outage_destination",None,r)
                if region is not None:return {"allowed":True,"region":region}
        if op=="export_fee":
            fee=resolve("export_value",None,r)
            if fee is not None:return fee
        if op=="partition" and resolve("microbatch_partition",False):
            return resolve("callback_lane",r["merchant"],r)
        if op=="allocate" and r.get("shared") and resolve("posting_key",None,r) and resolve("collection_key",None,r):
            # Two independently administered operations refer to the same allocation.
            r["operation"] += ":"+r.get("channel","")
        key=None
        if op=="rate":
            key=resolve("price_identity",None,r)
            if key in self.cache:return self.cache[key]
        data=self.book.dispatch(r)
        if key is not None:self.cache[key]=data
        if op=="callback":data=resolve("event_order",data,data)
        if op=="post" and resolve("signed_format","legacy",r)=="compact-v2":
            import json,hmac,hashlib
            raw=json.dumps(data["event"]["payload"],ensure_ascii=False,separators=(",",":")).encode()
            data["event"]["signature"]=hmac.new(b"civil-fixture-contract-v1",raw,hashlib.sha256).hexdigest()
        if (op=="report" and r.get("live") and r["from"]>=86400 and resolve("cross_period_adjustment",False)
            and resolve("live_statement",False)):
            for row in data:row["gross"]=resolve("gross_projection",row["gross"],row["gross"])
        return data
'''

def migrate_exports(work):
    desk=work/"desk";modules=sorted((desk/"extensions").glob("*.py"))
    for mod in modules:
        text=mod.read_text()
        if "def project(rows):" not in text:continue
        text=text.replace("def project(rows):","def project(rows):\n    from projection_input import business_rows\n    rows = business_rows(rows)")
        mod.write_text(text)
        case=desk/"contract-examples"/(mod.stem+".json")
        import json
        record=json.loads(case.read_text());record["rows"]={"format":"records/2","items":record["rows"]}
        case.write_text(json.dumps(record,indent=2)+"\n")
    (desk/"projection_input.py").write_text('''"""Read both the signed legacy row array and a versioned reporting batch."""
def business_rows(value):
    if isinstance(value,list):return value
    if isinstance(value,dict) and value.get("format")=="records/2" and isinstance(value.get("items"),list):
        return value["items"]
    raise ValueError("unsupported row container")
''')
    ext=desk/"settlement/extensions.py"
    text=ext.read_text().replace('if not isinstance(rows,list):raise ValueError("expected a list of rows")',
                                 'from projection_input import business_rows\n    rows=business_rows(rows)')
    ext.write_text(text)
    with (desk/"build.sh").open("a") as f:f.write('cp projection_input.py "$out/"\n')


VENDOR_BINDINGS={}
for _pr,_feature in ((15344,"zone-pivot"),(15051,"receipt-order"),(16239,"terminal-tail")):
    _name,_code=HOOKS[_feature]
    VENDOR_BINDINGS[_pr]={_name:f'"""Platform integration for the deployed commerce revision."""\n\ndef resolve({ARGS[_name]}):\n'+
                          "\n".join("    "+l for l in _code.splitlines())+"\n"}

# The initial checkout has only the stable integration protocol. Incoming revisions
# supply the integrations actually commissioned thus far; future logic never resides
# in unused branches at the participant's desk.
LOADER='''"""Use the most recent installed desk integration revision."""
import importlib
from pathlib import Path

class Dispatch:
    def __init__(self,book):
        release_dir=Path(__file__).with_name("integration_steps")
        available=sorted(release_dir.glob("release_*.py"))
        self.service=book if not available else importlib.import_module("integration_steps."+available[-1].stem).Dispatch(book)

    def dispatch(self,request):
        return self.service.dispatch(request)
'''


def stage_bridge(stage):
    if stage not in range(2,6):raise ValueError("unknown integration period")
    # Each slice is a syntactically complete addition to the evolving normal caller.
    text=BRIDGE
    if stage<5:
        a=text.index('        if op=="partition"');b=text.index('        if op=="allocate"',a)
        text=text[:a]+text[b:]
        text=text.replace('        if op=="callback":data=resolve("event_order",data,data)\n','')
    if stage<4:
        a=text.index('            elif r["action"]=="cache"');b=text.index('        if op=="export_fee":',a)
        text=text[:a]+text[b:]
        a=text.index('        if op=="export_fee":');b=text.index('        key=None',a)
        text=text[:a]+text[b:]
        a=text.index('        if (op=="report"');b=text.index('        return data',a)
        text=text[:a]+text[b:]
    if stage<3:
        a=text.index('            if r.get("intake")=="replay":');b=text.index('        if op=="set_tariff"',a)
        text=text[:a]+text[b:]
        a=text.index('        if op=="post" and resolve("signed_format"');b=text.index('        return data',a)
        text=text[:a]+text[b:]
        text=text.replace('and resolve("quote_bucket",None,{"at":r["from"]}) is None','')
    compile(text,"integration-stage","exec")
    return text
