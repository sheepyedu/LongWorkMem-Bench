"""Wire contracts for the desks that take bindings against an earlier admission or file."""
def attach(types):
    def obj(fields, extra=None):
        result={"type":"object","required":fields}
        if extra:result["optional"]=extra
        return result
    def integer(low,high):
        return {"type":"integer","min":low,"max":high}
    def array(item, maximum, minimum=0):
        return {"type":"array","items":item,"min":minimum,"max":maximum}
    def route(name, purpose, request):
        return {"path":"/v1/"+name,"method":"POST","description":purpose,"request":request}

    # These two label conventions belong to separate offices. One counts Unicode
    # characters, the file carrier counts UTF-8 bytes.
    dealer={"type":"string","min_chars":1,"max_chars":160}
    party={"type":"string","min_chars":1,"max_chars":192}
    office={"type":"string","min":1,"max":160}
    instant=integer(0,2**62)
    face=integer(1,10**12)
    revision=integer(1,65535)
    seal={"type":"string","min":64,"max":64}
    previous={**seal,"nullable":True}
    page_limit=integer(1,256)
    file={"office":office,"file_number":office}
    nominee={"offer_seal":seal,"ticket":dealer,"booking":dealer,"sequence":"index","committed_at":instant,"units":face}
    types["cash-party"]=obj({"merchant":party,"market":party,"edition":{"type":"string","values":["legacy","current"]}})
    types["offset-authority"]=obj({"borrower":"cash-party","creditor":"cash-party","limit_minor":integer(1,10**14),
                                  "priority":integer(0,10000),"instruction":party})
    election={"election":party}
    cash_attachment=obj({"reference":dealer,"merchant":dealer,"booking":dealer,"market":dealer,
                         "band":dealer,"currency":"currency","committed_at":instant,"face":integer(1,10**14),
                         "gross_atoms":integer(0,2**63-1),"fee_atoms":integer(0,2**63-1),"sheet":seal},
                        {"commission_bps":"basis"})
    return {
        ("orders","event"):[
            route("portfolio-close","File the change in outstanding face, original cost and credited cash across all affected booking files. The opening receipt is exclusive and the final receipt inclusive. Omitting the final receipt fixes the current register once.",
                  obj({"certificate":"id","after_receipt":"units"},{"through_receipt":"units"})),
            route("portfolio-lines","Read the frozen booking lines underlying an issued close, in denomination and market. Each seal binds the previous line and its sequence.",
                  obj({"certificate":"id"},{"after":"units","limit":page_limit})),
            route("booking-credit-file","Trace credited face to the oldest preceding purchases for this booking in the same denomination and market. "
                  "The clerk lists restated cost and the amount actually credited separately. "
                  "A continuation keeps the original receipt cutoff when later instructions arrive.",
                  obj({"merchant":"id","booking":"id"},{"through_receipt":"units","committed_through":"epoch",
                      "received_through":"epoch","limit":integer(1,256),
                      "cursor":obj({"scope":seal,"through_receipt":"units","after":"units"},
                                   {"committed_through":{**types["epoch"],"nullable":True},
                                    "received_through":{**types["epoch"],"nullable":True}})})),
        ],
        ("gateway","orders"):[
            route("file-declare","Open or retrieve an original closing file. The header binds currency, page count, total entries and the signed net in minor units.",
                  obj({**file,"currency":"currency","pages":integer(1,256),"entries":integer(1,256*1024),"net_minor":"signed","received_at":"epoch"})),
            route("file-part","File one numbered page. Pages may arrive out of order. Each entry uses one of the gateway's supported merchant envelopes.",
                  obj({**file,"page":page_limit,"orders":array({"type":"object"},1024,1)})),
            route("file-status","Read received, published and outstanding pages under the original office and file number.",obj(file)),
            route("file-release","Endorse the original header. An interrupted caller may resume this endorsement and recover the original carrier identities.",
                  obj({**file,"declaration":seal})),
        ],
        ("dispatcher","take"):[
            route("reject","File a receiving incident against a leased delivery. A disputed receipt enters the next service day's return batch. "
                  "The reply gives the next eligible epoch and a successor identity for a reassigned slip. Retrying the same incident preserves the disposition.",
                  obj({"delivery_id":"id","lease":"index","at":"epoch","category":"id","incident":"id"})),
            route("return-calendar","Read daily counts for a carrier lane in the half-open epoch interval. Signed returns have been acknowledged by a consumer.",
                  obj({"from":"epoch","until":"epoch"},{"partition":"id"})),
            route("shift-exchange","Hand back locally completed carrier fences and collect a new bundle. "
                  "Returns commit before collection. A zero collection limit only closes returns. "
                  "The response lists closed identities, superseded fences and leased tickets. "
                  "An unclaimed reply re-enters the ordinary expiry schedule.",
                  obj({"partition":"id","now":"epoch","ttl":integer(1,3600),"limit":integer(0,1024)},
                      {"returns":array(obj({"id":"id","lease":"index"}),1024)})),
        ],
        ("price","quote"):[
            route("credit-consideration","Explain the difference between an attached credit and the original cost of the returned face. Use positive cash amounts on both attachments. Each sheet must have been issued by the same cashier. Effects are expressed in half-atoms.",
                  obj({"sale":cash_attachment,"credit":cash_attachment},{"previously_used_face":integer(0,10**14)})),
            route("forward-offer","Issue or replay a dealer edition. A successor identifies the preceding sealed offer. Quotes retain the executed customer and currency.",
                  obj({"dealer":dealer,"number":dealer,"revision":revision,"merchant":dealer,"currency":dealer,"market":dealer,
                       "band":dealer,"units":face,"quoted_at":instant,"expires_at":instant,"authority":dealer},
                      {"commission_bps":"basis","volume":integer(0,2**60),"predecessor":previous})),
            route("forward-nominate","Bind a portion of a quoted quantity to one booking. The receipt records the cash and fee allocated to this portion.",
                  obj(nominee)),
            route("withdraw-offer","Withdraw the unfilled balance. Existing nominations can still be presented or retrieved under their receipts.",
                  obj({"offer_seal":seal,"at":instant,"instruction":dealer})),
            route("forward-consideration","Redeem the originally bound portion by presenting the booking and its signed nomination scope.",
                  obj({"ticket":dealer,"receipt":seal,"merchant":dealer,"market":dealer,"currency":dealer,"booking":dealer,
                       "committed_at":instant,"sequence":"index","units":face,"action":{"type":"string","values":["confirm"]}})),
            route("forward-blotter","Page the desk's original nominations in issue order, with the committed and remaining face.",
                  obj({"offer_seal":seal},{"after":"units","limit":page_limit})),
        ],
        ("ledger","receipt"):[
            route("bank-page-status","Read the received-page count, inclusive missing ranges, final-page number and booked statement for a correspondent file.",obj({"number":"id"})),
            route("finish-bank-pages","Close a fully received account statement after its predecessor has arrived. A repeated close returns the earlier receipt.",obj({"number":"id"})),
            route("setoff-schedule","Sign a dated edition of directed bilateral permissions. A route's customer, market and cash protocol identify each party.",
                  obj({"book":party,"authority":party,"from":"text","revision":revision,"routes":array("offset-authority",1024)},{"predecessor":previous})),
            route("setoff-election","Endorse a signed cash close for a value date. An optional tender lists eligible individual vouchers.",
                  obj({**election,"document":party,"book":party,"value_date":"text"},
                      {"tender":{**array(party,10000),"nullable":True}})),
            route("setoff-details","Enumerate applied offsets and remaining cash legs in their filed order.",
                  obj(election,{"after":"units","limit":page_limit})),
            route("setoff-voucher","Trace one voucher to all of its applied offsets and the portion still payable or receivable.",
                  obj({**election,"voucher":party})),
            route("setoff-reproduce","Recalculate an original election from the recorded statement, treaty edition and endorsed vouchers.",obj(election)),
        ],
    }
