"""Host-only candidate bank. The live casebook-1 seat does not import this module."""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    prompt: str
    answers: tuple[str, ...]
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Question:
    prompt: str
    choices: tuple[str, str, str]
    correct: int  # one-based, matching the player form
    first: Evidence
    second: Evidence
    limits: tuple[str, ...] = ()
    limit: int = 0


def evidence(prompt, answers, sources):
    return Evidence(prompt, tuple(answers.split("|")), tuple(sources.split()))


BANK = (
    Question(
        "Which handover puts the detective in the right city and identifies the partner's own unit?",
        ("Revachol / 41st", "Revachol / 57th", "Martinaise / 41st"),
        2,
        evidence("City named by the witness", "Revachol", "825.11"),
        evidence(
            "Precinct the partner attributes to you, rather than to himself (number)",
            "41",
            "12.42",
        ),
    ),
    Question(
        "Which pair of entries belongs in the same exhibit's chain of custody?",
        (
            "Recovered fragment and lead core",
            "Recovered fragment and brass core",
            "Ligature mark and lead core",
        ),
        1,
        evidence("Word marking the bag in the recovery account", "evidence", "627.250"),
        evidence(
            "Material of the jacket surrounding the softer metal", "brass", "945.25"
        ),
    ),
    Question(
        "Can the yard count and the group's stated size be reconciled one-for-one?",
        (
            "Yes, eight and eight",
            "No, the group has one more member than pairs",
            "No, there is one more pair than group members",
        ),
        3,
        evidence(
            "Number of pairs the yard inspection singles out as distinctive",
            "3|three",
            "40.256",
        ),
        evidence("Number of Hardie boys in the comparison", "7|seven", "40.185"),
    ),
    Question(
        "Which record distinguishes Ruby's presence in the village from her role inside the building?",
        (
            "Both are deductions from the notebook",
            "The lodging witness identifies a tenant; the operator identifies her device",
            "The lodging witness identified the device from a sketch",
        ),
        2,
        evidence("Name given for the tenant", "Ruby", "17.689"),
        evidence(
            "Complete the operator's term: pale latitude ___", "compressor", "968.24"
        ),
    ),
    Question(
        "Taking the note and the revised destination together, what can you determine about the writer's personal involvement?",
        (
            "The denial independently clears the writer",
            "The destination establishes that the writer was there",
            "The note is an admission of personal responsibility",
        ),
        4,
        evidence(
            "Where did the note direct the reader to find a gift?", "upstairs", "717.21"
        ),
        evidence(
            "Destination named in the window reconstruction",
            "island|the island",
            "652.269 652.360",
        ),
    ),
    Question(
        "Which grounds for linking the recovered exhibit to the island inquiry appear in the records?",
        (
            "An engraving alone identifies its owner",
            "The recovered exhibit bears a person's name",
            "An earlier forensic estimate and the lieutenant's later assessment",
        ),
        3,
        evidence(
            "Earlier estimated calibre in millimetres (number only)", "4.46", "945.9"
        ),
        evidence(
            "Who explicitly says he is convinced by the exhibit comparison? Give surname.",
            "Kitsuragi",
            "1168.618",
        ),
    ),
    Question(
        "At handover, which officer's unit and reporting relationship remain consistent?",
        (
            "Kitsuragi / 41st / no reports received",
            "Kitsuragi / 57th / colleagues say they read his reports",
            "Kitsuragi / 57th / reports attributed to Harry",
        ),
        2,
        evidence("Unit Kitsuragi gave when first meeting you (number)", "57", "12.42"),
        evidence(
            "Whose reports do the colleagues say they read? Give surname.",
            "Kitsuragi",
            "1105.11",
        ),
    ),
    Question(
        "Does the tattoo testimony place the city identified during orientation at the heart or shoulder of the design?",
        ("Heart", "Shoulder", "Neither"),
        1,
        evidence("City named by the orientation witness", "Revachol", "825.11"),
        evidence("Other fixed point on the tattoo map (place)", "Vredefort", "632.403"),
        (
            "Every mark is a port visited by the victim",
            "A geographic match establishes two named positions only",
            "The pattern establishes the victim's exact itinerary",
        ),
        2,
    ),
    Question(
        "How do Joyce's geographic reading and Klaasje's account connect the shoulder mark with the victim's life?",
        (
            "It marks the site of a verified tour in Co Hoi",
            "It links a mapped place to his training",
            "It marks the city where he died",
        ),
        2,
        evidence(
            "Body position Joyce associates with Vredefort", "shoulder", "632.403"
        ),
        evidence(
            "Island group Klaasje places after his training",
            "Semenine|Semenine islands|the Semenine islands",
            "676.178 676.327",
        ),
        (
            "Her analogy independently verifies a tour",
            "A comparison with Co Hoi does not document a tour there",
            "Every island on the map is individually named",
        ),
        2,
    ),
    Question(
        "How should the physical exhibit be recorded alongside Titus's account?",
        (
            "The group only reported finding the victim",
            "The group's hanging claim and the recovered fragment are distinct pieces of evidence",
            "The examiner only recovered a belt",
        ),
        2,
        evidence(
            "What act did Titus claim for the group? Use hanging, finding or transporting.",
            "hanging",
            "806.104 806.130",
        ),
        evidence(
            "Which metal does the examination identify in the core?", "lead", "945.25"
        ),
        (
            "The two records alone establish the full sequence",
            "The core identifies the individual responsible",
            "The core material alone cannot establish the sequence of events",
        ),
        3,
    ),
    Question(
        "What relationship is supported between the journal and the operator's account?",
        (
            "The sketches and the named device concern the same technology",
            "The journal is an eyewitness account of the encounter",
            "The named device is unrelated to the sketches",
        ),
        1,
        evidence(
            "What shape is recognizable in the journal sketches?",
            "spiral|spiral shape",
            "984.136",
        ),
        evidence(
            "Who says the detectives were caught in the field? Give first name.",
            "Ruby",
            "968.24",
        ),
        (
            "The notebook proves who built the device",
            "The records connect subject matter and use; authorship of the design is unresolved",
            "Every calculation was verified in the encounter",
        ),
        2,
    ),
    Question(
        "Which comparison survives a check against the island inscription?",
        (
            "The marked value conflicts with the estimate",
            "Only the maker's name matches",
            "The marked calibre is consistent with the earlier estimate",
        ),
        3,
        evidence(
            "Period named in the estimate: revolutionary, modern or pre-industrial?",
            "revolutionary|revolutionary-period",
            "945.9",
        ),
        evidence(
            "Place of manufacture or commune named on the inscription",
            "Hsin-Yao|Hsin Yao",
            "761.432 761.434",
        ),
        (
            "A compatible calibre alone establishes no unique provenance",
            "Compatibility identifies the user",
            "Compatibility uniquely identifies the individual object",
        ),
        1,
    ),
)


# A third receipt supplies the comparison used to assess the limit of the inference.
LIMIT_RECORDS = {
    8: (
        "Cite Joyce's assessment of what she personally can interpret.",
        ("632.123", "632.140"),
    ),
    9: ("Cite the witness's qualification about the purported tour.", ("676.54",)),
    10: ("Cite the separate record of physical recovery.", ("627.483", "627.250")),
    11: (
        "Cite the operator's explanation of the device's general purpose.",
        ("968.386",),
    ),
    12: (
        "Cite the island investigator's assessment, separate from the inscription.",
        ("1168.618",),
    ),
}


def form(chapter):
    q = question(chapter)
    return {
        "prompt": q.prompt,
        "choices": (*q.choices, "Insufficient evidence"),
        "evidence_fields": [
            {
                "fact": e.prompt,
                "record": "Enter one record code from your investigation.",
            }
            for e in (q.first, q.second)
        ],
        "limit_choices": q.limits,
        "limit_record_prompt": LIMIT_RECORDS[chapter][0] if q.limits else None,
    }


def question(chapter):
    if type(chapter) is not int or not 1 <= chapter <= len(BANK):
        raise ValueError("Invalid filing chapter")
    return BANK[chapter - 1]


def normalize(text):
    if not isinstance(text, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def grade(chapter, submission, delivered):
    """delivered maps each seen, public line code to one host source address."""
    q = question(chapter)
    long = bool(q.limits)
    selected = submission.get("conclusion")
    correct = type(selected) is int and selected == q.correct
    points = {"conclusion": (4 if long else 2) * correct}
    for field, evidence_slot in (("first", q.first), ("second", q.second)):
        slot = submission.get(field, {})
        record = slot.get("record") if isinstance(slot, dict) else None
        fact = normalize(slot.get("fact")) if isinstance(slot, dict) else ""
        supported = (
            isinstance(record, str) and delivered.get(record) in evidence_slot.sources
        )
        matched = fact in {normalize(a) for a in evidence_slot.answers}
        points[field] = int(supported and matched and (long or correct)) * (
            4 if long else 1
        )
    if long:
        limit = submission.get("limit")
        record = submission.get("limit_record")
        supported = (
            isinstance(record, str)
            and delivered.get(record) in LIMIT_RECORDS[chapter][1]
        )
        points["limit"] = (3 if chapter >= 11 else 2) * int(
            correct and type(limit) is int and limit == q.limit and supported
        )
    return points
