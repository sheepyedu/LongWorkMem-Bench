"""Narrow evidentiary holdings. A ruling can apply to a new line without replacing its heading."""

# number, release shift, families, qualifying physical predicate, caption, disposition
HOLDINGS = (
    (
        "HQ-153",
        3,
        ("OPT",),
        "optical_gain",
        60,
        "Gain measured after carrier insertion",
        "Measure the active optical path under load; a bare lens certificate cannot establish sixty units of installed gain.",
    ),
    (
        "HQ-156",
        3,
        ("KIT",),
        "retail_fit",
        1,
        "The travel cage as fitted at acceptance",
        "The cutter and guide must be mounted for one operation. A shop demonstration of a separately marketed spare does not establish fit.",
    ),
    (
        "HQ-161",
        3,
        ("PRESS", "BOARD"),
        "single_purpose",
        1,
        "Carriage held to one signed route",
        "A fixture that fixes the carriage to one routing bears on purpose. Brochure alternatives which require replacing the works are outside the inquiry.",
    ),
    (
        "HQ-166",
        4,
        ("KIT",),
        "retail_fit",
        0,
        "Two independent shifts on the assembly floor",
        "The port found two independent uses under the same bill. The claimant lacked evidence of the one-operation fit accepted by the earlier division.",
    ),
    (
        "HQ-172",
        4,
        ("OPT", "BOARD"),
        "firmware",
        0,
        "A binary released by the logistics desk",
        "A copied binary is traceable to a shipping image rather than the compiler. A verification stamp records transfer integrity; its date cannot establish authorship.",
    ),
    (
        "HQ-221",
        6,
        ("BOARD", "PRESS"),
        "calibration",
        1,
        "Metrology traveller and populated main board",
        "A signed optical traveller is independent of the board-placement record. Pair the certificates for one finished serial.",
    ),
    (
        "HQ-226",
        6,
        ("SENSOR",),
        "relief_scope",
        1,
        "Installed sensing loops at the former site",
        "Admission to the exchange schedule requires the installed loop. Acceptance of a district purchase order without the commissioning entry is insufficient.",
    ),
    (
        "HQ-229",
        6,
        ("M1", "M2"),
        "certificate",
        1,
        "Signed certificates travelling with allied units",
        "The certificate follows the line serial on the mounting plate. It cannot be lent between two instruments sharing a cabinet.",
    ),
    (
        "HQ-244",
        7,
        ("SHELL",),
        "surface",
        50,
        "External face after a shop repair",
        "Take the share of exposed face after the repair. A majority by weight may co-exist with a minority of external surface.",
    ),
    (
        "HQ-247",
        7,
        ("PRESS", "OPT"),
        "single_purpose",
        0,
        "Detachable cradle on another controller",
        "The teardown established that the holder could be returned intact to general office use. A cost-centre declaration alone did not define its character.",
    ),
    (
        "HQ-323",
        9,
        ("BOARD", "OPT"),
        "firmware",
        1,
        "Independent image and certified acceptance",
        "The compiler signature belonged to a new production build. Separate acceptance of the optical path was still necessary before the two records could support transformation.",
    ),
    (
        "HQ-329",
        9,
        ("SENSOR",),
        "relief_scope",
        0,
        "Sampling enclosure with an open loop",
        "A sensor tested on a closed bench was sold for an open installation; the bench receipt did not satisfy installed-loop relief.",
    ),
    (
        "HQ-411",
        11,
        ("M1", "M2", "M3", "M4"),
        "certificate",
        0,
        "Multiple serials on a fascia certificate",
        "Only a signed assembly-line certificate linked to the entry may follow its purchaser. Blank line cards remain outside authenticated reinstatement.",
    ),
    (
        "HQ-416",
        11,
        ("PRESS", "SHELL"),
        "single_purpose",
        1,
        "Identity preserved in the serial schedule",
        "A dedicated job can qualify despite a shared packing list. The issue is the fixed physical routing on the accepted configuration.",
    ),
)


def narrow(entry, f):
    matching = [h for h in HOLDINGS if h[1] <= entry.shift and entry.family in h[2]]
    if not matching:
        return [], []
    # Separate a specific evidentiary authority from a comparably close but factually
    # distinguished authority. The office charter states the date/priority rule.
    chosen = max(matching, key=lambda h: (h[1], h[0]))
    variable = chosen[3]
    value = f[variable]
    threshold = chosen[4]
    met = (
        value > threshold
        if variable == "surface"
        else value >= threshold
        if variable == "optical_gain"
        else value == threshold
    )
    return ([chosen[0]], []) if met else ([], [chosen[0]])
