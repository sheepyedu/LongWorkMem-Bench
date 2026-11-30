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
        "Ordered atomic operations using arrays of strings. Field: [transect,hull,count-as-string] surveys up to four stations by sailing the marked line; file returned observations with chart. [sound,hull,outlet], [move,hull,outlet], [coast,hull] follows one white pennant, [wait], [cast], [deploy|recover|land,hull,serial], [chart,origin,outlet,hull,destination,tide,...]. HULL skiff/tender; TIDE low/flood/high/ebb. Use site names as single strings. sound measures one outlet's navigable phases for that hull. Deploy at a certified outstation in the commissioned district. When routing, short batches plus look reveal new choices. Pilot: [trial,east|west]. Lab: [dispatch,batch,collar,hull,mouth,tide]. Successful bookings are final. A batch returns all committed receipts; it stops before invalid operations.",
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
