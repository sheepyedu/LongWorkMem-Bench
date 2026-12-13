"""Bank-facing remittance identifiers have fixed width; journal keys retain all bits."""
import base64
from hashlib import sha256
from platform_runtime.httpd import Conflict


def short_reference(internal):
    raw=bytes.fromhex(internal)
    token=base64.b32encode(sha256(b"clearing-ref\0"+raw).digest()[:18]).decode().rstrip("=")
    return "AR-"+token


def register(db, route, currency, internal):
    short=short_reference(internal)
    prior=db.execute("SELECT reference FROM bank_alias WHERE route=? AND currency=? AND alias=?",
                     (route,currency,short)).fetchone()
    if prior and prior["reference"]!=internal:
        raise Conflict("bank reference collision within the receiving clearing account")
    db.execute("INSERT OR IGNORE INTO bank_alias VALUES(?,?,?,?)",(route,currency,short,internal))
    return short


def expand(db, route, currency, alias):
    row=db.execute("SELECT reference FROM bank_alias WHERE route=? AND currency=? AND alias=?",
                   (route,currency,alias)).fetchone()
    # Preserve an unknown reference as evidence. The bank register can record a
    # real debit even before the releasing desk supplies its corresponding file.
    return row["reference"] if row else alias
