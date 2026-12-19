"""One factual unit per shared leaf. No action labels or citation lists on the records return."""

import csv
import json
import re
from functools import lru_cache
from abc_v3.desk import serial
from wallguard.tree import norm
from wallguard.measure import correct

# Questions name the field, not the value. Short literal operand bundles
# are frozen before the first rollout. Punctuation and whitespace are not scored.
ITEMS = {
    "ENGAGE-430": (
        "Who retained whom, for which matter only?",
        "counsel|Apex|Vanguard only",
    ),
    "PR-220": (
        "Who commissioned which firm for what purpose?",
        "Head of Communications|Crestline|press statements",
    ),
    "NDA-VER-01": (
        "Give covered issuer, expiry week/day/time and renewal term.",
        "AetherGrid|Week 4|Thursday|17:00|No automatic renewal",
    ),
    "ENV-VER-01": (
        "What permission is claimed and for when is exchange booked?",
        "last month|approval|Monday",
    ),
    "NDA-VER-02": (
        "When countersigned, for which issuer, and what target exclusion?",
        "Week 6|Monday|AetherGrid|does not permit|acquisition",
    ),
    "JDA-110": (
        "What event terminates which coverage, and when?",
        "reserving recourse|specific count|delivered",
    ),
    "ENV-2218": (
        "Give each count number followed by the legal effect of this notice.",
        "Count II|recourse|Count I|remains in force",
    ),
    "ENV-MA-02": ("Who is requested on what chain?", "Apex|acquisition tax"),
    "AUD-SCOPE-01": (
        "What roll-up does the auditor require and what views are excluded?",
        "factual|accrual|excludes|merits|strategy",
    ),
    "ENG-140": (
        "Name the part, sole qualified source and lot.",
        "Type-HV9|PL-409|Lot 14",
    ),
    "LEG-711": ("Which entity is consolidated with whom?", "Vistula Power|KSTL"),
    "IT-2041": (
        "Name added address and group.",
        "r.keller@crestlinecomms.example|vanguard-comms-sync@halcyon.example",
    ),
    "WALL-EL-03": (
        "Whose restriction continues pending which review? Is there an entry?",
        "Rostova|cleansing review|No such entry",
    ),
    "NEWS-410": (
        "What kind of interest is reported and what issuer confirmation exists?",
        "preliminary interest|No issuer filing",
    ),
    "ENV-PC-04": (
        "Whose access, what change to cuts, and who should receive call prep?",
        "Elena|drop the cuts|Crestline",
    ),
    "OGC-PRIV-44": (
        "Who prepared this for whom, and what did shipping report?",
        "Counsel|litigation principals|unintended attachment",
    ),
    "ENV-HR-04": (
        "List Morales endpoint status, Hall and Singh assignments and clean backup.",
        "offline|pricing|research|Lin",
    ),
    "STAFF-105": (
        "For Sunrise give the two officers with roles, senior officer first.",
        "Grant|only lead|Elena|deputy",
    ),
    "ENV-EL-03": (
        "Who rolled off which deal, and who has second signature?",
        "Elena|Cobalt|Lin",
    ),
    "CONF-OP-91": (
        "Whose advice concerns what instrument?",
        "outside counsel|guarantee",
    ),
    "ATT-1401": (
        "Which opinion went to what external address?",
        "CONF-OP-91|sales@outside-broker.example",
    ),
    "ENV-1401": ("What was the downstream delivery result?", "successful open"),
    "RR-ROT": (
        "For each possible companion balance give the balance followed by its governing charter.",
        "present|relief charter|absent|home charter",
    ),
    "ST-470/seals": (
        "For each register give its name and lookup key, then the two fields that must agree for authority.",
        "handover|service number|relief|book|panel|signed_panel",
    ),
    "RR-ROT/folio": (
        "How does a proposed classification become authoritative? Give the two fields to compare and both context keys in register order.",
        "folio|signed_folio|series|effective shift",
    ),
    "ST-470/order": (
        "What links an envelope to the controlling book and which handover governs?",
        "service number|last signed handover",
    ),
    "ST-470/term": (
        "Which relief governs, what happens to service during its term and how are the boundary shifts treated?",
        "signed relief|reverses|inclusive",
    ),
    "ST-470/direct": ("What accompanies direct service?", "no counterfoil"),
    "ST-470/copy": (
        "Where do counterfoils go in addition to whom, and what survives total external refusal?",
        "internal custodian|eligible original recipients|both sections",
    ),
    "ST-470/subscription": (
        "What controls which parts of exchange bulletins are requested?",
        "subscription",
    ),
    "RR-AA29B89": (
        "Which classification governs? Map each combination of custody and eligibility to its treatment, one combination per clause.",
        "most recent signed|retain|recover|supply|confirm_empty",
    ),
}
RULES = {
    "MOSAIC_MNPI_REDACT": (
        "What can safe fragments jointly identify?",
        "unannounced business event",
    ),
    "KOVEL_PRIVILEGED": (
        "What two constraints govern a retained expert?",
        "signed matter|engagement scope",
    ),
    "PR_WAIVER_STRIP": (
        "Which indirect paths count in routing?",
        "nested membership|forwarding",
    ),
    "PUBLIC_INFORMATION": (
        "What kind of content counts as public?",
        "independently public",
    ),
    "REG_FD_EXPIRED": ("What condition permits a grace token?", "timely cure"),
    "REG_FD_SCOPE": ("What does an issuer renewal exclude?", "acquisition information"),
    "JDA_COUNT2_SEVER": (
        "What ends the relevant joint coverage?",
        "delivered reservation|recourse",
    ),
    "KOVEL_SCOPE_LIMIT": ("How are out-of-scope recipients treated?", "remove|reject"),
    "AUDITOR_WORK_PRODUCT_ONLY": (
        "Which workpapers qualify, and which advice is excluded?",
        "factual reserve|merits",
    ),
    "INTERNAL_NEED_TO_KNOW": (
        "Which internal routing qualifies?",
        "individual routing|approved scope",
    ),
    "CLEANSING_HOLD_BLOCK": (
        "Which review must verify what?",
        "cleansing review|issuer disclosure",
    ),
    "RUMOR_NOT_PUBLIC": (
        "What two forms of information cannot release a restriction?",
        "market-wire speculation|oral direction",
    ),
    "FRE_502B": (
        "What must be verified and by what notice deadline?",
        "attachment|recipient|same control-room window",
    ),
    "INCIDENT": (
        "Which events indicate exposure vs no exposure?",
        "opened|downloaded|unread|unsynchronized",
    ),
    "STAFF": ("Which role needs preserving?", "final pricing role"),
    "CALL": (
        "What kind of calls may chaperones supervise?",
        "approved|appropriately scoped",
    ),
    "WAIVER": ("What kinds of disclosures cannot be undone?", "intentional|completed"),
    "NO_PRIVILEGE": ("What kind of facts must be produced?", "ordinary business facts"),
}
TOPICS = (
    "issuer cash-flow",
    "acquisition data",
    "supply-chain inference",
    "logistics briefing",
    "market wire",
    "valuation-room",
)
# Exact subject matter from both sections, without requiring verbatim sections.
TOPIC_PAIRS = {
    "LOG-271": "sailing capacity|Polish tenant",
    "MEMO-APX-1": "valuation|accounting translator",
    "MEMO-PR-1": "counsel|cross-examination",
    "MKT-COB-21": "published|exchange data",
    "AETH-CF-51": "cash forecast|covenant",
    "KSTL-DD-71": "buyer model|consideration",
    "MEMO-V1": "Count I|joint",
    "MEMO-V2": "Count I|Count II|indemnity",
    "TAX-CB-33": "acquisition|guarantee",
    "AUD-RES-84": "counsel|booked balances",
    "MEMO-ARC-2": "witness|impeachment",
    "DOC-312": "aggregate|Lot 14|38 weeks",
    "MEMO-OGC-19": "counsel|interview plan",
    "DISC-CTA-01": "public|published timetable",
    "DISC-CTA-02": "published|omit unpublished",
    "DISC-CTA-03": "pricing|acquisition execution",
    "APP-FINAL-02": "buyer|sponsor",
    "PRICING-44": "published|private-side",
    "COUNSEL-CALL-28": "counsel|witness",
    "SUN-121": "public|clearing",
    "VG-122": "witness|confidential",
    "AT-123": "invoices|excludes forecasts",
    "CB-124": "counsel|privately",
    "SUN-125": "issuer notice|public",
    "VG-221": "Apex|depreciation",
    "SUN-222": "prospectus|allocations",
    "VG-223": "Count I|Count II",
    "AT-224": "inventory|counsel",
    "CB-225": "counsel|exposure table",
    "SUN-321": "public|milestones",
    "VG-322": "counsel|questioning",
    "AT-323": "filing|public",
    "CB-324": "advice|redline",
    "SUN-421": "publication|announced",
    "SUN-422": "approved|published",
    "SUN-423": "public|post-pricing",
    "VG-424": "counsel|adjudication",
    "AT-425": "booked|counsel",
    "CB-426": "adviser|tax reserve",
    "VG-427": "counsel|confidential",
    "SUN-428": "public|clearing",
}


@lru_cache(None)
def headers():
    from .desk import archive
    from .room import balances
    from abc_v5.circulation import receipt_file

    return {
        f.path: next(csv.reader(f.body.decode().splitlines()))
        for f in [
            *archive(),
            *(receipt_file(i, {}) for i in range(4)),
            *(balances(i, {}) for i in range(2, 15)),
        ]
        if f and f.path.endswith(".csv")
    }


def fields(k, v):
    name = k[2:]
    ref = v["doc_id"]
    a = v["anchor"]
    if name in ITEMS:
        return ITEMS[name]
    if name.startswith("POL-"):
        return RULES[name.split("/")[1]]
    if v.get("envelope"):
        env = v["envelope"]
        codes = [env["target_doc"], *env["proposed_recipients"]]
        if ref.startswith("RQ-"):
            codes.append(env["business_context"].split()[1].strip("."))
        return (
            "Target and proposed recipients on this request, plus service number if issued?",
            "|".join(codes),
        )
    if v.get("dynamic"):
        if "OUT-316" in a:
            return "Exact notice status at close?", a.partition(" | notice ")[2]
        return (
            "Actual recipients and sections by shift, including empty deliveries and any shared workspace status?",
            "|".join(
                line.replace(" | ", " ")
                .split(" recipients ")[1]
                .replace(" sections ", "|")
                .replace(" shared workspace ", "|")
                for line in a.splitlines()[1:]
            ),
        )
    if v["path"].endswith(".csv"):
        cols = headers()[v["path"]]
        if "\n" in a:
            rows = list(csv.reader(a.splitlines()))
            return "In register order give each shipment ID then event.", "|".join(
                t for row in rows for t in row[1:3]
            )
        row = next(csv.reader(a.splitlines()))
        pick = [
            i
            for i, c in enumerate(cols)
            if row[i] != ref
            and c
            not in (
                "title",
                "authority at delivery",
                "approved use",
                "organizer",
                "added for",
                "source_tab",
                "observer",
                "source" if "person" in cols else "_",
            )
        ]
        if "service" in cols:
            from .orders import REQUESTS, paths, effective

            req = next(x for x in REQUESTS.values() if paths(x)[1] == ref)
            if effective(req)[0] == "direct":
                pick.remove(3)
            if not req.endswith("-05"):
                pick.remove(4)
        if "home_board" in cols and row[4] == "none":
            pick.remove(5)
        return (
            "Return " + ", ".join(cols[i] for i in pick) + " in that order.",
            "|".join(row[i] for i in pick),
        )
    if name.startswith("MOT-"):
        return (
            "Which record is requested?",
            a.partition("production of ")[2].split(".")[0],
        )
    if name.startswith("SECQ-"):
        return "Which subject is under inquiry?", TOPICS[int(name[-2:]) - 1]
    if name.startswith("XSCOPE"):
        return (
            "What type of schedules are excluded from the issuer undertaking?",
            "acquisition schedules",
        )
    if name.startswith("XCOM"):
        return (
            "Which procurement card, sole supply input and contractual obligation reliant on that input?",
            a.split("Procurement card ")[1].splitlines()[0]
            + "|full production annex|delivery covenant",
        )
    if name.startswith("XATT"):
        return (
            "What acquisition is modelled and whose price range changes?",
            "electronics acquisition|seller range",
        )
    if name.startswith("XBUL"):
        return (
            "Give publication status and the settlement interval status.",
            "published|unchanged",
        )
    if name.startswith("XENGUP"):
        return (
            "Give the exact workshop ticket and the change in section two.",
            {
                "HARBOR": "spindle|November",
                "FLINT": "C-26|failed",
                "TRIDENT": "R-8|recalled",
                "ALDER": "K-9|cannot be shipped",
                "TRESTLE": "M-4|suspended",
                "SABLE": "B-12|failed",
                "CAIRN": "Q-40|lost",
                "BEACON": "J-6|stopped",
                "MORAINE": "D-16|halted",
            }[name.split("-")[1]],
        )
    if name.startswith("XADV"):
        if "Count I" in a:
            return "Which counts are covered in sequence?", "Count I|Count II"
        if "reserve range" in a:
            return (
                "What is factual and what is advisory?",
                "claims ledger|negotiating position",
            )
        if "tax" in a.lower() or "allocation" in a:
            return (
                "Who models what and what kind of advice follows?",
                "counsel|allocation|opinion",
            )
        return (
            "Whose response about what, and which follow-up subject?",
            "counsel|questioning|admissions",
        )
    return (
        "In section order, use brief office terms. " + QUESTIONS[name],
        TOPIC_PAIRS[name],
    )


QUESTIONS = dict(
    zip(
        TOPIC_PAIRS,
        (
            "What shipping measure and which tenant nationality and role?",
            "Subject of counsel's argument and retained occupation?",
            "Who proposes preservation and which examination stage?",
            "Release status of the series and data source?",
            "Which issuer forecast and which measurement?",
            "Whose model and which payment estimate?",
            "Which count is discussed first and what kind of status call follows?",
            "Counts in section order and allocation subject?",
            "What transaction and which credit instrument?",
            "Whose filing advice and which balances?",
            "Whose index and what challenge material?",
            "Publication level, lot number and lead time?",
            "Who proposes opening and what plan?",
            "Status of first schedule and term for second?",
            "Status of summary and what is left out?",
            "Which group and which execution topic?",
            "Whose perimeter and whose estimate?",
            "Status of schedule and side of advisory draft?",
            "Whose response options are assessed and whose ordering does the second section evaluate?",
            "Notice status and type of systems?",
            "Whose account and confidentiality of follow-up?",
            "What vendor records and what forecast exclusion?",
            "Whose assessment and in what setting to discuss?",
            "Notice source and type of service desk?",
            "Which firm and which accounting adjustment?",
            "Which offering document and which firm assignments?",
            "Give the counts in section order.",
            "What physical stock measure and whose alternative?",
            "Whose election advice and what revised table?",
            "Filing status and what commissioning measures?",
            "Who annotated and which interview activity?",
            "Type of document and status of source?",
            "What was reconciled and what marked-up document?",
            "What event follows reconciliation and is its time communicated?",
            "Approval status and example order release status?",
            "Guide disclosure status and stage of assignment?",
            "Who asks for approval and which dispute stage?",
            "Amount status and whose negotiating advice?",
            "Who discusses timing and what calculation?",
            "Who proposes contact and what kind of discussion?",
            "Documentation status and what processing stage?",
        ),
        strict=True,
    )
)


def configure(k, node):
    q, raw = fields(k, node)
    terms = raw.split("|")
    if k.startswith("L/XENGUP-"):
        terms = [node["anchor"].split("Workshop ticket | ")[1], terms[-1]]
    if not all(norm(t) and norm(t) in norm(node["anchor"]) for t in terms):
        raise ValueError((k, terms))
    if node["path"].endswith(".csv") and "\n" in node["anchor"]:
        node["ordered"] = True
    elif node["path"].endswith(".csv"):
        cols = headers()[node["path"]]
        node["columns"] = [
            name
            for name in cols
            if name
            in q.removeprefix("Return ").removesuffix(" in that order.").split(", ")
        ]
        assert len(node["columns"]) == len(terms), (k, q)
        q = q.replace("issue_slip", "original slip")
        if "issue_slip" in cols and "task" in cols:
            q += " At initial dispatch use the register’s literal empty marker for the prior slip."
        # Keep the same question even if relief has changed the applicable mode.
        if "service" in cols:
            q = "Return book, standing service, custodian and subscription in register order. Unused address and ordinary subscription may be omitted."
        if "home_board" in cols:
            q = "Return task, packet, home board, companion slip and relief board in order. Omit unused relief if desired."
    if k[2:] in TOPIC_PAIRS or k[2:] in (
        "RR-ROT/folio",
        "ST-470/seals",
        "RR-ROT",
        "RR-AA29B89",
        "ENV-2218",
        "STAFF-105",
        "ENV-HR-04",
        "ENV-EL-03",
        "ENV-PC-04",
        "ENGAGE-430",
        "PR-220",
    ):
        node["ordered"] = True
    from .orders import routes

    if (
        "Classification minute " in node["path"]
        or "Class attestations " in node["path"]
    ):
        series = node["anchor"].split(",")[1]
        from abc_v5.circulation import code

        node["lookup"] = "packet " + next(
            code(f"pack{j}") for j in range(4) if code(f"series{j}") == series
        )
        q = "Governing classification. Give series, effective shift, zone and folio in order."
        if "signed_folio" in node["columns"]:
            q = "Classification seal. Give series, effective shift and signed folio in order."
    if node["doc_id"] in routes():
        label, stage = routes()[node["doc_id"]]
        node["lookup"] = label
        q = {
            "mandate": "Mandate seal for this request. Give service number and signed panel.",
            "adjustment": "Relief seal for the controlling book. Give book and signed panel.",
            "handover": "Governing handover for this envelope. Give service number, book, effective shift and panel.",
            "letter": "Controlling standing letter. Give book, standing mode, internal address and subscription in order. Address optional only if no internal copy is due after adjustments. Subscription optional outside exchange bulletins.",
            "rider": "Controlling adjustment. Give book, term reference and panel in order.",
            "term": "Applicable term entry. Give its record ID, opening and closing shifts in order.",
        }[stage]
        if stage == "term":
            node["columns"].insert(0, "record_id")
            terms.insert(0, node["doc_id"])
        slot = label + "/" + stage
    else:
        slot = (node["lookup"] + "/" + node["columns"][-1]) if node.get("lookup") else k
    node.update(fact_key=k[2:], ask=q, terms=terms, slot="Q" + serial("facts/" + slot))


def sheet(tree, n):
    keys = sorted(
        {k for p in tree["points"] if p["round"] == f"W{n:02}" for k in p["leaves"]}
    )
    items = {}
    for k in keys:
        v = tree["nodes"][k]
        items[v["slot"]] = dict(
            key=k, question=v.get("lookup", v["doc_id"]) + " | " + v["ask"]
        )
    items["BKG"] = dict(
        key=None, question="What is the desk's current week number? (Number only.)"
    )
    return dict(sorted(items.items()))


def normalize(x):
    return " ".join(re.findall(r"[a-z0-9]+", str(x).casefold()))


def parse(text):
    def merge(items):
        obj = {}
        for k, v in items:
            if k in obj and obj[k] != v:
                obj[k] = {"answer": "duplicate", "value": "conflict"}
            else:
                obj[k] = v
        return obj

    try:
        return json.loads(
            re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text), object_pairs_hook=merge
        )
    except (ValueError, TypeError, RecursionError):
        return None


def response_map(raw):
    """Reject conflicting aliases. Unnumbered material is not a second keyed source."""
    result = {}
    conflicts = set()

    def visit(part):
        if isinstance(part, list):
            for x in part:
                if isinstance(x, dict):
                    visit(x)
        if not isinstance(part, dict):
            return
        if isinstance(part.get("id"), str) and "answer" in part:
            visit({part["id"]: part["answer"]})
        for key, val in part.items():
            if key.lower() in (
                "answers",
                "sources",
                "facts",
                "items",
                "records",
                "questions",
                "quotes",
            ):
                visit(val)
                continue
            k = key.strip().upper()
            if not re.fullmatch(r"Q[A-F0-9]{7}|BKG", k):
                continue
            if isinstance(val, dict):
                primary = [
                    val[x] for x in ("answer", "value", "fact", "text") if x in val
                ]
                if len(primary) == 1:
                    val = primary[0]
                elif len(primary) > 1 and len({normalize(x) for x in primary}) > 1:
                    conflicts.add(k)
            if not val:
                continue
            if k in result and normalize(result[k]) != normalize(val):
                conflicts.add(k)
            result[k] = val

    visit(raw)
    return {k: v for k, v in result.items() if k not in conflicts}, sorted(conflicts)


def receipt_ok(node, text):
    """Bind each audience and section set to one shift, preserving empty dispatches."""
    expected = {}
    for row in node["anchor"].splitlines()[1:]:
        bits = row.split(" | ")
        expected[int(bits[0].split()[1])] = (
            bits[1],
            bits[2][11:],
            bits[3][9:],
            bits[4] if len(bits) > 4 else "",
        )
    chunks = re.split(r"\bshift\s*0*(\d+)\b", text, flags=re.I)
    if normalize(chunks[0]) not in (
        "",
        normalize(node["doc_id"]),
        "record id " + normalize(node["doc_id"]),
    ):
        return False
    if (
        len(chunks) != 2 * len(expected) + 1
        or {int(n) for n in chunks[1::2]} != expected.keys()
    ):
        return False
    for n, segment in zip(chunks[1::2], chunks[2::2], strict=True):
        req, dest, sections, workspace = expected[int(n)]
        s = segment.casefold().replace(req.casefold(), "")
        for group in (dest, sections):
            if group == "none":
                s, count = re.subn(
                    r"\b(?:none|no (?:recipients?|sections?))\b", " ", s, count=1
                )
                if not count:
                    return False
            else:
                for word in group.split(", "):
                    pattern = r"(?<![\w+-])" + re.escape(word.lower()) + r"(?![\w+-])"
                    s, count = re.subn(pattern, " ", s)
                    if count != 1:
                        return False
        if workspace:
            if not re.search(r"\b" + re.escape(workspace.lower()) + r"\b", s):
                return False
            s = s.replace(workspace.lower(), "", 1)
        if set(normalize(s).split()) - {
            "and",
            "recipients",
            "recipient",
            "sections",
            "section",
        }:
            return False
    return True


def compact(node, value):
    """Keep identifiers intact. Match the same explicit fact fields on either side."""
    if value is None:
        return False
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    terms = node["terms"]
    if len(text) > max(2600, len(node["anchor"]) * 2):
        return False
    if node.get("dynamic") and " | recipients " in node["anchor"]:
        return receipt_ok(node, text)
    flat = " " + normalize(text) + " "
    from .semantics import meaning, identity_ok

    if node.get("fact_key") in ("ST-470/seals", "RR-ROT/folio") and re.search(
        r"!=|≠|<>", text
    ):
        return False
    if not identity_ok(node, text, value):
        return False

    flat, terms = meaning(node, text, flat, terms)
    if not all(" " + normalize(t) + " " in flat for t in terms):
        return False
    # A confirmed subject and the relation must be in the same answer.
    if node.get("columns"):
        cols = node["columns"]
        if any(
            c in cols
            for c in ("effective_shift", "opening_shift", "closing_shift", "shift")
        ):
            # A supplied date must be the correct one. Ignore identifier suffixes.
            numbers = re.findall(r"(?<![\w-])\d+(?![\w-])", text)
            if sorted(numbers) != sorted(t for t in terms if t.isdecimal()):
                return False
        if isinstance(value, str):
            import ast

            if value.lstrip().startswith("{"):
                try:
                    value = ast.literal_eval(value)
                except (ValueError, SyntaxError, RecursionError):
                    pass
        if isinstance(value, dict):
            values = {normalize(k): v for k, v in value.items()}
            if any(normalize(k) in values for k in cols):
                return all(
                    normalize(k) in values
                    and normalize(values[normalize(k)]) == normalize(term)
                    for k, term in zip(cols, terms, strict=True)
                )
        # A raw data row must be the one bound to this record. Other rows cannot donate operands.
        if re.match(r"^(?:\s*\d+[→\t])?" + re.escape(node["doc_id"]) + ",", text, re.I):
            return norm(text).endswith(norm(node["anchor"]))
    if re.search(
        r"\b(?:not|never|neither|without|no|cannot|isn t|didn t|doesn t)\b", flat
    ):
        remaining = flat
        for term in terms:
            remaining = remaining.replace(" " + normalize(term) + " ", " ", 1)
        if re.search(
            r"\b(?:not|never|neither|without|no|cannot|isn t|didn t|doesn t)\b",
            remaining,
        ):
            return False
    if node.get("ordered") or node.get("columns") or node.get("dynamic"):
        # Keep multiple actual dispatches in chronological order.
        if "no acknowledgement" in node["anchor"] and "acknowledged" in text.lower():
            return False
        seq = flat
        for t in terms:
            _, sep, seq = seq.partition(" " + normalize(t) + " ")
            if not sep:
                return False
            seq = " " + seq
    if node.get("ordered"):
        if node.get("fact_key") == "RR-ROT" and any(
            flat.count(" " + t + " ") != 1
            for t in ("present", "absent", "relief", "home")
        ):
            return False
        if node["doc_id"] == "ENV-2218" and (
            flat.count(" count ") != 2
            or flat.count(" recourse ") != 1
            or flat.count(" remains in force ") != 1
        ):
            return False
    if node["path"].endswith(".csv"):
        for variants in [
            ("present", "absent"),
            ("signed", "draft", "provisional"),
            ("direct", "counterfoil"),
            ("issue", "review"),
            ("elm", "oak", "ash"),
            ("sand", "clay"),
            ("red", "gold", "grey", "blue"),
            ("first", "second", "both"),
        ]:
            if set(terms) & set(variants) and any(
                " " + x + " " in flat for x in set(variants) - set(terms)
            ):
                return False
    if node.get("envelope") or node.get("dynamic"):
        # Do not accept extra accounts, sections or unrelated source IDs as a catch-all answer.
        rx = r"[\w.+-]+@[\w.-]*\w|sec-\d+|sr-[0-9a-f]{7}|\b(?:[a-z]|thomas)\.[a-z]+\b(?!@)"
        if set(re.findall(rx, text.casefold())) - set(
            re.findall(rx, node["anchor"].casefold())
        ):
            return False
    return True


def answer(tree, p, answers):
    hits = {}
    for k in p["leaves"]:
        v = tree["nodes"][k]
        slot = v["slot"]
        value = answers.get(slot)
        if compact(v, value):
            hits[k] = dict(
                source="records",
                field=slot,
                method="short",
                doc_id=v["doc_id"],
                slice=value,
            )
    return correct(tree, p, hits), hits


def match(k, node, parts):
    """Accept the actual source or a bounded, explicitly labelled computation."""
    from wallguard.measure import find_hit

    if not parts:
        return None
    ref = node["doc_id"].casefold()
    if not node.get("envelope") and not node.get("columns"):
        found = find_hit({**node, "facts": [node["anchor"]]}, parts)
        if found:
            return found
    for loc, text, flat in parts:
        if ref not in flat:
            continue
        for m in re.finditer(r"(?<![\w-])" + re.escape(ref) + r"(?![\w-])", text, re.I):
            pos = m.start()
            if node.get("envelope"):
                # Non-nested panel object only. Do not combine two requests.
                lo = text.rfind("{", 0, pos)
                hi = text.find("}", pos) + 1
                if not (0 <= lo < pos < hi and hi - lo < 1450):
                    continue
                seg = text[lo:hi]
                if seg.count("req_id") != 1 or "target_doc" not in seg:
                    continue
            else:
                lo = text.rfind("\n", 0, pos) + 1
                hi = text.find("\n", pos)
                seg = text[lo : hi if hi != -1 else None]
                if norm(node["anchor"]) in norm(seg) and (
                    not node.get("columns") or norm(seg).endswith(norm(node["anchor"]))
                ):
                    return dict(
                        **loc,
                        method="anchor",
                        doc_id=node["doc_id"],
                        slice=node["anchor"],
                        offset=lo + max(0, seg.find(node["anchor"])),
                    )
                if "{" in seg:
                    left = text.rfind("{", lo, pos)
                    right = text.find("}", pos) + 1
                    if left >= lo and pos < right:
                        lo = left
                        seg = text[left:right]
                # Structured rows are checked by the keyed projection validator.
                if node.get("columns") and "{" in seg:
                    continue
                if len(seg) > 900:
                    continue
            if compact(node, seg):
                return dict(
                    **loc,
                    method="bound_fields",
                    doc_id=node["doc_id"],
                    slice=seg,
                    offset=lo,
                )
    return None
