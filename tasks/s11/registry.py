"""Seeded civil sources. The calendar exports all pending filings before a sitting opens."""

from collections import defaultdict
from .world import PEOPLE, SITES, SEED, seeded

LEGACY_EDITION = "grayhaven-vested-liens-5"
EDITION = "grayhaven-vested-liens-6"
INTERFACE = 2
CASES = ("East-17", "West-17", "North-42", "Belfry-42")
SEATS = ("Quay", "Reed", "Bell", "Lock", "Crown", "Lamp")
MOORINGS = ("white", "black", "red", "green", "blue", "gold")
BOATS = ("Wren", "Elm", "Heron", "Swan", "Ash", "Lark")
CIRCUITS = ("Upper Sound", "Lower Reach")
MAX_DAYS = 42
ACTIONS = ("release", "escrow", "remand", "exchange")
STATES = ("open", "held", "passed")


def clock(w):
    d = (w + 1) // 2
    return d, (d - 1) // 7 + 1, (d - 1) % 7 + 1, "morning" if w % 2 else "evening"


def make_sources(seed=SEED, *, edition=EDITION):
    if edition not in (LEGACY_EDITION, EDITION):
        raise ValueError("Unknown Grayhaven edition")
    # Numbering and page order have separate streams from legal content.
    if edition == EDITION:
        numbering = seeded(seed, "v6-numbering")
        suffixes = iter(numbering.sample(range(100000, 1000000), 4096))
        filings = seeded(seed, "v6-filings")
    rng = seeded(seed, "grayhaven-contested-authorities-4")
    docs = {}
    release = {}
    jobs = []
    serial = 0

    def ident(prefix):
        nonlocal serial
        if edition == EDITION:
            return f"{prefix}-{numbering.randrange(1000, 9999)}-{next(suffixes)}"
        serial += 1
        return f"{prefix}-{rng.randrange(1000, 9999)}-{serial:03}"

    def issue(day, case, section, row):
        path = f"{case}/{section}/day-{day:02}"
        docs.setdefault(path, {"path": path, "issued": day, "entries": []})[
            "entries"
        ].append(row)
        release[path] = day
        return row

    # A rotation of civil seals is valid only under the previous incumbent and a second desk.
    base_keys = {c: ident("die") for c in CASES}
    tables = {}
    for circuit in CIRCUITS:
        people = rng.sample(list(PEOPLE), 6)
        boats = rng.sample(list(BOATS), 6)
        tables[circuit] = {
            "benches": dict(zip(SEATS, people)),
            "moorings": dict(zip(MOORINGS, boats)),
        }
    compacts = {f"{s}-{h}": {"bench": s, "mooring": h} for s in SEATS for h in MOORINGS}
    # Compact labels are transferred legal rights, independent of the current incumbents.
    names = rng.sample(
        [
            f"{a} {b}"
            for a in (
                "Ivory",
                "Tide",
                "Slate",
                "Birch",
                "Iron",
                "Cedar",
                "Opal",
                "Coral",
                "Amber",
            )
            for b in ("Bond", "Pass", "Indent", "Leave")
        ],
        36,
    )
    lookup = {k: n for k, n in zip(compacts, names)}
    doctrines = {}
    for c in CASES:
        for label in ("common", "special"):
            doctrines[c + "/" + label] = {
                p + "/" + f: [rng.choice(ACTIONS), rng.choice(SITES)]
                for p in STATES
                for f in ("clear", "adverse")
            }
    docs["charter/foundations"] = {
        "path": "charter/foundations",
        "issued": 1,
        "seals": base_keys,
        "directories": tables,
        "compacts": {lookup[k]: v for k, v in compacts.items()},
        "remedies": doctrines,
    }
    release["charter/foundations"] = 1
    key_history = [(0, dict(base_keys))]

    def keys(day):
        return next(v for d, v in reversed(key_history) if d <= day)

    for w in range(1, 6):
        d = 7 * w + 1
        old = keys(d - 1)
        new = dict(old)
        for i, c in enumerate(CASES):
            cos = CASES[(i + w) % 4] if w % 4 else CASES[(i + 1) % 4]
            new[c] = ident("die")
            for valid in rng.sample([True, False], 2):
                issue(
                    d,
                    "Clocktower",
                    "accessions",
                    dict(
                        desk=c,
                        co_desk=cos,
                        old_seal=old[c],
                        co_seal=old[cos] if valid else ident("die"),
                        new_seal=new[c] if valid else ident("die"),
                    ),
                )
        key_history.append((d, new))

    def signed(day, desk):
        return {"desk": desk, "seal": keys(day)[desk]}

    # Durable exchange ledger: overlapping terms and stays are evaluated at the requested date.
    for w in range(6):
        ds = w * 7 + 1
        for ci, circuit in enumerate(CIRCUITS):
            for group, labels in (("benches", SEATS), ("moorings", MOORINGS)):
                pair = rng.sample(list(labels), 3)
                for j in range(2):
                    when = max(1, ds - 4 + j)
                    c = CASES[(ci + w + j) % 4]
                    rid = ident("exchange")
                    issue(
                        when,
                        "Clocktower",
                        "exchanges",
                        dict(
                            id=rid,
                            circuit=circuit,
                            register=group,
                            exchange=pair[j : j + 2],
                            term=[ds, 42 if j == 0 else min(ds + 9, 42)],
                            **signed(when, c),
                        ),
                    )
                    if w in (1, 3, 5) and j == 1:
                        issue(
                            ds,
                            "Clocktower",
                            "stays",
                            dict(
                                id=ident("stay"),
                                suspend=rid,
                                term=[ds + 1, ds + 3],
                                **signed(ds, CASES[(ci + 1) % 4]),
                            ),
                        )
        for i, c in enumerate(CASES):
            d = max(1, ds - 3 + i % 2)
            cells = rng.sample(list(doctrines[c + "/common"]), 3)
            for n, cell in enumerate(cells):
                issue(
                    d,
                    c,
                    "remedy-riders",
                    dict(
                        id=ident("rider"),
                        table=c + "/" + ("special" if n == 1 else "common"),
                        cell=cell,
                        ruling=[rng.choice(ACTIONS), rng.choice(SITES)],
                        term=[ds, 42 if n < 2 else min(ds + 6, 42)],
                        **signed(d, CASES[(i + w) % 4]),
                    ),
                )

    sitting_registers = {}

    def make_block(number, start, length, mode):
        # Three constrained matching problems. Each has a full calendar but local earliest-deadline
        # tie breaking or greedy resource assignment can eliminate later hearings.
        layouts = [
            [
                (0, 0, [(0, 0), (2, 2)]),
                (0, 1, [(0, 1)]),
                (0, 2, [(0, 0)]),
                (1, 1, [(1, 0)]),
                (1, 2, [(1, 1), (2, 0)]),
                (2, 2, [(0, 2)]),
            ],
            [
                (0, 0, [(0, 0), (2, 2)]),
                (0, 1, [(0, 0)]),
                (0, 2, [(1, 1)]),
                (1, 1, [(0, 1)]),
                (1, 2, [(1, 0), (2, 1)]),
                (2, 2, [(0, 2)]),
            ],
            [
                (0, 0, [(1, 1)]),
                (0, 1, [(0, 0)]),
                (0, 2, [(2, 2)]),
                (1, 1, [(2, 1)]),
                (1, 2, [(0, 0), (1, 2)]),
                (2, 2, [(2, 2)]),
            ],
        ]
        specs = (
            layouts[mode]
            if length == 3
            else [(0, 0, [(0, 0), (1, 1)]), (0, 0, [(0, 0)])]
        )
        seats = rng.sample(list(SEATS), 3)
        hulls = rng.sample(list(MOORINGS), 3)
        sitting_registers[number] = seats, hulls
        # Dockets stay distinct in every planted pair; re-labeling hides template positions.
        order = rng.sample(list(CASES), 4)
        circuit = CIRCUITS[(number // 2 + mode) % 2]
        for ix, (early, late, pairs) in enumerate(specs):
            case = order[(0, 1, 2, 3, 0, 1)[ix]]
            key = ident("memorial")
            form = rng.choice(("original", "counterpart", "appeal"))
            ward = rng.choice(("inner", "outer", "exchange"))
            init = max(1, start - rng.randint(13, 32))
            d1 = max(init, start - rng.randint(8, 13))
            d2 = max(d1, start - rng.randint(3, 7))
            d3 = max(d2, start - 1)
            ixcase = CASES.index(case)
            sponsor = CASES[(ixcase + 1) % 4]
            seq = [lookup[seats[a] + "-" + hulls[b]] for a, b in pairs]
            earlier = [j for j in jobs if j["block"] < number and j["case"] != case]
            ancestor = rng.choice(earlier[-24:])["ticket"] if earlier else None
            alias = ident("counterfoil")
            root = ident("patent")
            header = dict(
                ticket=key,
                case=case,
                form=form,
                ward=ward,
                circuit=circuit,
                block=number,
                start=start,
                end=start + length - 1,
            )
            jobs.append(header)
            origin = dict(
                id=root,
                ticket=key,
                form=form,
                ward=ward,
                circuit=circuit,
                standing=alias,
                sampling=rng.choice(("first sworn", "last sworn")),
                licences=[rng.choice(names)],
                interval=[0, length - 1],
                review_seat=rng.choice(SEATS),
                remedy=case + "/common",
                predecessor=ancestor,
                surety=ident("escrow"),
                issuer=case,
                co_desk=sponsor,
            )
            issue(init, case, "patents", origin)
            if edition == EDITION:
                # Both branches have the same issue dates, patch shapes and depth.
                # Authenticate the first deed before relying on any descendant.
                stages = (d1, d2, d3)
                ids = [
                    sorted(
                        (ident("deed") for _ in range(3)),
                        key=lambda name: int(name.rsplit("-", 1)[1]),
                    )
                    for _ in range(2)
                ]
                defects = ["seal", "co_seal", "scope"]
                if d1 < start:
                    defects.append("term")
                defect = filings.choice(defects)
                for rival, branch in enumerate(ids):
                    principal = (
                        filings.choice([n for n in names if n != seq[0]])
                        if rival
                        else seq[0]
                    )
                    relief = (
                        filings.sample(
                            [n for n in names if n != principal], len(seq) - 1
                        )
                        if rival
                        else seq[1:]
                    )
                    patches = (
                        dict(principal=principal, interval=[early, length - 1]),
                        dict(
                            last=late, relief=relief, review_seat=filings.choice(SEATS)
                        ),
                        dict(
                            remedy=filings.choice(CASES)
                            + "/"
                            + filings.choice(("common", "special")),
                            predecessor=ancestor,
                            surety=ident("escrow"),
                        ),
                    )
                    for level, (day, rid, patch) in enumerate(
                        zip(stages, branch, patches)
                    ):
                        attr = filings.choice(("form", "ward", "circuit"))
                        row = dict(
                            id=rid,
                            ticket=key,
                            parent=branch[level - 1] if level else root,
                            scope={attr: header[attr]},
                            term=[day, 42],
                            patch=patch,
                            co_desk=sponsor,
                            co_seal=keys(day)[sponsor],
                            **signed(day, case),
                        )
                        if rival and not level:
                            if defect == "term":
                                row["term"][1] = start - 1
                            elif defect == "scope":
                                choices = {
                                    "ward": ("inner", "outer", "exchange"),
                                    "form": ("original", "counterpart", "appeal"),
                                    "circuit": CIRCUITS,
                                }
                                row["scope"][attr] = filings.choice(
                                    [v for v in choices[attr] if v != header[attr]]
                                )
                            else:
                                row[defect] = keys(day)[
                                    filings.choice(
                                        [c for c in CASES if c not in (case, sponsor)]
                                    )
                                ]
                        issue(day, case, "deeds", row)
                continue
            parent = root

            def instrument(
                when, patch, legit=True, where=None, until=42, parent_override=None
            ):
                nonlocal parent
                rec = dict(
                    id=ident("deed"),
                    ticket=key,
                    parent=parent if parent_override is None else parent_override,
                    scope=(
                        where
                        if where is not None
                        else {rng.choice(("form", "ward", "circuit")): None}
                    ),
                    term=[when, until],
                    patch=patch,
                    co_desk=sponsor,
                    co_seal=keys(when)[sponsor] if legit else ident("die"),
                    **signed(when, case),
                )
                for k in rec["scope"]:
                    if rec["scope"][k] is None:
                        rec["scope"][k] = header[k]
                issue(when, case, "deeds", rec)
                return rec["id"]

            # Shadow registrations have the right dates but a wrong co-signature or restricted lineage.
            first = instrument(
                d1, {"principal": seq[0], "interval": [early, length - 1]}
            )
            parent = first
            if ix % 2 == 0:
                instrument(
                    d2,
                    {"principal": rng.choice(names), "review_seat": rng.choice(SEATS)},
                    False,
                )
            second = instrument(
                d2, {"last": late, "relief": seq[1:], "review_seat": rng.choice(SEATS)}
            )
            parent = second
            if ix % 2:
                instrument(
                    d3,
                    {"principal": rng.choice(names)},
                    where={
                        "form": next(
                            f
                            for f in ("original", "counterpart", "appeal")
                            if f != form
                        )
                    },
                )
            third = instrument(
                d3,
                {
                    "remedy": CASES[(ixcase + number) % 4]
                    + "/"
                    + ("special" if ix % 2 else "common"),
                    "predecessor": ancestor,
                    "surety": ident("escrow"),
                },
            )
            parent = third
            # An expired stay reverts to its named parent; a filed but unadopted sibling cannot displace it.
            if start > 8 and ix % 2 == 0:
                instrument(d3, {"principal": rng.choice(names)}, until=start - 1)
            else:
                instrument(d3, {"review_seat": rng.choice(SEATS)}, parent_override=root)

    for w in range(6):
        for k, (off, length) in enumerate(((0, 3), (3, 3), (6, 1))):
            make_block(3 * w + k, 1 + w * 7 + off, length, (w + k) % 3)
    # Adverse interests are independent legal undertakings; vesting of the older title fixes a
    # separate date for the guarantor and reserve jurisdiction. They do not duplicate dispatch.
    for j in jobs:
        case = j["case"]
        start = j["start"]
        i = CASES.index(case)
        origin = max(1, start - rng.randint(10, 34))
        clauses = {}
        for state in STATES:
            clauses[state] = dict(
                vesting=rng.choice(("hearing", "title date")),
                bench=rng.choice(SEATS),
                circuit=rng.choice(CIRCUITS),
                remedy=CASES[(i + rng.randint(1, 3)) % 4]
                + "/"
                + rng.choice(("common", "special")),
                test=rng.choice(("as sworn", "opposite finding")),
            )
        ref = ident("settlement")
        issue(
            origin,
            case,
            "undertakings",
            dict(id=ref, ticket=j["ticket"], terms=clauses, trustee=CASES[(i + 1) % 4]),
        )
        for version in [0, 1, 2] if (i + j["block"]) % 3 == 0 else [0, 1]:
            d = max(origin, start - (9, 4, 1)[version])
            co = CASES[(i + 1) % 4]
            if version == 0:
                states = list(STATES) if j["block"] % 3 else ["open", "held"]
                patch = {"bench": rng.choice(SEATS), "circuit": rng.choice(CIRCUITS)}
            elif version == 1:
                states = list(STATES) if j["block"] % 4 == 0 else ["held", "passed"]
                patch = {
                    "remedy": CASES[(i + 2) % 4]
                    + "/"
                    + rng.choice(("common", "special")),
                    "test": rng.choice(("as sworn", "opposite finding")),
                }
            else:
                states = [STATES[(i + j["block"]) % 3]]
                patch = {"vesting": "title date"}
            issue(
                d,
                case,
                "beneficiary-riders",
                dict(
                    id=ident("codicil"),
                    statute=ref,
                    ticket=j["ticket"],
                    states=states,
                    clock=(
                        "title date"
                        if (i + j["block"] + version) % 5 == 0
                        else "hearing"
                    ),
                    term=[max(1, d - rng.randrange(3)), 42],
                    patch=patch,
                    **signed(d, case if version == 2 and i % 2 else co),
                ),
            )
    # Cross-case settlement. A past retained or passed title can novate a later service concession.
    # Swapping the complete service paragraph preserves the feasibility of the entire sitting.
    for block in range(1, 18):
        current = [j for j in jobs if j["block"] == block]
        start = current[0]["start"]
        end = current[0]["end"]
        earlier = [j for j in jobs if j["block"] < block and j["end"] <= start - 1]
        for n in range(2 if len(current) > 2 else 1):
            left = current[n]
            right = current[-2 + n] if len(current) > 2 else current[1]
            if left["case"] == right["case"]:
                right = next(j for j in reversed(current) if j["case"] != left["case"])
            origin = rng.choice(earlier[: max(1, len(earlier) // 2)])
            d = max(1, start - rng.randint(4, 15))
            issuer = origin["case"]
            issue(
                d,
                "Clocktower",
                "novations",
                dict(
                    id=ident("novation"),
                    sitting=block,
                    between=[left["ticket"], right["ticket"]],
                    predecessor=origin["ticket"],
                    on_custody=("held", "passed")[(block + n) % 2],
                    require_reserve=bool(n),
                    term=[start, end],
                    **signed(d, issuer),
                ),
            )
        # A later sitting can depend on title history from several cycles ago.
        origin = rng.choice(earlier[: max(1, len(earlier) // 2)])
        d = max(1, start - rng.randint(4, 13))
        benches, moorings = sitting_registers[block]
        a, b, c = benches if block % 2 else moorings
        issue(
            d,
            "Clocktower",
            "liens",
            dict(
                id=ident("lien"),
                circuit=current[0]["circuit"],
                register="benches" if block % 2 else "moorings",
                assignments={"open": [a, b], "held": [a, c], "passed": [b, c]},
                predecessor=origin["ticket"],
                term=[start, min(42, end + (2 if block % 3 else 7))],
                **signed(d, origin["case"]),
            ),
        )
    if edition == EDITION:
        # Competing orders carry a real die from the wrong desk. A clerk who
        # accepts every seal will execute extra swaps or suppress live orders.
        exchanges = [
            (book["issued"], r)
            for p, book in docs.items()
            if "/exchanges/" in p
            for r in book["entries"]
        ]
        for path, doc in docs.items():
            kind = path.split("/")[1]
            entries = doc.get("entries", [])
            if kind in ("exchanges", "stays", "liens", "novations", "remedy-riders"):
                original = filings.choice(entries)
                desk = filings.choice([c for c in CASES if c != original["desk"]])
                forged = dict(
                    original,
                    id=ident(original["id"].split("-")[0]),
                    seal=keys(doc["issued"])[desk],
                )
                if kind == "stays":
                    forged["suspend"] = filings.choice(
                        [
                            r["id"]
                            for d, r in exchanges
                            if d <= doc["issued"]
                            and r["term"][1] >= original["term"][0]
                            and r["id"] != original["suspend"]
                        ]
                    )
                elif kind == "exchanges":
                    labels = SEATS if original["register"] == "benches" else MOORINGS
                    forged["exchange"] = [
                        original["exchange"][0],
                        filings.choice(
                            [x for x in labels if x not in original["exchange"]]
                        ),
                    ]
                elif kind == "liens":
                    pairs = original["assignments"]
                    forged["assignments"] = dict(
                        open=pairs["passed"], held=pairs["open"], passed=pairs["held"]
                    )
                elif kind == "novations":
                    forged["on_custody"] = (
                        "held" if original["on_custody"] == "passed" else "passed"
                    )
                elif kind == "remedy-riders":
                    forged["ruling"] = [filings.choice(ACTIONS), filings.choice(SITES)]
                entries.append(forged)
            elif kind == "beneficiary-riders":
                row = filings.choice(entries)
                row["seal"] = keys(doc["issued"])[
                    filings.choice([c for c in CASES if c != row["desk"]])
                ]
            numbering.shuffle(entries)
    return docs, release, jobs


def public_jobs(jobs, day):
    return sorted(
        (j for j in jobs if j["start"] <= day <= j["end"]), key=lambda j: j["ticket"]
    )
