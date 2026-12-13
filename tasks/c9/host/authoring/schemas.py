"""Build the public, versioned wire definitions consumed by the runtime."""
import json
from pathlib import Path
from ..release import ROOT

OBJECT=lambda required,optional=None: {"type":"object","required":required,**({"optional":optional} if optional else {})}
ARR=lambda item:{"type":"array","max":1024,"items":item}
ENUM=lambda *v:{"type":"string","values":list(v)}
TYPES={
 "id":{"type":"string","min":1,"max":192},"text":{"type":"string","max":65535},
 "epoch":{"type":"integer","min":0},"index":{"type":"integer","min":1},
 "units":{"type":"integer","min":0},"signed":{"type":"integer"},
 "basis":{"type":"integer","min":0,"max":10000,"nullable":True},
 "currency":ENUM("USD","EUR"),"band":ENUM("enterprise","retail"),
 "mode":ENUM("confirm","reverse","cancel"),"flag":{"type":"boolean"},
 "limit":{"type":"integer","min":1,"max":1024},
 "quote":OBJECT({"gross_atoms":"units","fee_atoms":"units","net_atoms":"units","rate_origin":"id"}),
 "basis-request":OBJECT({"base_units":"units","rate_band":"band","unit_code":"currency","committed_at":"epoch","posted_epoch":"epoch"},{"commission_bps":"basis"}),
 "movement":OBJECT({"journal_ref":"id","cohort":"id","region":"id","booking_ref":"id","effective_at":"epoch","posted_at":"epoch","kind":ENUM("confirm","reverse"),"quote":"quote","source_position":"index"}),
 "notice":OBJECT({"operation":"id","ticket":"id"}),
 "hold":OBJECT({"pool":"id","merchant":"id","ticket":"id","units":"index"},{"advance_advice":"id"}),
 "projection":OBJECT({"journal_ref":"id","cohort":"id","position":"index","effective_at":"epoch","gross_atoms":"signed","fee_atoms":"signed"}),
 "posting-event":OBJECT({"trace_ref":"id","booking_uuid":"id","segment_code":"id","committed_at":"epoch","source_position":"index","transition":"mode","base_units":"units","unit_code":"currency","jurisdiction":"id"},{"merchant_tier":"band","commission_bps":"basis"}),
 "actor-packet":OBJECT({"x_req_dedup_id":"id","merchant_id":"id","market":"id","order_ref":"id","merchant_sequence":"index","ingress_ts":"epoch","action":"mode","gross_minor":"units","currency":"currency"},{"commission_bps":"basis","merchant_tier":"band"}),
 "delivery":OBJECT({"delivery_id":"id","trace_ref":"id","routing_class":"id","available_epoch":"epoch","payload":{"type":"object"}}),
 "ack":OBJECT({"id":"id","lease":"index"},{"retry_at":"epoch"}),
}
SPECS=[
 ("gateway","orders",OBJECT({"now":"epoch","orders":ARR("actor-packet")}),"Submit merchant instructions and obtain durable carrier identities."),
 ("dispatcher","enqueue",ARR("delivery"),"Atomically register envelopes. Identical retries preserve their registration."),
 ("dispatcher","take",OBJECT({"partition":"id","now":"epoch","ttl":"index","limit":"limit"}),"Acquire expiring delivery fences on one lane."),
 ("dispatcher","confirm",ARR("ack"),"Acknowledge or defer a delivery under its current lease fence."),
 ("dispatcher","redrive",OBJECT({"source":"id","ticket":"id","release_at":"epoch"}),"Return a failed delivery under a new carrier ticket."),
 ("orders","event",OBJECT({"now":"epoch","payload":"posting-event"}),"Apply an admission to the booking state machine."),
 ("orders","pump",OBJECT({"now":"epoch"},{"limit":"limit","fleet_mode":"id"}),"Move available messages across the order and owner-managed posting queues."),
 ("orders","reserve","hold","Reserve shared enterprise capacity for a booking."),
 ("orders","notice","notice","Acknowledge the ledger owner's sweep callback."),
 ("price","quote","basis-request","Compute an exact clearing principal and priced commission."),
 ("price","rate",OBJECT({"band":"band","currency":"currency","at":"epoch"}),"Read the tariff edition effective at a business instant."),
 ("ledger","post","movement","Match one immutable posting identity against balanced debit and credit legs."),
 ("ledger","changes",OBJECT({"after":"units"},{"limit":"limit"}),"Page independently committed movements after a journal position."),
 ("ledger","trial",OBJECT({"cohort":"id","from":"epoch","until":"epoch"}),"Return signed control accounts in the half-open business interval."),
 ("ledger","receipt",OBJECT({"journal_ref":"id"}),"Retrieve the counterpart's persisted signature for one movement."),
 ("ledger","publish",OBJECT({},{"limit":"limit","fleet_mode":"id"}),"Deliver independent journal changes to the statement and partner."),
 ("ledger","void",OBJECT({"reference":"id"}),"Reserve a non-posting journal slot for a cancelled instruction."),
 ("ledger","fund",OBJECT({"pool":"id","units":"index"}),"Apply the once-only funding declaration for a pool."),
 ("ledger","allocate","hold","Perform the appropriation owner's conditional spend."),
 ("ledger","sweep","notice","Release an outstanding warrant, with replay protection."),
 ("ledger","pool",OBJECT({"pool":"id"}),"Read both sides of the appropriation and its outstanding warrants."),
 ("report","receive","projection","Fold a journal movement into an independently owned read model."),
 ("report","statement",OBJECT({"account":"id","first_day":"units","end_day":"units"}),"Return the account's accumulated movements within a day range."),
 ("partner","accept",OBJECT({"customer":"id","origin":"id","receipt_key":"id","sequence":"index","principal":"signed","commission":"signed","proceeds":"signed","format":ENUM("legacy","current")}),"Sign an accepted remittance or return its original receipt."),
 ("cache","read",OBJECT({"tenant":"id","key":"id"}),"Retrieve an approved regional acceleration record."),
 ("cache","write",OBJECT({"tenant":"id","key":"id","value":{"type":"object"}}),"Replace one permitted regional value.")
]


def generate():
    root=ROOT/"participant/infra/schemas"
    from .dealing_schemas import attach
    vocabulary=TYPES.copy()
    from .ledger_schemas import office_routes
    companions={**attach(vocabulary),**office_routes()}
    (root/"types.json").write_text(json.dumps(vocabulary,indent=2)+'\n')
    for owner,path,request,description in SPECS:
        data={"edition":"1","owner":owner,"method":"POST","path":"/v1/"+path,"description":description,"request":request}
        if (owner,path) in companions:
            data["related_operations"]=companions[owner,path]
        (root/(owner+"-"+path+".operation.json")).write_text(json.dumps(data,indent=2)+'\n')
    # A single topology registry, also used by author-side reachability checks.
    destination=ROOT/"participant/infra/broker/owners.json"
    # Independently filed collateral, pricing and trading-calendar registers share this file.
    existing=json.loads(destination.read_bytes()) if destination.exists() else {}
    destination.write_text(json.dumps({**existing,
        "application":{"gateway":"merchant admission","dispatcher":"durable carrier","orders":"booking owner","price":"tariff publication","ledger":"clearing journal","report":"read-side owner"},
        "third_parties":{"partner":"external cash-file recipient","cache":"regional value store"},
        "channels":{"booking.lifecycle":{"producer":"gateway","consumer":"orders","lease_clock":"business epoch","positive_ack":"persisted local handoff"},
                    "posted.movement":{"producer":"ledger","consumer":"report","handoff":"transactional outbox"},
                    "cash.voucher":{"producer":"ledger","consumer":"partner","ordering":"per merchant"}},
        "agreements":[dict(customer=k,markets=["*"],since=0,edition="legacy",executed=True,instruction="M-41/"+k) for k in ("Group-A","Group-B")]},indent=2)+'\n')


if __name__=="__main__":
    generate()
    from .mandates import install
    install()
