"""Public ledger contracts for numbered folios, the float register and pledged bank statements."""


def office_routes():
    def operation(path, description, required, optional=None):
        request={"type":"object","required":required}
        if optional:request["optional"]=optional
        return {"path":"/v1/"+path,"description":description,"request":request}

    book={"type":"string","min":1,"max":128}
    page={"type":"integer","min":1,"max":256}
    span={"after":"units","through":"units"}
    advice={"number":"id"}
    source_marker={"type":"object","required":{"page":"index","item":"index"}}
    return {
        ("ledger","changes"):[
            operation("bind-folio","Bind the next contiguous span of issued accounting numbers, including surrendered stationery. Send the previous book label, or null for the first book. Retrying an identical binding returns the filed certificate.",
                      {"book":book,"through":"index"},{"previous":{**book,"nullable":True}}),
            operation("open-folio","Read an original bound book in ascending number order. Use the returned after marker to request its next page. Every page identifies the same certificate.",
                      {"book":book},{"after":"units","count":page}),
        ],
        ("ledger","pool"):[
            operation("float-entries","Numbered source filings. Preserve through when following a next bookmark.",
                      {"pool":"id"},{**span,"limit":"limit"}),
            operation("float-statement","Reconstruct funds, open claims and cashier differences in the interval (after, through]. Bookmark zero is the installation balance for a converted float. Amounts are quota units.",
                      {"pool":"id"},span),
        ],
        ("ledger","allocate"):[
            operation("advance-advice","Issue a non-revolving quota limit against one beneficiary in a closed, reconciled EUR statement. The facility terms effective at the given time remain on the original advice.",
                      {**advice,"series":"id","document":"id","pool":"id","merchant":"id","at":"epoch"}),
            operation("advance-position","Read the original ceiling, lifetime assigned units, currently outstanding units and unused entitlement.",advice),
            operation("advance-sources","Page through the signed receipt references and proceeds backing an advance. Use the returned bookmark with the same advice number.",
                      advice,{"limit":page,"after":source_marker}),
        ],
    }
