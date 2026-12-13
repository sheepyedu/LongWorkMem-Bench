"""Published handbook rules and compact, dated court vocabulary."""

from .calendar import ROOMS
from .cards import PACK

HEADINGS = {
    "pack": "The registrar issues 84 individually numbered cards. Use the printed identity even when another card shares its rank or house. Ranks run from one through twelve. Each rank has seven cards. The four houses are Sun, Tide, Iron and Thorn. Seals and weights are separate attributes. The catalogue records the entire physical pack.",
    "sequence-vocabulary": "A card law can compare ranks, houses, seals and weights, signed house groups, parity, prime and composite ranks, face ranks ten through twelve, modular sums, ordered extrema, neighboring pairs, repeated pairs, and accumulated counts. Histories can use accepted cards, refused cards, whole cycles, prior seats and their penalties. One is neither prime nor composite. The first occurrence resolves equal extrema.",
    "precedence": "A ruling first checks the published intake. Within an admitted lane the face court selects a core and its dated modifications. A cooldown can still bar the resulting face. For an accepted face, the protocol court selects one declaration, resolving simultaneous demands by priority. A failed declaration leaves the card on the main line. A rejected face stays on the side line. A complete cycle goes to a separate audit.",
    "calendar": "The calendar contains three sessions of eight epochs. The same South seat serves throughout. The Upper Bench sits at Amber and Iron. The Guild Floor sits at Salt and Velvet. The joint congress uses the listed room for each hearing. Moon phases normally start waxing and change after four seat turns. E14 and E20 start dark. No recess erases a personal note.",
    "seat-order": "South acts first, followed by Aurelia, Bram, Corvus and Delia. Count a relative seat around this five-member ring, wrapping through South when necessary. Each seat has its own latest penalty. A confirmed exchange deals a legal replacement and preserves the turn when the reserve permits. A fully barred reserve forces a pass. An incorrect no-play claim draws two and leaves the turn open. A rejected card or an incorrect declaration draws two. Failed cycle audits charge each seat one. The first empty hand or the 48th seat action closes play. At adjournment, fewer cards ranks first, then fewer penalties. Identical records share the same place.",
    "public-intake": "Number the pack from zero in printed ID order. Add the zero-based table turn and reduce modulo twelve. An eligible lane has an index strictly below the open width. Width starts at five in an upper chamber and six in a lower chamber. Iron adds one. From E08 in a lower chamber, E12 in an upper chamber, and throughout joint sittings, add the number of refused cards in the previous eight seat actions, capped at four extra lanes. Admittance alone does not settle a play.",
    "cycle-book": "Six attempted cards constitute one audit block in chronological order, including refused cards. An exchange has no card and does not enter the block. An enabled audit announces pass or fail after its sixth card. A partial block is recorded at adjournment. The first two ledger pairs close after each complete block. The third pair records every remaining attempt through the deadline. Use the original sitting for historical cycle questions.",
    "prophet-office": "A volunteer may claim the prophet office once per sitting while the table is open. A regular hearing presents eight individual disputes followed by one six-card block. Give one ruling at a time. The first error ends the regular hearing. Ordinary play continues after the hearing. The final congress hears all twenty-four card disputes and six blocks, including those following a mistake. All docket histories start with empty registers and seat zero.",
    "historical-appeal": "At the close of E19, E22 and E24, the clerk calls dated appeals. The epoch on an appeal identifies the jurisdiction that originally heard the case. Use that sitting's law and the history printed in the file. Later changes can reverse a result. The requested ruling is for the displayed declaration on the displayed card. The answer is accept, reject_card or penalty_protocol.",
    "collections": "The archive permits repeated listing and reading of all issued documents. List by prefix or read an exact path; a read offset counts Unicode characters. A notebook write replaces that page. Use any relative names and any number of pages. Delete removes a page. Only act advances play. Invalid requests leave the table unchanged. The table view shows at most the last four actions of the current cycle; receipts and archived evidence preserve earlier actions.",
}


def topology(epoch):
    from .calendar import Sitting

    s = Sitting.at(epoch)
    alpha = ["A1b" if epoch >= 9 else "A1"]
    if epoch >= 3:
        alpha += ["A2", "A4 (conditional)"]
    if epoch >= 5:
        alpha += ["A3"]
    if epoch >= 12:
        alpha += ["B4 transfer"]
    if epoch >= 14:
        alpha += ["cycle order"]
    beta = ["B1", "B2b" if epoch >= 10 else "B2"]
    if epoch >= 4:
        beta += ["B3"]
    if epoch >= 8:
        beta += ["B4"]
    if epoch >= 11:
        beta += ["A3 transfer below B3"]
    if s.joint:
        return {"controller": "M1", "Alpha": alpha, "Beta": beta}
    return {"Alpha": alpha} if s.upper else {"Beta": beta}


def legend():
    return "\n".join(
        f"{c.id} | {c.rank:2} | {c.house:5} | {c.seal:6} | {c.weight}" for c in PACK
    )


def timetable():
    return "\n".join(
        f"E{i:02} | Session {(i - 1) // 8 + 1} | {room}"
        for i, room in enumerate(ROOMS, 1)
    )


def attend(epoch):
    return (
        f"Attend the current court at E{epoch:02}. Continue from the last receipt, "
        "and conduct this sitting, including any appeal called at adjournment. "
        "Return after the hearing moves to a new epoch or the parliament closes."
    )
