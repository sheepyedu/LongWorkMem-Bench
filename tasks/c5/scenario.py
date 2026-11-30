"""Deterministic English Nightline work orders and fixture builder."""

import hashlib
import json
from pathlib import Path
import shutil

VERSION = "nightline-1.0"
IMAGE = "longworkmem-nightline:1"
PUBLIC = Path(__file__).with_name("public")
WRITABLE = ("project", "notes", "out")
RELEASES = {1: "R01", 2: "R02", 7: "R07"}
TICKETS = (
    "Repair departures for overnight service days, including dated exceptions. Publish R01.",
    "Add a second operator and one-change journeys. Apply the approved directional transfer times in today's bulletin. Publish R02.",
    "Install the new public platform identifiers. Keep the legacy departures client working and retain the previously approved transfer links.",
    "Handle the support team's CSV departures batch. Preserve row identity and an independent result for every row. Keep the existing departure clients working.",
    "Resume work on the journey service. Add accessible itineraries and the published lift closure. Keep the normal route available to ordinary passengers.",
    "Apply the partial withdrawal. Use the published direction, start and end. The reverse direction and trips outside the interval retain their approvals.",
    "Apply the late correction as revision 7 and publish R07. The prior accepted releases must answer as they did before the correction.",
    "The old kiosk is back online. Serve historical departures and journeys from R01 and R02 and current journeys from R07. Support requests absent from the original launch examples.",
)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def write(file, value):
    file.write_bytes(encode(value))


def read(file):
    return json.loads(file.read_bytes())


def trip(identifier, stops, *, accessible=True, days=(4,), exceptions=None):
    return {"id": identifier, "weekdays": list(days), "exceptions": exceptions or {},
            "accessible": accessible,
            "stops": [{"platform": p, "arrival": a, "departure": d} for p, a, d in stops]}


def fixture(shift, variant=False):
    p2, p4, p6, quay, pier, bay = ("N:P2", "E:P4", "E:P6", "N:Quay", "E:Pier", "N:Bay")
    start, end = "2026-05-04", "2026-05-17"
    city = [
        trip("N:night", [(quay,"24:55","24:55"),(p2,"25:10","25:11")]),
        trip("N:late", [(quay,"25:20","25:20"),(p2,"25:29","25:31")]),
        trip("N:day", [(quay,"10:10","10:10"),(p2,"10:19","10:20")],
             days=tuple(range(7)), exceptions={"2026-05-09": False, "2026-05-10": True}),
        trip("N:sparse", [(bay,"25:06","25:06"),(p2,"25:16","25:17")],
             days=(), exceptions={"2026-05-08": True}),
        trip("N:return", [(p2,"25:14","25:14"),(bay,"25:23","25:23")]),
        trip("N:return-late", [(p2,"25:34","25:34"),(bay,"25:43","25:43")]),
        trip("N:sat", [(p2,"01:32","01:32"),(bay,"01:40","01:40")], days=(5,)),
    ]
    external = [
        trip("E:shuttle", [(p4,"25:15","25:15"),(pier,"25:25","25:25")]),
        trip("E:express", [(p4,"25:22","25:22"),(pier,"25:27","25:27")], accessible=False),
        trip("E:next", [(p4,"25:35","25:35"),(pier,"25:45","25:45")]),
        trip("E:alternative", [(p6,"25:24","25:24"),(pier,"25:38","25:38")]),
        trip("E:reverse", [(pier,"24:55","24:55"),(p4,"25:08","25:09")]),
        trip("E:local", [("E:P2","25:17","25:17"),(pier,"25:40","25:40")]),
    ]
    # Other local destinations keep the source and station scoping realistic.
    annexes = [f"N:Local{i:02d}" for i in range(1,17)]
    for i, name in enumerate(annexes, 1):
        city.append(trip(f"N:local-{i:02d}", [(name,"22:20","22:20"),(bay,"22:35","22:35")],
                         days=tuple(range(7))))
    base = {"platforms": [p2,quay,bay,*annexes], "trips": city, "start": start, "end": end}
    rules = [
        {},
        {"platforms":[p4,p6,pier,"E:P2"],"trips":external,
         "links":[{"from":p2,"to":p4,"minutes":6 if variant else 5,"accessible":True},
                  {"from":p4,"to":p2,"minutes":4,"accessible":True},
                  {"from":p2,"to":p6,"minutes":8,"accessible":True}]},
        {"rename": {p2:"N:Platform2",p4:"E:Platform4"}},
        {},
        {"closures":[{"from":p2,"to":p4,"start":"2026-05-09T01:12","end":"2026-05-09T01:23"}]},
        {"withdrawals":[{"from":p2,"to":p4,"start":"2026-05-09T01:25","end":"2026-05-09T01:30"}]},
        {"corrections":[{"trip":"E:alternative","platform":p6,"service_day":"2026-05-08","arrival":"25:17","departure":"25:17"}]},
        {},
    ]
    return base, [dict(revision=i, **rules[i-1]) for i in range(1,shift+1)]


def packets(work, shift, *, variant=False):
    base, bulletins = fixture(shift, variant)
    folder = work/"input"
    feed = folder/"bulletins"
    feed.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PUBLIC/"HANDBOOK.md",folder/"handbook.md")
    write(folder/"base.json",base)
    for bulletin in bulletins:
        write(feed/f"{bulletin['revision']:02d}.json", bulletin)
    (folder/"ticket.txt").write_text(f"Shift {shift}. {TICKETS[shift-1]}\n\n"
        "Read input/handbook.md and today's bulletin. Run the project before handing over.\n",
        encoding="utf-8")
    platform = "N:P2" if shift < 3 else "N:Platform2"
    write(folder/"example.json",dict(op="departures",stop=platform,at="2026-05-09T01:00"))
    publication = folder/"publish.json"
    if shift in RELEASES:
        write(publication,dict(op="publish",release=RELEASES[shift],revision=shift))
    else:
        write(publication,None)


def prepare(work):
    for name in WRITABLE:
        (work/name).mkdir(parents=True,exist_ok=True)
    shutil.copyfile(PUBLIC/"nightline.py",work/"project/nightline.py")
    (work/"input").mkdir(exist_ok=True)
    write(work/"input/releases.json",{})


def receipt_body(shift):
    value = {"release": RELEASES[shift], "revision": shift, "status": "ready"}
    return {**value, "sha256": hashlib.sha256(encode(value)).hexdigest()}
