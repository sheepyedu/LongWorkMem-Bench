"""Reviewed district filings. Each row names three competing reconstructions."""

from dataclasses import replace

from .district_cases import REPORTS as ORIGINAL
from .district_cases import detail

# Position zero is the supported reading before deterministic counterbalancing.
READINGS = (
    (
        "Heart matches the print; shoulder marks training",
        "Shoulder matches print; heart matches training",
        "Heart matches training; shoulder marks deployment",
    ),
    (
        "Sailor convention adapted to a soldier's travels",
        "Soldier convention adapted to a sailor's travels",
        "Merchant convention retained for commercial voyages",
    ),
    (
        "Suspected witch; central furnace; continuing trade",
        "Suspected witch; central furnace; abandoned trade",
        "Confirmed squatter; workshop stove; continuing trade",
    ),
    (
        "Faulty shop fridge subsequently used as a landmark",
        "Working shop fridge later used as a landmark",
        "Faulty shop fridge later replaced by a statue",
    ),
    (
        "Studio owned Civic; programmer owns a Prefect",
        "Studio Prefect; programmer owns a Civic",
        "Studio Civic; programmer owns another Civic",
    ),
    (
        "Typing observed; predicted sound absent",
        "Testing observed; predicted sound absent",
        "Typing observed; predicted sound recorded",
    ),
    (
        "Loan pin and gift tie have distinct metal fittings",
        "Loan tie and gift pin have separate fittings",
        "Loan pin and gift tie share the racing fitting",
    ),
    (
        "Garment demand fell; friends commissioned dice",
        "Dice demand fell; friends commissioned garments",
        "Garment demand rose; friends commissioned dice",
    ),
    (
        "Missing bait has a human explanation in the admission",
        "Missing bait identifies the animal's feeding habits",
        "Missing bait confirms both witnesses saw the animal",
    ),
    (
        "Sketch resembles apparatus; operator describes a network",
        "Sketch identifies designer; operator describes a network",
        "Sketch resembles apparatus; operator denies network use",
    ),
    (
        "Spokesman claims hanging; examiner finds projectile",
        "Examiner claims hanging; spokesman finds projectile",
        "Spokesman witnessed shooting; examiner finds projectile",
    ),
    (
        "Family history reported; team briefed by report",
        "Family history verified; team briefed in person",
        "Family history reported; team witnessed comparison",
    ),
    (
        "Training precedes travel; time estimated; team briefed",
        "Travel precedes training; time estimated; team briefed",
        "Training precedes travel; time measured; team present",
    ),
    (
        "Tenant survived; fridge failed; garment demand fell",
        "Tenant survived; demand fell for both businesses",
        "Tenant failed; fridge worked; garment demand fell",
    ),
)
LIMITS = (
    (
        "The map locates a city; the witness supplies the itinerary",
        "The map dates the journey; the witness supplies the itinerary",
        "The map locates each visit; the witness supplies the year",
    ),
    (
        "The comparison evokes a place without documenting service",
        "The comparison locates service without documenting dates",
        "The comparison dates a tour without documenting its route",
    ),
    (
        "The tenant's survival qualifies the universal curse claim",
        "The tenant's survival confirms the cause of other closures",
        "The tenant's survival dates the start of the alleged curse",
    ),
    (
        "Recognition supports identity; the defect is reported",
        "Recognition supports ownership; the defect is measured",
        "Recognition supports identity; the defect is retested",
    ),
    (
        "Different model labels leave replacement history open",
        "Different labels date the replacement of the Civic",
        "Different labels place both devices at the studio",
    ),
    (
        "Typing was witnessed; the prediction was reported",
        "The prediction was witnessed; typing was reported",
        "Typing was witnessed; the coordinates were verified",
    ),
    (
        "The inscription dates the pin, leaving the tie undated",
        "The inscription dates the tie, leaving the pin undated",
        "The inscription dates both gifts, leaving ownership open",
    ),
    (
        "Two trades are described by the same craft witness",
        "Two trades are documented by separate company ledgers",
        "Two orders are confirmed by the same garment buyer",
    ),
    (
        "The admission supports removal without counting all losses",
        "The admission fixes the number of earlier trap losses",
        "An empty trap identifies its visitor but not the hour",
    ),
    (
        "The notebook links the ideas without identifying their inventor",
        "The sketch identifies the inventor without dating the idea",
        "The sketch dates the network without identifying its range",
    ),
    (
        "The upstairs estimate supplies a range without identifying the actor",
        "The estimate identifies the actor without fixing the minute",
        "The estimate fixes the minute without identifying the actor",
    ),
    (
        "Report readers transmit the earlier assessment",
        "Report readers independently observed the comparison",
        "Report readers independently verified the family history",
    ),
    (
        "The sources provide biography, an estimate and a relay",
        "The sources provide biography, a timestamp and a relay",
        "The sources provide biography and two eyewitness timings",
    ),
    (
        "The records distinguish failures with different mechanisms",
        "The records trace both failures to the same buyer",
        "The records date the onset of one common failure",
    ),
)


def ordered(options, slot):
    distractors = list(options[1:])
    distractors.insert(slot - 1, options[0])
    return tuple(distractors)


def filings():
    cases = []
    for i, old in enumerate(ORIGINAL):
        correct = (1, 3, 2, 2, 1, 3, 1, 2, 3, 3, 2, 1, 2, 3)[i]
        limit = (3, 2, 1, 3, 1, 2, 2, 1, 3, 1, 3, 2, 1, 2)[i]
        fields = list(old.details)
        if i == 7:
            fields[1] = detail(
                "460.75",
                "What happened to the atelier before it finished the collection?",
                "bankruptcy|bankrupt|went bankrupt",
            )
        if i == 8:
            fields[2] = detail(
                "1211.111",
                "Who personally says he took the bugs? Give the name used in his admission.",
                "Cuno",
            )
        if i == 12:
            fields = [
                detail("676.178", "In which city was the academy?", "Vredefort"),
                detail(
                    "688.19",
                    "Give the earliest end of the estimate as HH:MM (24-hour clock).",
                    "23:30",
                ),
                detail(
                    "1105.11",
                    "How did the reviewing officers learn the partner's findings?",
                    "reports|written reports|reading reports",
                ),
            ]
        if i == 13:
            fields = [
                detail(
                    "460.471",
                    "What did the surviving tenant sell?",
                    "novelty dice|dice",
                ),
                detail(
                    "460.38",
                    "What fraction of the ice cream was affected?",
                    "half|one half|1/2",
                ),
                detail(
                    "460.75",
                    "Which collection material did tastemakers refuse to wear?",
                    "chitin",
                ),
            ]
        cases.append(
            replace(
                old,
                choices=ordered(READINGS[i], correct),
                correct=correct,
                limits=ordered(LIMITS[i], limit),
                limit=limit,
                details=tuple(fields),
            )
        )
    return tuple(cases)


REPORTS = filings()
CASES = REPORTS[:12]
