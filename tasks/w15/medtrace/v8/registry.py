"""Render competing prepared transfers. Only the dated directive commits one of them."""

import csv
import re
from collections import defaultdict
from random import Random

from ..abc.tree import require
from ..common import digest
from ..v3.check import code, one
from ..v5.clearing import sheet

NOTICE = """The branch asked why we get three sets of slips. We book a standing account for the stop and keep a different scan pouch for each proposed transfer. Every proposal goes through intake, lab, the receiving desk and finance. A real stock receipt or a prepared pouch doesn't give permission to use that movement on this case.

Check the opening date on the instruction. The signed direction covering that day in Registration/Changes is the one we used, including both end dates. Use its warrant to look up the countersigned enrollment and seal on the branch letter. Only that transfer goes on this docket and only its pouch gets charged. The profile and warehouse corrections have a line for each proposed movement. The reserve at restoration follows the earlier booking listed against the chosen transfer. Earlier entries in our own close files only say what we did.
"""


def parts(text):
    return list(csv.DictReader(text.splitlines()))


def shuffle(rng, lines):
    return rng.sample(lines, len(lines))


def token(kind, value):
    return (
        kind + "-" + digest(("registry-v8/" + kind + "/" + value).encode())[:9].upper()
    )


def swap_routes(index):
    # A bijection across the external and internal namespaces. An old number
    # submitted verbatim must not accidentally authorize the new assignment.
    pairs = {}
    for c in index["long"]["cases"]:
        a = c["route"]
        b = token("TR", a)
        pairs[a], pairs[b] = b, a
    require(len(pairs) == 120, "duplicate route")
    return pairs


def translate(text, mapping):
    return re.sub(
        r"\b(?:TR|EN|SL|PL|LG|ST|SP|RC|CAL|QC)-[A-F0-9]{9}\b",
        lambda m: mapping.get(m[0], m[0]),
        text,
    )


def to_internal(index, history):
    mapping = swap_routes(index)
    return {
        k: (
            {**v, "route": mapping.get(v["route"], v["route"])} if v.get("route") else v
        )
        for k, v in history.items()
    }


def selected_line(body, marker):
    return one(x for x in body.splitlines() if marker in x)


def revise(files, tree, index):
    ids = {r["case_key"]: r["document_id"] for r in index["records"] if r["case_key"]}
    nodes = tree["nodes"]
    by_doc = defaultdict(list)
    for node in nodes.values():
        if "doc_id" in node:
            by_doc[node["doc_id"]].append(node)
    grants = defaultdict(list)
    tickets = {}
    movements = {}
    links = {}
    cases = index["long"]["cases"]
    lab_history = {c["lot"]: c["case_id"] for c in cases if c["round"] == 8}
    lots = sorted(lab_history)
    mapping = swap_routes(index)
    file_refs = {c["lot"]: ids[c["roles"]["policy"][0]] for c in cases}
    for c in cases:
        w = c["round"]
        key = c["queue_key"][:-6]
        rng = Random("prep/" + key)
        item = int(key.rstrip("-").split("-")[-1])

        def doc(role):
            return ids[key + role]

        def text(role):
            return files[doc(role)][1]

        def put(role, body, fact=None):
            k = doc(role)
            path, _, start = files[k]
            files[k] = (path, body, start)
            for n in by_doc[k]:
                if fact is not None:
                    n["facts"] = [fact]
                    n.pop("record", None)

        def replace_body(role, old, new, fact=None):
            require(text(role).count(old) == 1, role)
            put(role, text(role).replace(old, new), fact)

        active = c["route"]
        intake = parts(text("intake"))
        warrant = {r["transfer_id"]: token("WT", r["enrollment_id"]) for r in intake}
        ap = code(text("docket"), "AP")
        day = int(one(re.findall(r"(?i)\bday (\d+)", text("docket"))))
        # Renewals are sampled with replacement. Removing one signature
        # must not turn the other rows into a list of disqualified warrants.
        signed = warrant[active]
        start = day - rng.randrange(0, 5)
        end = day + rng.randrange(0, 5)
        tickets[c["case_id"]] = (w, ap, signed, day)
        for tr in warrant:
            if tr != active:
                mapping[tr] = token("TR", tr)
        grants[w].append([ap, signed, start, end, "signed"])
        for j in range(2):
            if rng.randrange(2):
                a, b = end + 1, end + 1 + rng.randint(1, 8)
                end = b
            else:
                a, b = start - 1 - rng.randint(1, 8), start - 1
                start = a
            grants[w].append([ap, rng.choice(sorted(warrant.values())), a, b, "signed"])
        for j in range(3):
            grants[w].append(
                [
                    ap,
                    rng.choice(sorted(warrant.values())),
                    day - rng.randint(0, 3),
                    day + rng.randint(0, 6),
                    "draft",
                ]
            )

        def pairing(r):
            return f"File {ap}. Warrant {warrant[r['transfer_id']]} pairs enrollment {r['enrollment_id']} with seal {r['seal_code']}. Both officers signed the pairing."

        pair = pairing(one(x for x in intake if x["transfer_id"] == active))
        note = text("authority").split("\n\n")
        require(len(note) in (6, 8), "letter layout")
        note[-5:-2] = shuffle(rng, [pairing(r) for r in intake])
        put("authority", "\n\n".join(note), pair)
        # Never index a movement by a provisional/confirmed display label.
        for r in intake:
            r["screen_display"] = "registered"

        def table(role, records):
            first = records[0]
            note = first["filing_note"]
            data = shuffle(rng, records)
            for j, r in enumerate(data):
                r["filing_note"] = note if not j else ""
            put(role, sheet([list(first), *[list(r.values()) for r in data]]))

        table("intake", intake)
        for n in by_doc[doc("intake")]:
            n["facts"] = [n["facts"][0].replace(",confirmed,", ",registered,")]
            n["record"]["screen_display"] = "registered"
        # Keep both paragraph and spreadsheet exports; file order is unrelated
        # to approval. The three production alternatives need distinct lots.
        pool = shuffle(Random(f"lot bank/{w}"), lots)
        j = pool.index(c["lot"])
        alt = shuffle(rng, [tr for tr in warrant if tr != active])
        newlots = dict(
            zip(
                [active, *alt], (pool[(j + offset) % len(pool)] for offset in (0, 1, 4))
            )
        )
        file_note = selected_line(text("docket"), "Field file carried over")
        replace_body(
            "docket",
            file_note,
            "The field office sent a bundle for this group. I left the references together: "
            + ", ".join(shuffle(rng, sorted({file_refs[x] for x in newlots.values()})))
            + ".",
        )
        transport = text("transport")
        plant = text("plant")
        site = text("site").split("\n\n")[-2].split(" The other transport")[0]
        correction = text("verification").split("\n\n")[-2]
        correction = re.match(r".*?(?:after lunch\.|as it turns out\.)", correction)[0]
        physical, lab = {}, parts(text("lab"))
        rows, profiles, checks, ledgers, prior = [], [], [], [], []
        # Use fresh, independent clerical numbers for filings carried by all three proposals.
        for role in ["transport", "intake", "plant", "lab"]:
            for num in re.findall(
                r"\b(?:EN|SL|PL|LG|ST|SP|RC|CAL|QC)-[A-F0-9]{9}\b", text(role)
            ):
                mapping[num] = token(num.split("-")[0], num)
        for r in intake:
            tr, log = r["transfer_id"], r["scan_row_id"]
            carrier = selected_line(transport, tr)
            pl, st, sp = [code(carrier, k) for k in ("PL", "ST", "SP")]
            origin = selected_line(plant, pl)
            qc = code(origin, "QC")
            physical[log] = re.sub(r"LOT-\d+", newlots[tr], origin)
            rows.append(carrier)
            movements[tr] = log
            profile = site
            receipt = correction
            if w == 10:
                prior.append(f"{tr} follows booking {lab_history[newlots[tr]]}.")
            if tr == active:
                stock = selected_line(text("ledger"), st)
                # Failed specimen matching cannot turn a sibling proposal
                # into a uniquely repeated sample number.
                report = one(z for z in lab if z["envelope_id"] == qc)
                if report["assay_sample_id"] != sp:
                    wrong = token("SP", qc)
                    for n in by_doc[doc("lab")]:
                        n["facts"] = [
                            s.replace(report["assay_sample_id"], wrong)
                            for s in n["facts"]
                        ]
                        if "record" in n:
                            n["record"]["assay_sample_id"] = wrong
                    report["assay_sample_id"] = wrong
            else:
                profile = profile.replace(active, tr).replace(
                    code(site, "RC"), r["facility_code"]
                )
                # Apply the same stock ranges, exhausted returns, restoration
                # reservations and product lifetimes to all proposed movements.
                sent = rng.randrange(48, 142)
                rec = rng.randrange(2, sent // 3)
                dest, imp = rng.randrange(9), rng.randrange(18)
                if (item + w) % 4 == 0:
                    imp = 0
                inc = rng.randrange(7)
                if w in (7, 9) and item in (1, 6, 10):
                    inc = sent - rec - dest - imp
                remaining = sent - rec - dest - imp - inc
                duration = int(re.search(r"at least (\d+) remaining days", site)[1])
                life = duration + (-2 if item % 5 == 4 else rng.randint(2, 9))
                demand = rng.randint(20, 70)
                if w == 10 and item in (2, 5, 7, 9):
                    life = duration + 2
                    demand = remaining + 3 + item
                profile = re.sub(r"short by \d+", f"short by {demand}", profile)
                profile = re.sub(r"and \d+ days", f"and {life} days", profile)
                stock = f"Stock account {st} · issued {sent} · signed received {rec} · confirmed destroyed {dest} · distinct implanted {imp} · draft financial credit {rec+rng.randint(2,14)} · repeated implant copy {imp} · scheduled destruction {dest+rng.randint(3,5)}"
                receipt = receipt.replace(code(correction, "ST"), st).replace(
                    code(correction, "LG"), log
                )
                receipt = re.sub(r"shows \d+ more", f"shows {inc} more", receipt)
                receipt = re.sub(
                    r"signed for \d+ in all", f"signed for {rec+inc} in all", receipt
                )
                report = one(z for z in lab if z["envelope_id"] == qc)
                mandatory = (w == 10 and item in (2, 5, 7, 9)) or (
                    w == 8 and item in (3, 5, 7, 9)
                )
                report.update(
                    assay_sample_id=(
                        sp if mandatory or rng.randrange(5) else token("SP", qc)
                    ),
                    result_status=(
                        "satisfactory"
                        if mandatory
                        else rng.choice(["satisfactory"] * 4 + ["outside limit"])
                    ),
                    acquisition_type=(
                        "independent original"
                        if mandatory
                        else rng.choice(
                            ["independent original"] * 3 + ["vendor duplicate"]
                        )
                    ),
                )
            ledgers.append(stock)
            profiles.append(profile)
            checks.append(receipt)
        # A mismatched neighbouring specimen must not double as a unique
        # candidate marker in the export.
        table("lab", lab)
        for role, data in [("plant", list(physical.values())), ("transport", rows)]:
            if files[doc(role)][0].endswith(".csv"):
                head = text(role).splitlines()[0]
                table(role, parts("\n".join([head, *data])))
            else:
                lines = text(role).splitlines()
                shuffled = iter(shuffle(rng, data))
                put(
                    role,
                    "\n".join(next(shuffled) if "LG-" in l else l for l in lines)
                    + "\n",
                )
        old = text("ledger").split("\n\n")
        old[3:6] = shuffle(rng, ledgers)
        put("ledger", "\n\n".join(old))
        body = text("verification").replace(
            correction, "\n\n".join(shuffle(rng, checks))
        )
        put("verification", body, correction)
        replace_body(
            "site",
            site
            + " The other transport tags in the intake folder relate to accounting transfers.",
            "\n\n".join(shuffle(rng, profiles)),
            site,
        )
        counter = text("counter").split("\n\n")
        counter[0] = re.sub("LG-[A-F0-9]{9}", code(text("docket"), "PT"), counter[0])
        counter[1] = (
            "We received the credit notice on all three deposits. The bank copied the transfer references below. I have no collection signature and the previous PDF still mentions a destruction scheduled rather than accomplished. Finance has kept all three open.\n\n"
            + "\n".join(
                shuffle(
                    rng,
                    [
                        f"{r['enrollment_id']} / {r['transfer_id']} / {r['scan_row_id']}"
                        for r in intake
                    ],
                )
            )
        )
        put("counter", "\n\n".join(counter))
        if prior:
            line = one(by_doc[doc("docket")])["facts"][0]
            pre = line.split(" The earlier booking")[0]
            now = pre + "\n\n" + "\n".join(shuffle(rng, prior))
            replace_body("docket", line, now, pre)
            one(by_doc[doc("docket")])["facts"].append(
                prior[[r["transfer_id"] for r in intake].index(active)]
            )
        headers = [r["transfer_id"] for r in intake]
        links[active] = headers
    expand(files, links, movements)
    add_directives(tree, files, grants, tickets)
    for p in tree["points"]:
        ref = p["facts"].get("reference", p["object"])
        if ref in tickets:
            wt = tickets[ref][2]
            p["facts"]["warrant"] = wt
            p["groups"]["physical"]["values"]["warrant"] = wt
    # Re-key identifiers consistently in all evidence, dependent scores,
    # historical values and administrative receipts.
    import json

    from ..common import encode

    for k, (path, txt, start) in list(files.items()):
        if any(
            tag in txt
            for tag in (
                "TR-",
                "LG-",
                "EN-",
                "ST-",
                "PL-",
                "QC-",
                "SP-",
                "RC-",
                "SL-",
                "CAL-",
            )
        ):
            files[k] = (path, translate(txt, mapping), start)
    tree = json.loads(translate(encode(tree).decode(), mapping))
    for n in tree["nodes"].values():
        if "doc_id" in n:
            body = files[n["doc_id"]][1].encode()
            n.update(bytes=len(body), sha256=digest(body))
    return tree


def expand(files, links, movements):
    """Materialise provisional bags and scans, including zero-balance alternatives."""
    rng = Random("billing.v8")
    reserved = set()
    for path, txt, t in files.values():
        if path.startswith("Accounts/"):
            reserved.update(re.findall(r"Bag-\d+", txt))
    bags = {}
    for k, (path, txt, t) in list(files.items()):
        if "\ntransfer,pouch,account\n" not in txt:
            continue
        title, head, *lines = txt.splitlines()
        new = []
        for line in lines:
            tr, bag, acct = line.split(",")
            bags[bag] = []
            for other in links[tr]:
                if other == tr:
                    new.append(line)
                    continue
                while True:
                    b = f"Bag-{rng.randint(100000,999999)}"
                    if b not in reserved:
                        break
                reserved.add(b)
                bags[bag].append(b)
                new.append(f"{other},{b},{acct}")
        files[k] = (path, "\n".join([title, head, *shuffle(rng, new), ""]), t)
    bayrefs = {
        movements[k]: [movements[r] for r in v if r != k] for k, v in links.items()
    }
    for k, (path, txt, t) in list(files.items()):
        if "\npouch,counter,scans\n" in txt:
            title, head, *lines = txt.splitlines()
            new = lines.copy()
            for line in lines:
                bag, counter, _ = line.split(",")
                new.extend(f"{b},{counter},{rng.randint(1,26)}" for b in bags[bag])
            files[k] = (path, "\n".join([title, head, *shuffle(rng, new), ""]), t)
        elif txt.startswith("handheld,bay\n"):
            head, *lines = txt.splitlines()
            bays = [s.split(",")[1] for s in lines]
            new = lines.copy()
            for j in range(2):
                for line, bay in zip(lines, shuffle(rng, bays)):
                    new.append(bayrefs[line.split(",")[0]][j] + "," + bay)
            files[k] = (path, "\n".join([head, *shuffle(rng, new), ""]), t)
    require(
        len(bags) == 60 and len(set(movements.values())) == 180, "registration size"
    )


def add_directives(tree, files, grants, tickets):
    nodes = tree["nodes"]
    rng = Random("daybook")
    for w, rows in grants.items():
        path = f"Registration/Changes {w}.csv"
        doc = f"REG-{w}"
        body = sheet(
            [
                ["amendment", "warrant", "first_day", "last_day", "status"],
                *shuffle(rng, rows),
            ]
        )
        files[doc] = path, body, w
        for shift, ap, wt, day in tickets.values():
            if w != shift:
                continue
            line = one(
                ",".join(map(str, x))
                for x in rows
                if x[0] == ap and x[2] <= day <= x[3] and x[-1] == "signed"
            )
            require(line.split(",")[1] == wt, "effective warrant")
            date_key = "grant/" + ap
            nodes[date_key] = dict(
                doc_id=doc,
                first_round=f"W{w:02}",
                path=path,
                facts=[line],
                directive=True,
            )
            binding = one(
                k
                for k, v in nodes.items()
                if k != date_key and "facts" in v and wt in v["facts"][0]
            )
            # Include the in-force line wherever an identity is used, including
            # another stop's opening and restoration of a prior assignment.
            nodes[binding + "/pair"] = nodes[binding]
            nodes[binding] = dict(op="AND", children=[binding + "/pair", date_key])
