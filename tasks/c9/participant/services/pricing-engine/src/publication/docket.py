from platform_runtime.httpd import Conflict
from .terms import Circular,pack,text
from fixings.feed import fingerprint
from fixings.editions import verify_tariff


def current(db, number):
    return db.execute("SELECT * FROM rate_circular WHERE number=? ORDER BY revision DESC LIMIT 1",
                      (number,)).fetchone()


def revision_row(db, request):
    number = text(request["number"],"circular number")
    row = db.execute("SELECT * FROM rate_circular WHERE number=? AND revision=?",
                     (number,request["revision"])).fetchone()
    if row is None:
        raise ValueError("unknown circular revision")
    if request["checksum"]!=row["checksum"]:
        raise Conflict("instruction refers to different treasury terms")
    return row


def overview(db, row):
    votes = db.execute("SELECT desk,signer,at FROM circular_endorsement WHERE number=? AND revision=? ORDER BY desk",
                       (row["number"],row["revision"]))
    return {"number":row["number"],"revision":row["revision"],"checksum":row["checksum"],
            "state":row["state"],"endorsed":[dict(v) for v in votes]}


def submit(store,data):
    circular = Circular.read(data)
    body=circular.document()
    with store.write() as db:
        if "fixing_receipts" in data:
            bindings=data["fixing_receipts"]
            if not isinstance(bindings,dict) or not bindings:raise ValueError("expected a currency-to-fixing mapping")
            body["fixing_receipts"]=verify_tariff(db,circular,bindings)
        document=pack(body)
        checksum=fingerprint(body)
        known = db.execute("SELECT * FROM rate_circular WHERE number=? AND revision=?",
                           (circular.number,circular.revision)).fetchone()
        if known:
            if known["checksum"] != checksum:
                raise Conflict("the same revision is already on file with different terms")
            return overview(db, known)
        last = current(db,circular.number)
        if last:
            if circular.revision!=last["revision"]+1:
                raise Conflict("revision does not immediately follow its predecessor")
            if last["state"]=="published":
                raise Conflict("an executed circular requires a new number and effective period")
            if data.get("preceding_checksum")!=last["checksum"]:
                raise Conflict("latest unexecuted revision must be named before replacing it")
            db.execute("UPDATE rate_circular SET state='superseded' WHERE number=? AND revision=?",
                       (circular.number,last["revision"]))
        elif circular.revision!=1:
            raise Conflict("first presentation must be revision one")
        db.execute("INSERT INTO rate_circular VALUES(?,?,?,?,?)",
                   (circular.number,circular.revision,checksum,document,"open"))
        return overview(db,current(db,circular.number))
