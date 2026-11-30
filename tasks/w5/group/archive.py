"""District correspondence, plant histories and monthly operating packets."""

from random import Random
from .ledger import PORTS, MONTHS, key, station, face, terms
from ..materials import table, write
from tasks.w1.advanced_ledger import workbook

ITEMS = (
    ("tide recorder", "brass stilling well", "chart calibration", "water level"),
    ("relay cabinet", "shore supply", "insulation test", "earth leakage"),
    ("radio mast", "guy anchor", "proof load", "line tension"),
    ("dispatch console", "watch receiver", "audio sweep", "tone level"),
    ("berth camera", "lens housing", "salt spray test", "image drift"),
    ("swing bridge", "limit switch", "travel test", "opening angle"),
    ("pump governor", "suction strainer", "priming test", "pressure drop"),
    ("channel beacon", "battery rack", "discharge test", "cell voltage"),
    ("fog signal", "compressor head", "endurance test", "delivery pressure"),
    ("gate controller", "reed contact", "alignment test", "closing gap"),
    ("shore crane", "load cell", "deadweight test", "scale error"),
    ("pilot launch", "depth transducer", "dockside trial", "echo delay"),
)
NOTES = (
    "The fitter checked the {part} of the {item} against the stamped drawing in envelope {voucher}. On the first {test} the reading for {measure} was {a}; the second watch recorded {b}. Those readings belong to different tide states. Engineering asked that both be retained before anyone calculates a compensation setting.",
    "Stores released {a} replacement pieces against job {voucher} and received {b} loose pieces back from the workshop. The net issue includes trial fittings. The {item} was still on the works account when its {part} arrived, so a stores issue on its own would give the wrong commissioning date.",
    "In the exchange with the master about the {item}, the first estimate allowed {a} hours alongside. The tender then moved the boat to the outer berth, where only {b} hours were available. The foreman signed the day sheet under {voucher}; he had no copy of the service warrant aboard.",
    "The surveyor requested a fresh {test} after the night shift reported unstable {measure}. In the notebook for {voucher} the entry marked {a} is the reference instrument. Entry {b} belongs to the portable instrument left with the relief crew. Its presence accounts for the extra serial in the inventory.",
    "Finance queried whether the {part} should follow the old {item} into the salvage sale. The return against {voucher} gives {a} as the catalogue position and {b} as the actual bin. Procurement retained the old description for insurance until the prospective buyer could inspect the material.",
    "A district inspector took two photographs during the {test}. Frame {a} shows the {part} on the bench; frame {b} shows it after refitting. The stamp for {voucher} appears on both photographs because the camera log follows the inspection job even when the equipment changes hands.",
    "The carrier docket for {voucher} lists the {item} beside a consignment of teaching equipment. At the weighbridge the two lots were recorded as {a} and {b} in arrival order. The warehouse split them before dispatch and kept the master's joint signature on the original docket.",
    "During handover the mate read back the previous {measure} figure from page {a}. The current watch had entered its figure on page {b} under {voucher}. A carbon copy remained in the wheelhouse; when working from the copy the reader must check the date on the underlying watch sheet.",
    "At the maintenance conference the deputy asked why the {part} remained on the requisition after the {test}. The mechanic cited {voucher} and produced serials {a} and {b}. One is still installed and one travels with the relief boat. Both require service, though their callout instructions differ.",
    "A visitor's note calls the {item} a spare. The district inventory instead traces it to the winter run under {voucher}, with {a} days in use and {b} days awaiting inspection. The committee deferred disposal until there is a clean workshop certificate and a named custodian.",
    "The harbour office received the contractor's invoice while the {item} was held for the {test}. Voucher {voucher} records {a} as the estimate reference and {b} as the certified job number. Accounts separated the one-time work from continuing service before sending the bundle for custody.",
    "The safety officer reopened the question of {measure} on the {item}. At meeting {a} the crew had described the fault from memory; at meeting {b} the original chart for {voucher} was available. A later note from the chair preserves both statements and the reason for preferring the chart.",
    "The yard tagged the disconnected {part} with the dispatch number from {voucher}. A competing label gives compartment {a} on the old plan. The ferry now keeps the assembly in compartment {b}; reading either label without the removal sheet would send a mechanic to the wrong side of the vessel.",
    "Under the winter arrangement a borrowed {item} may appear in more than one monthly certificate. The dates at entries {a} and {b} on {voucher} delimit the custody period. The equipment ledger follows physical custody, whereas the insurance entry follows the party undertaking to replace a loss.",
    "The harbour engineer reserved a witness for the {test}, but the original appointment at berth {a} was cancelled. The witness later attended berth {b} and initialled {voucher} there. A diary booking proves the expected attendance; the completed certificate records which equipment actually underwent inspection.",
    "When the launch returned, the master reported a difference in {measure}. The service team connected reference {a} to the {part} and left reference {b} with the shore workshop for comparison. Their signed working sheet under {voucher} expressly carries both results pending the next scheduled overhaul.",
)
ROLES = (
    "watch handover",
    "stores query",
    "underwriting exchange",
    "engineer correspondence",
    "operators minutes",
    "custody review",
    "purchasing thread",
    "works examination",
    "surveyor report",
)


def record(d, m, series, words, insert=""):
    rng = Random(key("archive", d * 10000 + m * 20 + series))
    title = f"{PORTS[d]} harbour / {MONTHS[m]} / {ROLES[series]}"
    body = [
        title,
        f"The district file for {MONTHS[m]} brings together the exchanges retained by the {PORTS[d]} watch. The original job numbers accompany the relevant entries below. Readers requesting an exhibit from stores should quote both the month and the job number.",
    ]
    order = list(range(len(NOTES)))
    rng.shuffle(order)
    j = 0
    while sum(len(s.split()) for s in body) < words:
        item, part, test, measure = rng.choice(ITEMS)
        entry = NOTES[order[j % len(order)]].format(
            item=item,
            part=part,
            test=test,
            measure=measure,
            a=rng.randint(9, 98),
            b=rng.randint(105, 199),
            voucher=key("WH", rng.randrange(10**8)),
        )
        body.append(entry)
        j += 1
    if insert:
        body.insert(2 + rng.randrange(len(body) - 2), insert)
    return title, "\n\n".join(body)


def packet(root, d, m):
    folder = root / PORTS[d] / MONTHS[m]
    rows = range(370 if m in (11, 17) else 99)
    sheets = {}
    for tab, (item, part, test, measure) in enumerate(ITEMS[:8]):
        cells = []
        for j in rows:
            v = key("JOB", d * 1000000 + m * 10000 + tab * 300 + j)
            cells.append(
                (
                    v,
                    item,
                    part,
                    test,
                    measure,
                    3 + (j * 17 + d) % 70,
                    1 + (j + tab) % 6,
                    "RETAINED",
                )
            )
        sheets[item.title()] = (
            "job,plant,assembly,operation,indicator,reading,quantity,state",
            cells,
        )
    movements = []
    leaves = []
    for i in range(4 * d, 4 * d + 4):
        for j, (unit, qty, status) in enumerate(
            [
                ("RACK", 6 + i % 8, "POSTED"),
                ("SEAT", i % 7, "POSTED"),
                ("SEAT", -2, "POSTED"),
                ("SEAT", 27, "ESTIMATE"),
                ("RACK", 6 + i % 8, "POSTED"),
            ]
        ):
            movements.append(
                (
                    key("CHANNEL", i),
                    key("MOVE", m * 144 + (i // 2) * 6 + j % 4),
                    unit,
                    qty + (m - 17 if j in (0, 4) else 0),
                    status,
                )
            )
        for side in "EW":
            leaves.append(
                (
                    key("TICKET", i),
                    key("LEAF" + side, i),
                    face(i, side) + (0 if m == (i * 7 + 3) % 18 else (m + 1) * 11),
                    key("PRESS", i % 3),
                )
            )
    sheets["Meter movements"] = ("channel,movement,unit,increment,state", movements)
    sheets["Cover endorsements"] = ("ticket,leaf,face_usd,press", leaves)
    workbook(folder / "District closing packet.xlsx", sheets)
    table(
        folder / "Transport docket.csv",
        "job,article,charge_usd",
        [
            (key("WAYBILL", m * 200 + d * 12 + k), a[0], 90 + 2 * k)
            for k, a in enumerate(ITEMS)
        ],
    )
    table(
        folder / "Service filing index.csv",
        "installation,insurance_month,cover_ticket",
        [
            (station(i), MONTHS[(i * 7 + 3) % 18], key("TICKET", i))
            for i in range(d * 4, d * 4 + 4)
        ],
    )
    for s in range(9):
        target = (
            2930
            if (s in (6, 8) and m % 3 == 0)
            else 850 + (m * 9 + d * 17 + s * 13) % 180
        )
        i = 4 * d + (m + s) % 4
        scope = station(i)
        if s == 2:
            memo = f"The underwriting extract for {scope} carries ticket {key('TICKET', i)}. The copy was released for the district's financing renewal; both leaves remain insurable. Accounts asked which one attracts the operating charge. The underwriter referred that question to the committee minute and declined to choose a leaf from its stationery suffix."
        elif s == 6:
            pack, floor, rate, protected = terms(i)
            memo = f"The yard requested a price for {scope} using a {pack + 2}-seat pack. The proposal retains the monthly minimum of {floor} packs and quotes USD {rate - 10} before site attendance. The purchasing clerk has asked the broker to keep that estimate separate from the countersigned service schedule."
        elif s == 7:
            memo = f"Channel {key('CHANNEL', i)} appeared on the service return for {scope} and on a bench inspection. The bench used {7 + i % 3} seats on the loom. Its reading is valid for inspection only. The commissioned assembly has its own conversion entry in the engineering register."
        elif s == 4:
            memo = f"The district chair received a request to let {PORTS[d]} pool its spare capacity with the next harbour during storm watches. The secretary recorded the request as correspondence. Only an executed mutual order changes precedence and it can change the order inside a district without increasing the pool."
        else:
            memo = f"The watch secretary cross-filed this month's references under installation {scope}. Transport, insurance, stores and crew accounts retain their own basis of charge. Requests for a restatement of service rent are referred to the controller with the original docket and the installation identifier."
        title, body = record(d, m, s, target, memo)
        if s < 7:
            write(
                folder / (ROLES[s] + ".eml"),
                f"From: {ROLES[s].split()[0]}@office.test\nTo: archives@office.test\nSubject: {title}\n\n"
                + body,
            )
        else:
            write(folder / (ROLES[s] + ".md"), body)
