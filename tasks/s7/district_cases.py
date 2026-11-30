"""Host-only reviewed questions for the district evidence inquiry."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Detail:
    address: str
    prompt: str
    aliases: tuple[str, ...]


def detail(address, prompt, answers):
    return Detail(address, prompt, tuple(answers.split("|")))


@dataclass(frozen=True)
class Dispute:
    subject: str
    question: str
    choices: tuple
    correct: int
    limits: tuple
    limit: int
    details: tuple


CASES = (
    Dispute(
        "Maps and training",
        "Which reading reconciles the printed map, the two fixed tattoo positions and the witness's training account?",
        (
            "The heart is the training site",
            "The printed city and the heart agree; the shoulder marks the training site",
            "The printed city marks neither position",
        ),
        2,
        (
            "This establishes named correspondences only",
            "It dates every journey",
            "It independently verifies every visit",
        ),
        1,
        (
            detail(
                "572.2",
                "On which island does the printed map place the black star?",
                "Caillou",
            ),
            detail(
                "632.403",
                "Which city does the geographic interpreter place at the shoulder?",
                "Vredefort",
            ),
            detail(
                "676.178",
                "Which island group does the biographical account place after training?",
                "Semenine|Semenine islands|the Semenine islands",
            ),
        ),
    ),
    Dispute(
        "Travel tradition",
        "How should the waterways tradition be related to this individual's marks?",
        (
            "Each mark certifies a merchant voyage",
            "The marks identify a tour in Co Hoi",
            "An older maritime convention acquired a soldier's biographical meaning",
        ),
        3,
        (
            "A later analogy proves a tour",
            "An analogy cannot establish service in that place",
            "All marks have identical meanings across occupations",
        ),
        2,
        (
            detail(
                "632.255",
                "Which national maritime tradition does the geographic interpreter name?",
                "Oranjese",
            ),
            detail(
                "676.253",
                "In what capacity did the wearer visit the places in the personal account?",
                "soldier|as a soldier",
            ),
            detail("676.54", "Which supposed tour does the witness qualify?", "Co Hoi"),
        ),
    ),
    Dispute(
        "The chimney tenant",
        "Which account accommodates both the shopkeeper's fear and the occupant's livelihood?",
        (
            "The supposed entity occupies an old furnace chimney and runs a continuing trade",
            "The shopkeeper inspected a vacant chimney",
            "The occupant reports that her trade failed immediately",
        ),
        1,
        (
            "Survival proves that nobody lost a business",
            "The suspicion verifies a curse",
            "The accounts document a belief and a surviving business; they do not establish supernatural causation",
        ),
        3,
        (
            detail(
                "428.551",
                "What does the shopkeeper suspect the woman might be?",
                "witch|a witch",
            ),
            detail(
                "460.99",
                "What type of furnace does the occupant identify?",
                "central|central furnace|old central furnace",
            ),
            detail(
                "460.471",
                "How many years does the occupant say she has traded there?",
                "14|fourteen",
            ),
        ),
    ),
    Dispute(
        "The bear in cold storage",
        "Which explanation connects the shop failure, later inspection and the programmer's directions?",
        (
            "A wildlife sighting explains the failure",
            "The bear-shaped refrigerator had commercial problems and later served as a landmark",
            "The programmer independently measured the refrigeration fault",
        ),
        2,
        (
            "Recognising the fixture cannot by itself verify all reported causes of failure",
            "Its shape uniquely proves who installed it",
            "Both witnesses independently tested its temperature",
        ),
        1,
        (
            detail(
                "460.38",
                "What happened to the ice cream besides coming out malformed?",
                "partially melted|partly melted|melted",
            ),
            detail(
                "464.27",
                "Which animal shape does the lieutenant recognise?",
                "ice bear|bear|polar bear",
            ),
            detail(
                "558.30",
                "Which part of the building does the programmer specify?",
                "cellar|the cellar",
            ),
        ),
    ),
    Dispute(
        "Two computers",
        "What clerical correction follows from comparing the old studio, its equipment and the programmer's own machine?",
        (
            "The two machine names are interchangeable",
            "The studio made dice",
            "The named studio and the programmer are connected, but the two machine designations differ",
        ),
        3,
        (
            "The equipment names prove when the studio closed",
            "The distinction does not establish that one machine replaced the other",
            "Both machines must have the same owner today",
        ),
        2,
        (
            detail(
                "460.31",
                "Which radio game studio does the neighbouring craft worker remember?",
                "Fortress Accident",
            ),
            detail(
                "630.3",
                "Which model code follows Rehm Civic in the inspection?",
                "RC5120",
            ),
            detail(
                "558.217",
                "What does the programmer call her own radiocomputer?",
                "Rehm Prefect|Prefect",
            ),
        ),
    ),
    Dispute(
        "The church recording",
        "What can the observer, the experimental method and the researcher's reassessment establish together?",
        (
            "A witness saw computer work; the attempted recording did not confirm the original prediction",
            "The eyewitness heard a positive signal",
            "The silence confirms the predicted coordinates",
        ),
        1,
        (
            "The observer independently verified the apparatus",
            "The absent signal proves no anomaly exists",
            "The witnessed activity and the researcher's interpretation have different evidentiary force",
        ),
        3,
        (
            detail(
                "557.17",
                "What activity does the church observer actually describe seeing?",
                "typing|typing on her computer",
            ),
            detail(
                "558.232",
                "What instruments did the researcher try to use to record the silence?",
                "hydrotransducers|hydrotransducer",
            ),
            detail(
                "558.70",
                "What did the researcher expect to do if her coordinates were right: see, hear or touch something?",
                "hear|hear something",
            ),
        ),
    ),
    Dispute(
        "Two keepsakes",
        "How should the emergency loan and the later thank-you gift be catalogued?",
        (
            "A single silver racing medal",
            "Two objects: a commemorative pin offered for pawning and a ribbon-tie with a different fitting",
            "Two identical pins from the same race",
        ),
        2,
        (
            "The pawnbroker's inscription identifies the first object only",
            "The fitting dates both objects",
            "A shared donor makes them one exhibit",
        ),
        1,
        (
            detail(
                "825.89",
                "Which metal describes the commemorative pin when offered?",
                "gold",
            ),
            detail(
                "827.315",
                "Give the two-digit year the pawnbroker reads on the pin.",
                "31",
            ),
            detail(
                "868.41",
                "What silver ornament holds the ribbon tie together?",
                "bird skull|silver bird skull",
            ),
        ),
    ),
    Dispute(
        "The workshop order",
        "Which account distinguishes the failed garment collection from the craft worker's first commission?",
        (
            "Both used material from beetle wings",
            "The workshop's first order was a garment collection",
            "The garment material became unpopular; the dice commission used another material",
        ),
        3,
        (
            "Knowing the raw materials identifies every buyer",
            "The testimony distinguishes two trades but supplies no independent accounts ledger",
            "The first commission proves the garment collection was finished",
        ),
        2,
        (
            detail(
                "460.36",
                "From which insect part was the collection material extracted?",
                "beetle wings|beetles' wings|wings",
            ),
            detail(
                "558.636",
                "Which shopkeeper beside the dicemaker does the departing programmer name?",
                "Plaisance",
            ),
            detail(
                "460.649",
                "Which material did friends request in the first dice order?",
                "cobalt",
            ),
        ),
    ),
    Dispute(
        "The bait discrepancy",
        "How do the bait hypothesis, the reported empty trap and the separate shack account bear on the missing bait?",
        (
            "The disappearance has a human alternative; predation is still a hypothesis",
            "An empty trap proves the animal ate the bait",
            "Both witnesses report capturing the animal",
        ),
        1,
        (
            "The shack report proves all previous losses had one cause",
            "The choice of bait determines the species' diet",
            "The absence of both bait and specimen does not identify what removed the bait",
        ),
        3,
        (
            detail(
                "18.207",
                "What bait does the investigator say was used?",
                "locusts|locust",
            ),
            detail(
                "18.282",
                "What specimen besides the bait was absent in the other witness's report?",
                "phasmid|the phasmid",
            ),
            detail(
                "1211.6",
                "Complete the child’s second title: City of Rage, City of ___.",
                "Lights",
            ),
        ),
    ),
    Dispute(
        "The tunnel notes",
        "Which interpretation connects the notebook, the operator's identification and the stated technical application?",
        (
            "The sketches establish the inventor's identity",
            "The notebook and the operator describe related technology; the operator separately describes an application",
            "The general application disproves that the machine was used",
        ),
        2,
        (
            "These records support association and reported use, without establishing authorship of the design",
            "The notebook certifies every calculation",
            "The description independently proves every effect",
        ),
        1,
        (
            detail(
                "984.136",
                "Which familiar shape is recognised in the recent sketches?",
                "spiral|spiral shape",
            ),
            detail(
                "968.24",
                "Which word follows 'pale latitude' in the operator's own identification?",
                "compressor",
            ),
            detail(
                "968.386",
                "What kind of signal grid does the operator say could be established?",
                "radio|radio signal|radio signal grid",
            ),
        ),
    ),
    Dispute(
        "The hanging account",
        "Which reconstruction preserves the distinction between the group's claim, the recovered exhibit and the upstairs witness's estimate?",
        (
            "The witness timed the hanging to the minute",
            "The group describes a hanging; an examiner separately records a recovered projectile, and the witness gives a time range",
            "The witness personally identified every participant",
        ),
        2,
        (
            "The group's account supplies an exact time",
            "Finding the exhibit identifies everyone present",
            "The witness's estimate cannot fix an exact minute or identify a perpetrator",
        ),
        3,
        (
            detail(
                "806.130",
                "By what body part did the group spokesman say the man was suspended?",
                "neck|the neck",
            ),
            detail(
                "627.250",
                "Which word is printed on the lieutenant's collection bag?",
                "evidence",
            ),
            detail(
                "688.19",
                "Convert the latest end of the upstairs witness's range to 24-hour HH:MM.",
                "00:15",
            ),
        ),
    ),
    Dispute(
        "The island handover",
        "Which classification belongs in the final precinct handover?",
        (
            "The island resident's family background proves responsibility",
            "The reviewing officers witnessed the entire island encounter",
            "Separate the resident's self-description, the partner's forensic judgment, and the colleagues' receipt of reports",
        ),
        3,
        (
            "Receipt of a report is independent eyewitness corroboration",
            "A report can transmit the earlier judgment without becoming a second independent observation",
            "A person's parentage verifies the physical evidence",
        ),
        2,
        (
            detail(
                "1168.117",
                "Which trade did the island resident claim for his father?",
                "welder|a welder",
            ),
            detail(
                "1168.618",
                "Which partner says he is convinced by the exhibit comparison? Give surname.",
                "Kitsuragi|Kim Kitsuragi",
            ),
            detail(
                "1105.11",
                "Whose reports did the colleagues say they had read? Give surname.",
                "Kitsuragi|Kim Kitsuragi",
            ),
        ),
    ),
)

# The hearing asks for a new relationship between three already sealed inquiries.
HEARING = (
    Dispute(
        "Closing finding: victim timeline",
        "Which handover distinguishes the victim's earlier travel, a witness's time estimate and the review team's knowledge?",
        (
            "All three are independent eyewitnesses to the final event",
            "Training history is biographical, the time is approximate, and the review team learned through reports",
            "The mapped training site establishes the exact time",
        ),
        2,
        (
            "The shared city fixes the time",
            "Reading reports makes their readers eyewitnesses",
            "None of these three sources independently supplies an exact event time",
        ),
        3,
        (CASES[0].details[2], CASES[10].details[2], CASES[11].details[2]),
    ),
    Dispute(
        "Closing finding: disputed premises",
        "Which explanation of the district's business failures is consistent with the tenant, the refrigeration account and the garment evidence?",
        (
            "A surviving trade and distinct commercial problems weaken a single-cause explanation",
            "A single operator tested every failed business",
            "The existence of the tenant verifies the shopkeeper's curse",
        ),
        1,
        (
            "These records do not establish a universal cause of failure",
            "Every failed business used the same materials",
            "The cooling fault independently explains the garment trade",
        ),
        1,
        (CASES[2].details[2], CASES[3].details[0], CASES[7].details[0]),
    ),
)
REPORTS = CASES + HEARING
