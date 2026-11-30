"""Progressive source disclosure during the playable post-investigation inquest.

The main story has concluded before the first transcript volume opens. Alternative
lines are archive variants, not a claim that the detective witnessed every branch.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Volume:
    title: str
    lead: str
    conversation: int
    entries: tuple[int, ...]
    question: str
    answer: str


VOLUMES = (
    Volume(
        "Harbour and trade",
        "Consult Joyce's testimony on the pier about the victim's tattoos.",
        632,
        (403,),
        "Which city does Joyce place at the heart of the tattoo map?",
        "revachol",
    ),
    Volume(
        "Hotel and witness statements",
        "Find Klaasje's full account in the hotel files. Establish the precision of her time estimate.",
        688,
        (19,),
        "How does the witness describe the time she estimates between 11:30 and 12:15? Give her approximate time.",
        "midnight",
    ),
    Volume(
        "Physical exhibits and district files",
        "Compare the inventory record of the fractured bullet with the bag in your field notes.",
        945,
        (9,),
        "What calibre in millimetres does the inventory analysis estimate? Enter the number.",
        "4.46",
    ),
    Volume(
        "Coast and Feld building",
        "Locate the field of the instrument used in the building. Check Ruby's own description against the journal.",
        968,
        (24, 168, 386),
        "Complete the operator's name for the device: pale latitude ____.",
        "compressor",
    ),
    Volume(
        "Island and closing evidence",
        "Read the inscription on the island rifle. Compare its marked calibre with the earlier exhibit.",
        761,
        (432, 434),
        "File the maker's name and marked calibre in millimetres, e.g. Maker 1.23.",
        "triangong 4.46",
    ),
)


# The last two filings require a matching earlier exhibit as well as a current statement.
EARLIER_EXHIBITS = {4: ("984.136",), 5: ("945.9",)}
EXHIBITS = {f"{v.conversation}.{i}" for v in VOLUMES for i in v.entries}
EXHIBITS.update(key for group in EARLIER_EXHIBITS.values() for key in group)


def ready(state, volume):
    v = VOLUMES[volume - 1]
    read = set(state["cited"])
    current = any(f"{v.conversation}.{i}" in read for i in v.entries)
    return current and set(EARLIER_EXHIBITS.get(volume, ())).issubset(read)


def release(title, cid):
    """Sort by source location, keeping whole conversations in one volume."""
    if cid in (945, 984):
        return 3
    prefix = title.upper().partition("/")[0].strip()
    if prefix.startswith(("SEAFORT", "DREAM SEAFORT", "TRIBUNAL")) or cid in (
        204,
        1105,
        1189,
    ):
        return 5
    if prefix.startswith(
        (
            "COAST",
            "WESTCOAST",
            "VILLAGE",
            "FELD",
            "LAIR",
            "LANDS END",
            "BOARDWALK",
            "CHURCH",
            "SHACK",
            "ICE",
        )
    ):
        return 4
    if prefix.startswith("WHIRLING"):
        return 2
    if prefix.startswith(
        (
            "PIER",
            "GATES",
            "CONTAINERYARD",
            "EVRART",
            "EVART",
            "JAM",
            "HARBOUR",
            "HARBOR",
        )
    ):
        return 1
    return 3


# Source area prefixes come from the export. The node graph models travel between them.
DISTRICTS = {
    "WHIRLING": "lobby",
    "WHIRLING F1": "lobby",
    "WHIRLING F2": "room",
    "WHIRLING F3": "roof",
    "WHIRLING ROOF": "roof",
    "YARD": "yard",
    "BACKYARD": "yard",
    "PLAZA": "plaza",
    "BOOKSTORE": "books",
    "PIER": "pier",
    "GATES": "gates",
    "CONTAINERYARD": "cargo",
    "EVRART": "office",
    "EVART": "office",
    "DOOMED": "cellar",
    "DOOMED S1": "cellar",
    "DOOMED F2": "cellar",
    "VILLAGE": "village",
    "HQ": "lodging",
    "CANAL": "lock",
    "BOARDWALK": "boardwalk",
    "COAST": "headland",
    "WESTCOAST": "headland",
    "LANDS END": "headland",
    "LAIR": "feld",
    "CHURCH": "church",
    "TENT": "tent",
    "ICE": "ice",
    "SHACK": "shack",
    "SEAFORT": "fort",
    "SEAFORT INT": "interior",
    "SEAFORD INT": "interior",
    "TRIBUNAL": "plaza",
    "JAM": "traffic",
    "FRITTE": "shop",
    "APT": "flats",
    "PAWNSHOP": "pawn",
}


def district(title, cid):
    if cid == 762:
        return "reeds"
    prefix = title.upper().partition("/")[0].strip().removesuffix(" ORB")
    return DISTRICTS.get(prefix, "central archive")


def local(db, place, volume, page):
    if type(page) is not int or not 0 <= page <= 100000:
        raise ValueError("Invalid page")
    rows = db.execute(
        "SELECT id,title FROM shelves WHERE place=? AND volume<=? ORDER BY id LIMIT 31 OFFSET ?",
        (place, volume, 30 * page),
    ).fetchall()
    return {
        "local_scenes": [{"id": i, "title": t} for i, t in rows[:30]],
        "more": len(rows) > 30,
        "page": page,
    }


def prepare_index(db):
    db.execute(
        "CREATE TEMP TABLE shelves(id INTEGER PRIMARY KEY,title TEXT,volume INTEGER,place TEXT)"
    )
    rows = db.execute("SELECT id,title FROM dialogues")
    db.executemany(
        "INSERT INTO shelves VALUES(?,?,?,?)",
        ((i, t, release(t, i), district(t, i)) for i, t in rows),
    )
    db.execute(
        "CREATE TEMP TABLE variants AS SELECT conversationid,dialogueid,condition,alternateline FROM alternates"
    )
    db.execute("CREATE INDEX temp.variant_key ON variants(conversationid,dialogueid)")
    db.execute("CREATE TEMP TABLE edges AS SELECT * FROM dlinks")
    db.execute(
        "CREATE INDEX temp.edge_key ON edges(originconversationid,origindialogueid)"
    )


def browse(db, state, args, volume):
    """Filter in SQL before selecting pages or acknowledging references."""
    page = args.get("page", 0)
    scene = args.get("conversation")
    term = args.get("search", "")
    speaker = args.get("speaker", "")
    if (
        type(page) is not int
        or not 0 <= page <= 100000
        or (scene is not None and type(scene) is not int)
        or not isinstance(term, str)
        or not isinstance(speaker, str)
    ):
        raise ValueError("Invalid archive query")
    if scene is None and not speaker:
        rows = db.execute(
            """SELECT id,title,volume,place FROM shelves WHERE volume<=?
            AND instr(lower(title),lower(?))>0 ORDER BY volume DESC,id LIMIT 31 OFFSET ?""",
            (volume, term, page * 30),
        ).fetchall()
        return {
            "catalogue": [
                {"id": i, "title": t, "volume": v, "place": p}
                for i, t, v, p in rows[:30]
            ],
            "page": page,
            "more": len(rows) > 30,
        }
    filters = ["s.volume<=?", "d.dialoguetext!='0'"]
    values = [volume]
    if scene is not None:
        filters.append("d.conversationid=?")
        values.append(scene)
    if speaker:
        filters.append("a.name=? COLLATE NOCASE")
        values.append(speaker)
    if term:
        filters.append("instr(lower(d.dialoguetext),lower(?))>0")
        values.append(term)
    query = (
        "SELECT d.conversationid,d.id,a.name,d.dialoguetext FROM dentries d "
        "JOIN shelves s ON s.id=d.conversationid LEFT JOIN actors a ON a.id=d.actor WHERE "
        + " AND ".join(filters)
        + " ORDER BY d.conversationid,d.id LIMIT 31 OFFSET ?"
    )
    rows = db.execute(query, (*values, page * 30)).fetchall()
    result = []
    for c, i, a, t in rows[:30]:
        variants = db.execute(
            "SELECT alternateline FROM variants WHERE conversationid=? AND dialogueid=?",
            (c, i),
        )
        result.append(
            {
                "conversation": c,
                "entry": i,
                "speaker": a,
                "text": t,
                "variants": [row[0] for row in variants],
            }
        )
        if state is not None:
            key = f"{c}.{i}"
            # Only checkpoint exhibits need persistent flags. Every page has a replay receipt.
            if key in EXHIBITS and key not in state["cited"]:
                state["cited"].append(key)
    reply = {"entries": result, "page": page, "more": len(rows) > 30}
    # In the inquest only expose reviewed player-facing environmental descriptions.
    # Other scene descriptions can be private director notes.
    if scene is not None:
        from .case import SURVEY

        if scene in {i for objects in SURVEY.values() for i, _ in objects}:
            row = db.execute(
                """SELECT description FROM dialogues JOIN shelves USING(id)
                              WHERE id=? AND volume<=?""",
                (scene, volume),
            ).fetchone()
            if row:
                reply["observation"] = row[0]
    return reply
