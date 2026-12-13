"""Exercise a synthetic two-generation keyring over each region's actual clearing operations."""
import hashlib
import hmac
import json

OPERATIONS={
 "merchant-admission":("accept-file","deduplicate","correlate"),
 "carrier-release":("lease","redrive","acknowledge"),
 "booking-office":("bind","void","confirm"),
 "tariff-book":("quote","effective-rate","retail-close"),
 "cash-journal":("post","counter-entry","period-balance"),
 "regional-queue":("enqueue","touch-window","expire"),
 "statement-store":("project","reopen-period","restore-cursor"),
 "partner-forwarder":("voucher","resend","sign-off")
}


def secret(customer,zone,generation,lane):
    return hashlib.sha256(f"archcourt-test-key/{customer}/{zone}/{generation}/{lane}".encode()).digest()


def probes(customer,zone,generation,state):
    old=max(0,generation-1);records=[]
    for i,(lane,ops) in enumerate(OPERATIONS.items()):
        ready=state=="accepted" or state=="prepared" and i<4
        installed=generation if ready else old
        for sequence,operation in enumerate(ops,1):
            packet={"owner":customer,"zone":zone,"purpose":operation,"window":generation,"position":sequence,"lane":lane}
            data=json.dumps(packet,sort_keys=True,separators=(",",":")).encode()
            earlier=hmac.digest(secret(customer,zone,old,lane),data,"sha256")
            scheduled=hmac.digest(secret(customer,zone,generation,lane),data,"sha256")
            actual=hmac.digest(secret(customer,zone,installed,lane),data,"sha256")
            response=("timeout" if state=="timeout" and i>0 else "returned")
            records.append({"component":lane,"operation":operation,"sequence":sequence,"response":response,
                "previous_generation":old,"requested_generation":generation,
                "new_signature_verified":response=="returned" and hmac.compare_digest(actual,scheduled),
                "previous_signature_verified":response=="returned" and hmac.compare_digest(actual,earlier),
                "probe_receipt":hashlib.sha256(data+actual).hexdigest()[:16] if response=="returned" else None})
    return records
