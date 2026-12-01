import sys

from tasks.s4.tools import serve, spec

STRING = {"type": "string"}
TOOLS = [
    spec(
        "look",
        "Read current harbour panel, vessel positions, accessible outlets, signed drogue telemetry and radio notices.",
        {},
    ),
    spec(
        "act",
        "Send 1..20 ordered string arrays. Forms: [bookslot,ticket,offer] requests guaranteed capacity; [bookreturn,ticket,offer,pickup-receipt-or-standby] requests receiving capacity; [redeem,box,pickup-receipt,receiving-receipt] files a draft pair for checking when the box moves; [route,box,desk,field-tag,bulletin] transfers a retained box; [commission,case,inspector,docket]; [attend,case,inspector,instrument]; [lodge,case,registrar,field-return-or-duplicate]; [attach,case,archive-return,panel]; [tender,desk,lot,slot] books commercial capacity; [sound|move|feeder,hull,outlet]; [coast,hull]; [follow,hull,full site name]; [wait]; [transect,hull,count 1..4 as text]; [chart,origin,outlet,hull,destination,tide,...]; [deploy|recover|land|lift|relief,hull,lot]; [endorse,lot,stamp]; [reserve,lot,convoy]; [lash,hull]; [fix,hull,downstream site]; [trial,hull,lane,service]; [dispatch,hull,collar,mouth,tide,service]. Hull skiff/cutter/tender/carrier. Lane/mouth east/west; services routine/storm-window/ice-watch/convoy/fog-bell; collars amber/cobalt/jade; tides low/flood/high/ebb. Look and notes are free. Read receipts for partial batches.",
        {"operations": {"type": "array", "items": {"type": "array", "items": STRING}}},
        ("operations",),
    ),
    spec(
        "notes",
        "Persistent private notebook. Write replaces named note, read retrieves it, list shows names.",
        {
            "op": {"type": "string", "enum": ["list", "read", "write"]},
            "name": STRING,
            "text": STRING,
        },
        ("op",),
    ),
]
if __name__ == "__main__":
    serve(*sys.argv[1:], tools=TOOLS)
