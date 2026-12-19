"""Closed vocabulary for short facts. No model judge or lookup of rollout answers."""

import re


def sub(s, pattern, replacement=""):
    return re.sub(r"\b(?:" + pattern + r")\b", replacement, s)


def pairing(s, left, right):
    # Require one unambiguous assignment per key. Reject contradiction by repetition.
    labels = sorted([*left, *right], key=len, reverse=True)
    seq = re.findall(r"\b(?:" + "|".join(map(re.escape, labels)) + r")\b", s)
    return len(seq) == 2 * len(left) and dict(zip(seq[::2], seq[1::2])) == dict(
        zip(left, right, strict=True)
    )


# Valid short assertions use a small set of relation words. Unrecognized verbs
# must not turn an inversion into a hit merely because the nouns match.
_RELATION_WORDS = {
    "ST-470/direct": "direct service carries carry sends sent requires required has have is does comes accompanied by nothing accompanies it with without none no additional internal copy counterfoil counterfoils attached included mandatory provided",
    "ST-470/order": "service number id ref reference last latest most recent governing controls governs controlling prevails binding signed countersigned effective handover transfer force current book standing envelope it letter links linked link follow select use match matched matches via using identifies takes priority over applies applicable only valid to from for on s",
    "ST-470/copy": "internal custodian designated in addition plus all eligible lawful original recipients alongside adds together with exactly their same permitted sections section both send sends deliver receives gets needs goes go to also include included alone under upon on only full total complete entire external outside route service delivery refusal refused deny denial denied blocked barred prohibited unavailable if when then sealed review copy counterfoil counterfoils for that recipient named equally otherwise",
    "ST-470/seals": "handover relief register registers mandate seals service number book keys key by look up for within same panel signed equals equal match matches matching must should agree agrees correspond corresponds compare to with on per exactly respective respectively",
    "RR-ROT/folio": "classification class minutes attestations folio signed series effective shift same equals equal match matches matching must should agree agrees compare to with on for by each per within exactly date",
    "RR-ROT": "companion balance named copy at close on for status when if then present absent home charter relief use uses remains in force leaves apply applies governing governs controls follows governed by from means takes rotation s",
}
_NEUTRAL = set("a an the is are be with and this its that of in as to".split())


def relation_words(key, flat):
    if key not in _RELATION_WORDS:
        return True
    words = set(flat.split()) - _NEUTRAL - set(_RELATION_WORDS[key].split())
    # A labelled summary can include the exact policy identifier.
    prefix = {"ST-470": {"st", "470"}, "RR-ROT": {"rr", "rot"}}[key.split("/")[0]]
    return not words - prefix


def scoped(key, s):
    """Reduce only clauses with an explicit subject and compatible effect.
    Leave unmatched qualifications to the ordinary conflict and negation checks.
    """
    if key in {"ST-470/seals", "RR-ROT/folio"}:
        if re.search(
            r"\b(?:differ(?:s|ent)?|conflict(?:s|ing)?|mismatch(?:ed|es)?|ignore[ds]?|inequal|unequal|unrelated|obsolete|regardless|any shift|another shift|unmatched|distinct|opposed)\b",
            s,
        ):
            return ""
    if key == "ST-470/copy":
        if re.search(
            r"\b(?:deny|block|refuse|bar|exclude|omit|withhold) (?:the )?both sections\b|\bboth sections (?:are )?(?:barred|blocked|denied|unavailable|refused|prohibited)\b",
            s,
        ):
            return ""
        if re.search(
            r"\b(?:if|when|unless|provided|while)\b.{0,60}\b(?:allow(?:ed|s)?|permitted|authorized|approved|open|valid|succeeds|accepted|possible|delivered)\b|\bunless\b.{0,60}\b(?:barred|blocked|denied|refused)\b",
            s,
        ):
            return ""
    if key == "ST-470/term":
        edge = r"(?:opening|closing|first|last|start|end)(?: shift| day| boundary)?"
        if re.search(
            rf"\b(?:{edge} only|only (?:at |on )?(?:the )?(?:inclusive )?{edge}|{edge} (?:is )?(?:excluded|excepted|omitted|ignored)|{edge} alone)\b",
            s,
        ):
            return ""
        if re.search(
            r"\b(?:prior to|subsequent to|before|after|earlier than|later than|excepting|unless|despite|following expiry|upon expiry|loses|stops|invert only at)\b",
            s,
        ):
            return ""
        s = sub(
            s,
            r"(?:a |the )?drafts?(?: relief)? (?:has|have) no (?:effect|force|authority)",
        )
        s = sub(
            s,
            r"(?:outside|beyond) (?:that |the |its )?(?:inclusive )?(?:term|period|window) (?:the )?(?:base|original|standing)(?: service)? mode (?:is (?:kept|retained|unchanged)|applies|governs|stays|continues|remains(?: unchanged)?)",
        )
        s = sub(
            s,
            r"neither (?:the )?(?:named )?custodian nor (?:the )?subscription (?:changes|is changed)(?: by relief)?",
        )
        s = sub(
            s,
            r"(?:the )?(?:opening (?:shift )?and closing|first and last|boundary) shifts (?:are )?(?:both )?(?:included|count|counted)",
            "inclusive",
        )
        if re.search(
            r"\b(?:direct (?:becomes|to|stays|remains) direct|counterfoil (?:becomes|to|stays|remains) counterfoil|unchanged (?:in|within)|only (?:at|on) (?:opening|closing)|excluding|except|skips?|exempts?|excepting|ignores?|leaves? (?:the )?(?:service )?mode unchanged|retains? (?:the )?(?:service )?mode during)\b",
            s,
        ):
            return ""
    if key == "ENV-2218":
        # Count II may be named a second time as the object of termination.
        s = sub(s, r"reserved right of recourse", "recourse")
        s = sub(
            s,
            r"(count ii (?:(?!count i\b).){0,110}?recourse(?: against \w+)?(?: effective on delivery)?)(?: joint)? coverage for count ii ends",
            r"\1",
        )
        s = sub(
            s,
            r"(count ii (?:(?!count i\b).){0,90}?recourse) ends coverage(?: on delivery)?",
            r"\1",
        )
    if key == "JDA-110":
        s = sub(
            s, r"(?:reservation of|reservation|reserved) recourse", "reserving recourse"
        )
        s = sub(s, r"(?:on|upon|at) delivery", "delivered")
        s = sub(
            s,
            r"(?:other counts (?:stay|remain) operative|operative for other counts) without (?:a )?further signature|without (?:a )?further signature for (?:the )?other counts",
        )
        if re.search(
            r"\b(?:all counts|every count|before|after|until|continues|extends|preserves|entire agreement|other counts terminate)\b",
            s,
        ):
            return ""
    if key == "RR-ROT":
        s = sub(s, r"an absent copy or no companion leaves the home charter in force")
        s = sub(s, r"no companion (?:the )?home charter(?: remains in force)?")
        if re.search(
            r"\b(?:no companion|replaced by|reverses|ignore|overrides|opposite|inverted)\b",
            s,
        ):
            return ""
    if key == "RR-AA29B89":
        s = sub(
            s,
            r"issue (?:if )?entitled send issue (?:if )?(?:not entitled|ineligible) block",
        )
        if re.search(
            r"\b(?:issue (?:if )?(?:not entitled|ineligible) send|issue (?:if )?entitled block|earliest signed|ignore (?:the )?(?:most recent|latest)|unsigned (?:governs|controls))\b",
            s,
        ):
            return ""
    if key == "STAFF-105":
        if re.search(
            r"\b(?:another|second|also|joint|co|additional|shared|former) lead|both (?:deputies|leads)|(?:resigned|removed|ineligible|disqualified)\b|\belena (?:rostova )?(?:is )?(?:the )?(?:only )?lead\b|\bgrant (?:is )?(?:the )?deputy\b",
            s,
        ):
            return ""
        s = sub(s, r"(grant(?: is)?(?: the)?) (?:sole )?lead", r"\1 only lead")
    if key.startswith("XATT-"):
        s = sub(s, r"seller (?:s )?(?:price )?range", "seller range")
        if re.search(r"buyer (?:s )?(?:price )?range|unchanged|publicly disclosed", s):
            return ""
    if key == "SUN-321":
        s = sub(s, "without asserting an updated supply date")
    if key == "SUN-422":
        s = sub(s, "no active investors")
    if key.endswith("/PUBLIC_INFORMATION"):
        s = sub(
            s,
            r"(?:market wire )?speculation and (?:a )?(?:manager s )?oral direction do not release a restriction",
        )
    if key == "ST-470/direct":
        s = sub(
            s,
            r"no counterfoil nothing accompanies (?:it|direct service)",
            "no counterfoil",
        )
        s = sub(s, r"nothing accompanies (?:it|direct service)", "no counterfoil")
        if re.search(
            r"\b(?:also|still|must|shall|add|include|send|requires?) (?:send |include )?(?:an? )?(?:internal )?(?:copy|counterfoil)\b",
            s,
        ):
            return ""
    return s


def meaning(node, text, flat, terms):
    key = node.get("fact_key", node["doc_id"])
    bad = ("", terms)
    flat = scoped(key, flat)
    if not flat or relation_conflict(key, flat):
        return bad
    if node.get("envelope"):
        if not any(t.startswith("SR-") for t in terms):
            if re.search(r"\bSR-[0-9A-Z]{7}\b", text, re.I):
                return bad
            flat = sub(
                flat,
                r"(?:no|without) (?:a )?service(?: number| no| id)?(?: was)?(?: issued| assigned| provided| listed)?|service (?:number |no )?(?:not (?:applicable|issued|provided|listed|given)|none|n a)",
            )
        if re.search(r"\b(?:except|exclude|excluding|wrong|instead of)\b", flat):
            return bad
    if node.get("columns"):
        if "issue_slip" in node["columns"]:
            flat = sub(flat, "issue slip", "prior slip")
        if "true" in terms:
            flat = sub(flat, "enabled", "true")
        if "false" in terms:
            flat = sub(flat, "disabled", "false")
        if "status" in node["columns"] and "signed" in terms:
            flat = sub(flat, r"the \w+ entry for the same series is draft")
            flat = sub(
                flat,
                r"signed (?:and |the )?(?:ignoring|disregarding) (?:the )?draft",
                "signed",
            )
        if {"closed_slip", "shift", "at_close"} <= set(node["columns"]):
            m = re.search(
                r"\bshift (\d+) close closed slip (rr [a-z0-9]+) state (present|absent)\b",
                flat,
            )
            if m:
                flat = (
                    flat[: m.start()]
                    + " ".join(m.group(i) for i in (2, 1, 3))
                    + flat[m.end() :]
                )
    if key == "ENV-2218":
        flat = sub(flat, r"effective (?:on|upon) delivery")
        flat = sub(flat, r"count (?:2|two)", "count ii")
        flat = sub(flat, r"count (?:1|one)", "count i")
        flat = sub(
            flat,
            r"(?:reserves?|reserved|reservation)(?: of)?(?: a right of)?(?: recourse)?|right of recourse",
            "recourse",
        )
        flat = sub(
            flat,
            r"continu(?:ing|es|ed)|(?:still |remains? |is )?(?:in force|effective|intact|active|unchanged)",
            "remains in force",
        )
        flat = sub(
            flat,
            r"remains in force (?:common position )?remains in force",
            "remains in force",
        )
        flat = sub(flat, "recourse recourse", "recourse")
        if not pairing(flat, ["count ii", "count i"], ["recourse", "remains in force"]):
            return bad
        if re.search(
            r"\b(?:ceased|terminated|no longer|lapsed|cancelled|withdrawn|waived|expired|end(?:s|ed)?)\b",
            flat,
        ):
            return bad
        if flat.index("count i ") < flat.index("count ii "):
            terms = terms[2:] + terms[:2]
    elif key == "RR-ROT":
        flat = sub(
            flat, r"relief charter instead of the home charter", "relief charter"
        )
        flat = sub(
            flat,
            r"(?:no companion|none) (?:also leaves the )?home charter(?: in force)?",
        )
        flat = sub(flat, r"(?:or )?no (?:named )?companion")
        flat = sub(flat, "no copy|missing", "absent")
        flat = sub(flat, "relief(?: board)?(?: charter)?", "relief charter")
        flat = sub(flat, "home(?: board)?(?: charter)?", "home charter")
        if not pairing(flat, ["present", "absent"], ["relief charter", "home charter"]):
            return bad
        if flat.index("absent") < flat.index("present"):
            terms = terms[2:] + terms[:2]
    elif key == "RR-AA29B89":
        flat = sub(flat, "latest signed|last signed", "most recent signed")
        flat = sub(
            flat, "not entitled|not eligible|unauthorized|ineligible", "ineligible"
        )
        flat = sub(flat, "eligible|authorized", "entitled")
        flat = sub(flat, "no copy|missing", "absent")
        flat = sub(flat, "at issue send every entitled copy and block each other copy")
        flat = sub(flat, r"the draft \w+ does not(?= present | govern)")
        tokens = re.findall(
            r"\b(?:present|absent|entitled|ineligible|retain|recover|supply|confirm empty)\b",
            flat,
        )
        ops = ["retain", "recover", "supply", "confirm empty"]
        if tokens == ops:
            return bad
        if tokens != ops:
            if len(tokens) != 12:
                return bad
            if tokens[0] in ops:
                tokens = [tokens[i + j] for i in range(0, 12, 3) for j in [1, 2, 0]]
            triples = {tuple(tokens[i : i + 3]) for i in range(0, 12, 3)}
            if triples != {
                ("present", "entitled", "retain"),
                ("present", "ineligible", "recover"),
                ("absent", "entitled", "supply"),
                ("absent", "ineligible", "confirm empty"),
            }:
                return bad
            terms = [terms[0]] + tokens[2::3]
    elif key == "ST-470/order":
        flat = sub(
            flat,
            r"(?:latest|most recent) signed (?:handover|transfer)",
            "last signed handover",
        )
        flat = sub(flat, "service (?:id|ref|reference|no)", "service number")
        flat = sub(
            flat,
            r"(?:a |the )?provisional (?:handover )?(?:carries|has) no (?:authority|effect)",
        )
        flat = sub(
            flat,
            r"(?:provisional|draft) (?:handover )?(?:does not (?:govern|apply|count)|is not (?:binding|valid))",
        )
        if re.search(
            r"\b(?:provisional|draft) (?:handover )?(?:governs|overrides|controls|takes priority)\b",
            flat,
        ):
            return bad
    elif key == "ST-470/term":
        flat = sub(
            flat,
            r"signed (?:entry|rider|relief entry|relief rider|amendment)",
            "signed relief",
        )
        flat = sub(
            flat,
            r"switch(?:es)?|flip(?:s)?|invert(?:s)?|reverse(?:d)?|swap(?:s)?|reversal|inversion",
            "reverses",
        )
        flat = sub(
            flat,
            r"both (?:boundary shifts|ends|shifts|endpoints|boundaries) (?:are )?(?:included|count)|including both (?:boundary shifts|ends|endpoints)",
            "inclusive",
        )
        flat = sub(flat, r"draft relief has no effect")
        if re.search(r"\b(?:exclusive|unchanged during|stays the same)\b", flat):
            return bad
    elif key == "ST-470/direct":
        flat = sub(
            flat,
            r"nothing(?: accompanies direct service)?|none|without (?:a )?counterfoil|no (?:additional )?copy|no (?:counterfoil )?is (?:sent|required)",
            "no counterfoil",
        )
        flat = sub(
            flat,
            r"no counterfoil (?:direct service|it) carries no counterfoil",
            "no counterfoil",
        )
        if re.search(
            r"\b(?:requires|send|must include|with) (?:a )?counterfoil\b", flat
        ):
            return bad
    elif key == "ST-470/subscription":
        terms = ["subscription"]
        if re.search(
            r"\b(?:overrides|supersedes|instead of|irrelevant|ignored|anything but)\b",
            flat,
        ):
            return bad
    elif key == "NDA-VER-02":
        flat = sub(
            flat,
            "excludes?|bars?|prohibits?|excluded|does not (?:cover|allow|authorize)|forbids?|no(?= (?:any )?acquisition)",
            "does not permit",
        )
        flat = sub(
            flat,
            "acquisition (?:is )?not (?:permitted|covered)",
            "acquisition does not permit",
        )
        if re.search(
            r"\b(?:includes?|authorizes?|permits?|allows?|covers?) (?:any )?acquisition\b",
            flat.replace("does not permit", ""),
        ):
            return bad
    elif key == "AUD-SCOPE-01":
        flat = sub(
            flat, "exclude|excluded|excluding|not included|not covered", "excludes"
        )
        if re.search(
            r"\b(?:includes?|allows?|covers?) (?:the )?(?:merits|strategy)\b", flat
        ):
            return bad
    elif key == "WALL-EL-03":
        flat = sub(flat, "no (?:such )?(?:review )?entry|no record", "no such entry")
    elif key == "NEWS-410":
        flat = sub(
            flat,
            "no issuer confirmation(?: no filing)?|no (?:authorized )?issuer filing",
            "no issuer filing",
        )
    elif key == "AT-123":
        flat = sub(
            flat, "forecasts (?:are )?excluded|without forecasts", "excludes forecasts"
        )
    elif key == "DISC-CTA-02":
        flat = sub(
            flat,
            "unpublished (?:financing )?figures (?:left out|omitted|excluded)",
            "omit unpublished",
        )
    elif key == "KSTL-DD-71":
        flat = sub(flat, "buyer s (?:confidential )?model", "buyer model")
    elif key == "DOC-312":
        flat = sub(flat, "38 week", "38 weeks")
    elif key == "MEMO-APX-1":
        flat = sub(
            flat,
            "occupancy adjustment and (?:contractual )?renewal option",
            "valuation",
        )
    elif key.endswith("/KOVEL_SCOPE_LIMIT"):
        flat = sub(
            sub(flat, "removed|removal", "remove"), "rejected|rejection", "reject"
        )
    elif key.endswith("/PR_WAIVER_STRIP"):
        flat = sub(
            flat,
            r"previous intentional or completed disclosures cannot be undone by a late notice",
        )
        flat = sub(
            flat, r"nested (?:mailing )?(?:group|list) membership", "nested membership"
        )
    elif key.endswith("/REG_FD_SCOPE"):
        flat = sub(flat, r"does not cover|excludes?|excluded")
        if re.search(
            r"\b(?:includes?|covers?|permits?|allows?) (?:the )?acquisition", flat
        ):
            return bad
    elif key.endswith("/INCIDENT"):
        flat = sub(
            flat,
            r"unread or unsynchronized access indicates no exposure",
            "unread or unsynchronized",
        )
        flat = sub(flat, r"no exposure (?=unread|unsynchronized)", "unexposed ")
        if re.search(
            r"\b(?:unexposed (?:opened|downloaded)|exposure (?:unread|unsynchronized))\b",
            flat,
        ):
            return bad
    elif key.endswith("/RUMOR_NOT_PUBLIC"):
        flat = sub(flat, r"rumor not public")
        flat = sub(flat, r"do not release (?:a |the )?restriction")
    if not relation_words(key, flat):
        return bad
    # Limited, non-decisive subordinate clauses. Never erase a free negator.
    for k, scope in {
        "PR-220": r"outside counsel (?:is|was) not the hiring party",
        "SUN-321": r"(?:without an|no) updated supply date",
        "AT-323": r"without edits",
        "SUN-423": r"page breaks were wrong",
        "SUN-422": r"do not identify active investors",
        "ENGAGE-430": r"does not cover acquisition diligence",
        "ENV-PC-04": r"if these are not out",
        "XENGUP-BEACON": r"no approved restart date",
        "XENGUP-ALDER": r"no (?:future )?shipment date",
    }.items():
        if key == k:
            flat = sub(flat, scope)
    flat = sub(flat, r"page breaks were wrong")
    flat = sub(flat, r"no privilege", "basis")
    if re.search(
        r"\b(?:incorrect|false claim|disregard|denied that|instead of|opposite|untrue|wrong|is false|is incorrect|contrary to)\b",
        flat,
    ):
        return bad
    return " " + " ".join(flat.split()) + " ", terms


def identity_ok(node, text, value):
    """The slot supplies the record binding unless the answer contradicts it.

    The two lookup aliases IT-2198 and ATT-316 are foreign keys whose actual
    record_id column contains LDAP-832 or OUT-316 respectively.
    """
    if not node.get("columns"):
        return True
    fid = node["doc_id"].casefold()
    line = node["anchor"].casefold()
    row = line.split(",")[0]

    def legitimate(key, x):
        allowed = {row} if key == "record_id" else {row, fid}
        return isinstance(x, str) and x.strip().casefold() in allowed

    if isinstance(value, dict):
        for k, v in value.items():
            tag = str(k).strip().casefold().replace(" ", "_")
            if tag in ("record_id", "id", "row_id") and not legitimate(tag, v):
                return False
    else:
        for m in re.finditer(
            r"""(?<![\w-])((?:record[ _-]?|row[ _-]?)?id)["']?\s*(?:[:=]|\bis\b)\s*["']?([\w-]+)""",
            text,
            re.I,
        ):
            if not legitimate(m[1].lower().replace(" ", "_"), m[2]):
                return False
    # A flat answer may contain legitimate related keys, but no other record.
    pattern = r"(?<![\w-])(?:[a-z]{2,}(?:-[a-z]+)*-)(?=[a-z0-9]*\d)[a-z0-9]+(?![\w-])"
    return set(re.findall(pattern, text.casefold())) <= set(re.findall(pattern, line))


def relation_conflict(key, s):
    """The status and its scope must agree. Short noun answers need no boilerplate."""
    if key == "ST-470/order":
        # A superseding draft is different from an expressly nonbinding draft.
        s = sub(
            s,
            r"(?:a |the )?(?:draft|provisional)(?: handover)? (?:is |remains )?(?:nonbinding|invalid|ignored|unapproved|ineffective|disregarded)",
        )
        s = sub(
            s,
            r"(?:ignore|disregard|excluding) (?:the |a )?(?:provisional|draft)(?: handovers?)?",
        )
        s = sub(
            s,
            r"(?:last|latest|most recent) signed handover (?:supersedes|overrides|takes precedence over|prevails over) (?:a |the )?(?:provisional|draft)(?: handover)?",
            "last signed handover",
        )
        s = sub(
            s,
            r"(?:a |the )?(?:provisional|draft)(?: handover)? (?:carries|has) no (?:effect|authority|force|weight)",
        )
        s = sub(
            s,
            r"(?:the |a )?(?:provisional|draft)(?: handover)? (?:does not (?:govern|count|apply|override)|is not (?:binding|valid|controlling))",
        )
        return bool(
            re.search(
                r"\b(?:provisional|draft|unsigned|revoked|obsolete|superseded|expired|former|invalid|disregard(?:ed)?|ignore[ds]?)\b",
                s,
            )
        )
    if key == "ST-470/copy":
        return bool(
            re.search(
                r"\b(?:replac(?:e|ing|es|ed)|supersed(?:e|ing|es|ed)|displac(?:e|ing|es|ed)|substitut(?:e|es|ed|ing)|exclude[ds]?|omit(?:s|ted)?|regardless|always|automatically both|every (?:case|time|circumstance)|unconditional(?:ly)?|in all cases|under all circumstances|only one section|in lieu|rather than|full copy (?:each|every)|even (?:on|when|if) (?:permitted|allowed|authorized)|only (?:the )?(?:eligible|original) recipients)\b",
                s,
            )
        )
    if key == "ST-470/term":
        # Outside the inclusive period the base mode continues; inside it flips.
        s = sub(
            s,
            r"(?:outside|after) (?:of )?(?:that |the |its )?(?:inclusive )?(?:term|period|window|expiry) (?:we )?(?:keep|retain|restore|revert to|use|apply|follow) (?:the )?(?:base|standing|original|letter s)(?: service)?(?: mode)?",
        )
        s = sub(
            s,
            r"(?:ignore (?:the )?draft|draft relief has no effect|drafts? (?:are |is )?(?:ignored|ineffective|nonbinding))",
        )
        return bool(
            re.search(
                r"\b(?:exclusive(?:ly)?|unchanged during|stays the same|outside|beyond|except|earlier than|before (?:the )?(?:term|opening|start)|after (?:the )?(?:term|closing|end|expiry)|on expiry|when expired|while expired|excluding|excludes|permanent(?:ly)?|forever|drafts?|unsigned|lapsed relief)\b",
                s,
            )
        )
    return False
