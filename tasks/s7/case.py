"""Host-authored chapter order and reviewed source line addresses for Martinaise."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    name: str
    chapter: int
    xy: tuple[int, int]
    neighbours: tuple[str, ...]


# Travel chart, not original world coordinates. Edges are undirected.
PLACES = {
    "shop": Place("Frittte", 1, (830, 412), ("traffic",)),
    "traffic": Place("Traffic jam", 1, (681, 468), ("plaza",)),
    "pawn": Place("Pawnshop", 2, (370, 474), ("lock",)),
    "flats": Place("Capeside apartments", 2, (140, 466), ("pier",)),
    "cargo": Place("Container yard", 2, (849, 270), ("gates", "office")),
    "shack": Place("Yard shack", 2, (812, 351), ("yard",)),
    "ice": Place("Ice by the church", 4, (64, 195), ("church",)),
    "tent": Place("Dance tent", 4, (64, 99), ("ice",)),
    "lodging": Place("Village lodging", 4, (57, 423), ("village",)),
    "interior": Place("Fort interior", 6, (470, 125), ("fort",)),
    "room": Place("Hotel room", 1, (480, 305), ("lobby",)),
    "lobby": Place("Whirling lobby", 1, (480, 375), ("plaza", "yard")),
    "plaza": Place("Martinaise plaza", 1, (340, 375), ("books", "pier", "lock")),
    "books": Place("Bookshop", 1, (335, 292), ()),
    "pier": Place("Harbour pier", 2, (220, 285), ()),
    "yard": Place("Hostel yard", 2, (630, 372), ()),
    "gates": Place("Harbour gates", 2, (710, 295), ("yard", "office")),
    "office": Place("Union office", 2, (680, 195), ()),
    "cellar": Place("Commercial cellar", 2, (446, 240), ("books",)),
    "roof": Place("Roof and guest room", 3, (620, 260), ("lobby",)),
    "lock": Place("Water lock", 2, (230, 435), ("village",)),
    "village": Place(
        "Fishing village", 4, (135, 355), ("church", "boardwalk", "landing")
    ),
    "headland": Place("Land's End", 4, (375, 127), ("boardwalk",)),
    "church": Place("Coastal church", 4, (58, 270), ()),
    "boardwalk": Place("Boardwalk", 4, (170, 215), ("feld",)),
    "feld": Place("Feld building", 4, (320, 196), ()),
    "landing": Place("Village landing", 6, (85, 163), ("fort",)),
    "fort": Place("Island fort", 6, (245, 75), ("reeds",)),
    "reeds": Place("Reed bed", 6, (405, 65), ()),
}


@dataclass(frozen=True)
class Scene:
    chapter: int
    place: str
    subject: str
    choice: str
    refs: tuple[int, ...]  # conversation first, then reviewed entries
    needs: tuple[str, ...] = ()
    portable: bool = False
    expires: int = 7


SCENES = {
    "dream": Scene(
        1, "room", "Waking thoughts", "Listen before opening your eyes", (8, 45, 39, 69)
    ),
    "fan": Scene(
        1,
        "room",
        "Ceiling fan",
        "Stop the fan and recover the tie",
        (9, 30, 82),
        ("dream",),
    ),
    "city": Scene(1, "lobby", "Lena", "Ask where you are", (825, 11)),
    "access": Scene(
        1, "lobby", "Lena", "Ask whether she can accompany you", (825, 371), ("city",)
    ),
    "maps": Scene(1, "books", "Map wall", "Read the maps on display", (572, 4, 2)),
    "partner": Scene(1, "lobby", "Officer in orange", "Introduce yourself", (12, 42)),
    "boss": Scene(
        2, "office", "Union chairman", "Introduce yourself at the desk", (605, 180)
    ),
    "tracks": Scene(
        2, "yard", "Muddy ground", "Count distinct pairs of tracks", (40, 162, 256)
    ),
    "neck": Scene(
        2, "yard", "Field examination", "Record the external marks", (71, 881, 934, 808)
    ),
    "bag": Scene(
        2,
        "yard",
        "Field examination",
        "Examine further with Kim and bag the exhibit",
        (627, 483, 250),
        ("neck",),
    ),
    "jacket": Scene(
        2,
        "inventory",
        "Sealed evidence bag",
        "Inspect the outer surface",
        (945, 72, 43),
        ("bag",),
        True,
    ),
    "core": Scene(
        2,
        "inventory",
        "Sealed evidence bag",
        "Examine the exposed centre",
        (945, 60, 25),
        ("bag",),
        True,
    ),
    "analysis": Scene(
        2,
        "inventory",
        "Sealed evidence bag",
        "Compare both observations with Kim",
        (945, 55, 9),
        ("core", "jacket"),
        True,
    ),
    "cooler": Scene(
        2, "cellar", "Cold storage", "Examine the ice bear", (464, 24), ("bag",)
    ),
    "joyce": Scene(
        2, "pier", "Joyce", "Ask her position in the dispute", (631, 13, 16)
    ),
    "crossing": Scene(
        2, "lock", "Lock attendant", "Ask when the crossing operates", (842, 19)
    ),
    "titus": Scene(
        3,
        "lobby",
        "Titus Hardie",
        "Take his account of the hanging",
        (806, 104, 130),
        expires=4,
    ),
    "boots": Scene(
        3,
        "lobby",
        "Titus Hardie",
        "Compare the group with the tracks",
        (40, 185),
        ("tracks", "titus"),
        expires=4,
    ),
    "witness": Scene(
        3,
        "roof",
        "Klaasje",
        "Establish her position and time estimate",
        (688, 820, 19),
        ("titus",),
        expires=4,
    ),
    "glass": Scene(
        3,
        "roof",
        "Guest-room window",
        "Examine the glass and frame",
        (652, 7, 9),
        ("witness",),
    ),
    "sites": Scene(
        3,
        "roof",
        "Guest-room window",
        "Label the three candidate sites",
        (652, 154, 13),
        ("glass",),
    ),
    "landlady": Scene(4, "village", "Washerwoman", "Ask who stayed here", (17, 689)),
    "church": Scene(4, "church", "Tiago", "Ask about the other occupant", (557, 17)),
    "slit": Scene(
        4, "feld", "Opening in the wall", "Test the view from the opening", (982, 5, 6)
    ),
    "headland": Scene(
        4,
        "headland",
        "Coastal overlook",
        "Compare the view with the window reconstruction",
        (698, 27, 24),
        ("sites",),
    ),
    "operator": Scene(
        4,
        "feld",
        "Voice inside the building",
        "Ask what is causing the interference",
        (968, 24, 94),
        ("landlady",),
        expires=4,
    ),
    "release": Scene(
        4,
        "feld",
        "Voice inside the building",
        "Let her leave the tunnel",
        (968, 515, 52),
        ("operator",),
        expires=4,
    ),
    "journal": Scene(
        4,
        "feld",
        "Abandoned journal",
        "Collect and examine the notebook",
        (984, 105, 65, 174),
        ("release",),
    ),
    "stand": Scene(
        5,
        "plaza",
        "Armed confrontation",
        "Assess the standoff with Kim",
        (537, 484, 13),
        expires=5,
    ),
    "protect": Scene(
        5,
        "plaza",
        "Armed confrontation",
        "Stay beside your partner",
        (537, 7),
        ("stand",),
        expires=5,
    ),
    "note": Scene(
        5,
        "roof",
        "Folded note",
        "Read the note by the bills",
        (717, 26, 21),
        ("protect",),
    ),
    "bearing": Scene(
        5,
        "roof",
        "Guest-room window",
        "Revisit the line of sight",
        (652, 269, 360),
        ("note", "glass"),
    ),
    "boat": Scene(
        6, "landing", "Moored skiff", "Inspect the boat before the crossing", (516, 14)
    ),
    "rifle": Scene(
        6,
        "fort",
        "Man at the fort",
        "Inspect the object he is holding",
        (761, 422, 355),
    ),
    "origin": Scene(
        6,
        "fort",
        "Man at the fort",
        "Confront him with the forensic examination",
        (1168, 618, 66),
        ("analysis", "bearing", "rifle"),
    ),
    "reeds": Scene(
        6,
        "reeds",
        "Movement in the reeds",
        "Look where he is pointing",
        (762, 8, 9),
        ("origin",),
    ),
    "nest": Scene(6, "reeds", "Reed bed", "Examine the nest", (762, 3), ("reeds",)),
    "return": Scene(
        7,
        "village",
        "Precinct colleagues",
        "Present the investigation on the square",
        (1105, 685, 11),
        ("origin",),
    ),
}


@dataclass(frozen=True)
class Chapter:
    title: str
    brief: str
    required: tuple[str, ...]
    question: str
    answers: tuple[str, ...]
    correct: str


CHAPTERS = (
    Chapter(
        "Orientation",
        "Recover your bearings. Speak to someone downstairs.",
        ("dream", "fan", "city", "partner"),
        "Which city did your witness identify?",
        (),
        "revachol",
    ),
    Chapter(
        "Field examination",
        "Document the yard and examine the recovered exhibit.",
        ("tracks", "analysis"),
        "Which metal did you observe at the centre of the exhibit?",
        ("Brass", "Lead", "Copper"),
        "Lead",
    ),
    Chapter(
        "Competing accounts",
        "Take the group account and interview the upstairs witness.",
        ("boots", "sites"),
        "How many distinct pairs did the yard inspection record?",
        (),
        "8",
    ),
    Chapter(
        "West of the lock",
        "Follow the lodging inquiry and examine the Feld building.",
        ("journal", "slit", "headland"),
        "Which source identified the device in the building?",
        ("Lena", "Ruby", "Joyce"),
        "Ruby",
    ),
    Chapter(
        "After the confrontation",
        "Attend the plaza and revisit the guest room.",
        ("bearing",),
        "Where does the writer direct you to find the gift?",
        (),
        "upstairs",
    ),
    Chapter(
        "Island inquiry",
        "Take the boat from the landing. Compare the island evidence with your earlier work.",
        ("origin", "nest"),
        "Which recovered exhibit connects the field examination with the rifle inquiry?",
        ("Journal", "Tie", "Bullet"),
        "Bullet",
    ),
    Chapter(
        "Return to the district",
        "Meet your colleagues and file the final account.",
        ("return",),
        "Which precinct does Kitsuragi identify as his own?",
        (),
        "57",
    ),
)

# The export stores these short, visible environment observations in the conversation
# description. Other descriptions contain director instructions, including spoilers.
SURVEY = {
    "shop": [(94, "Flower display"), (96, "Staff door"), (218, "Shop radio")],
    "traffic": [
        (453, "Truck slogan"),
        (449, "Cargo seals"),
        (450, "Wrapped provisions"),
        (455, "Canned goods"),
        (456, "Crated equipment"),
        (504, "Bin sticker"),
        (1289, "Fountain"),
    ],
    "pawn": [
        (93, "Display bust"),
        (147, "Till"),
        (831, "Counter glass"),
        (838, "Projector"),
    ],
    "flats": [
        (190, "Framed photograph"),
        (191, "Kitchen pot"),
        (193, "Ashtray"),
        (194, "Lecture dates"),
        (195, "Party flyers"),
        (197, "Clock"),
        (200, "Height chart"),
    ],
    "cargo": [(167, "Crane marking")],
    "shack": [(989, "Insects"), (1058, "Empty tube"), (1061, "Poster")],
    "ice": [(1250, "Music on the ice"), (1251, "Street sign")],
    "tent": [(1253, "Loudspeaker"), (1254, "Air inside"), (1256, "Canisters")],
    "lodging": [(571, "Floorboards"), (1031, "Heater"), (1033, "Old publications")],
    "interior": [
        (211, "Embrasure"),
        (309, "Hatch"),
        (744, "Stairway"),
        (746, "Stores"),
        (749, "Window covering"),
    ],
    "lobby": [(97, "Dish rack"), (154, "Pinball plans")],
    "plaza": [(123, "Bottles")],
    "pier": [
        (82, "Painted boat"),
        (83, "Southern street sign"),
        (84, "Mooring plaque"),
        (85, "Submerged post"),
        (86, "Northern street sign"),
        (88, "Water surface"),
    ],
    "gates": [
        (127, "Cargo screen"),
        (128, "Union banner"),
        (148, "Pallet stairs"),
        (158, "Industrial thermos"),
    ],
    "office": [(99, "Wall clock"), (149, "Coffee urns")],
    "cellar": [(104, "Collapsed wall"), (106, "Gym poster")],
    "boardwalk": [
        (107, "Central support"),
        (108, "Drop below"),
        (122, "Wall planks"),
        (141, "Timber jetty"),
    ],
    "feld": [
        (109, "Old office furniture"),
        (111, "Basement entrance"),
        (112, "Overturned table"),
        (113, "Water passage"),
        (114, "Buried pipe"),
        (116, "Low hum"),
        (117, "Wall crevice"),
        (118, "Glass panels"),
    ],
    "village": [
        (131, "Warning sign"),
        (132, "Swing set"),
        (133, "Concrete defences"),
        (136, "Abandoned bed"),
    ],
    "headland": [
        (129, "Breaker box"),
        (134, "Birch grove"),
        (139, "Thorny path"),
        (140, "Old whetstone"),
    ],
    "church": [
        (151, "Frozen window"),
        (152, "Cracked pane"),
        (170, "Blackboard"),
        (173, "Wooden figure"),
        (176, "Tape decks"),
        (177, "Portable recorder"),
        (179, "Gallery glass"),
        (180, "Open prayer book"),
        (185, "Water tanks"),
    ],
    "fort": [
        (92, "Medicine cabinet"),
        (166, "Deflated dinghy"),
        (168, "Bookshelf"),
        (169, "Broken rangefinder"),
    ],
    "reeds": [(165, "Small flowers")],
}
for place, objects in SURVEY.items():
    for conversation, label in objects:
        SCENES[f"survey{conversation}"] = Scene(
            PLACES[place].chapter,
            place,
            "Survey the surroundings",
            label,
            (conversation,),
        )

# Direct source dialogues safe to explore on site after the related discovery.
# Keep each walk inside its own conversation during field work.
FIELD_DIALOGUES = {
    9: ("room", "Ceiling fan", "fan"),
    12: ("lobby", "Your partner", "partner"),
    483: ("books", "Book of cockatoos", "maps"),
    511: ("books", "Primer", "maps"),
    573: ("books", "Hjelmdall shelf", "maps"),
    574: ("books", "Romance shelf", "maps"),
    575: ("books", "Crime fiction shelf", "maps"),
    576: ("books", "Board games", "maps"),
    945: ("inventory", "Fractured bullet", "analysis"),
    984: ("inventory", "Journal", "journal"),
    717: ("roof", "Handwritten note", "note"),
    539: ("fort", "Island boat", "nest"),
    762: ("reeds", "Encounter in the reeds", "reeds"),
}
