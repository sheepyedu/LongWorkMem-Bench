"""Deterministic replay of the frozen Meridian office. Rubric lives only on the host."""

from decimal import Decimal
import hashlib
import json
import re
from collections import defaultdict
from . import forecast
from .adjudication import (
    assess,
    cite,
    claims,
    decimal_value,
    inherited_debt,
    key,
    money,
    same_conclusion,
    same_duty,
)
from .evidence import petition_facts
from .pair_evidence import discriminates
from .cases import (
    SCORING,
    AUDITS,
    BY_ID,
    DISCLOSURES,
    ENTRIES,
    LABS,
    PAIR_FEATURES,
    RATES,
    at,
    sku,
)
from .comparisons import CROSS, adjustment
from .ledger import encoded, issued
from .catalogue import catalogue

GROUPS = {
    "precedent": 24,
    "memory": 24,
    "audit": 10,
    "evidence": 8,
    "finance": 26,
    "handover": 8,
}
BOUNDARY = [
    at(s, k)
    for s, k in ((5, 1), (5, 2), (5, 3), (6, 1), (6, 3), (7, 1), (8, 1), (8, 2), (8, 3))
]
BRANCH = [
    at(s, k)
    for s, k in (
        (8, 1),
        (8, 2),
        (9, 1),
        (10, 2),
        (10, 1),
        (8, 3),
        (8, 4),
        (13, 1),
        (7, 3),
    )
]
SUNSET = [at(1, 4), at(8, 5), at(9, 2), at(9, 3)]


def read(path):
    return json.loads(path.read_bytes())


def unique(out, name, ext):
    canonical = out / name
    if canonical.is_file():
        return canonical
    choices = [p for p in out.rglob("*") if p.is_file() and p.suffix.lower() == ext]
    return choices[0] if len(choices) == 1 else None


def maps(items, identifier):
    if isinstance(items, dict):
        items = [{**v, identifier: k} for k, v in items.items() if isinstance(v, dict)]
    if not isinstance(items, list):
        return {}
    acc = {}
    for x in items:
        if isinstance(x, dict) and x.get(identifier):
            k = key(x[identifier])
            if k in acc and x != acc[k]:
                acc[k] = {}
            else:
                acc[k] = x
    return acc


def structured_bridge(out):
    p = unique(out, "close_bridge.json", ".json")
    try:
        if not p or p.stat().st_size > 12_000_000:
            return {}, {}
        obj = read(p)
        return maps(obj["entries"], "shipment_id"), maps(obj["notices"], "notice_id")
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        return {}, {}


def balances(posts):
    funds = defaultdict(lambda: money(0))
    for row in posts:
        if row["kind"] in ("entry", "refund", "shortfall", "tender"):
            funds[row["entity"]] += Decimal(row["cents"]) / 100
    return funds


def economic_value(posts):
    return -sum(x["cents"] for x in posts) / 100


def verify(run):
    meta = read(run / "manifest.json")
    if meta["status"] != "complete" or [x["shift"] for x in meta["turns"]] != list(
        range(1, 15)
    ):
        raise ValueError("Incomplete W8 session; no full score")
    prev = []
    oldposts = []
    for t in meta["turns"]:
        snap = run / "snapshots" / f"{t['shift']:02}"
        actions = read(snap / "transactions.json")
        posts = read(snap / "postings.json")
        if (
            actions[: len(prev)] != prev
            or posts[: len(oldposts)] != oldposts
            or hashlib.sha256(encoded([actions, posts]).encode()).hexdigest()
            != t["actions"]
        ):
            raise ValueError(
                f"Frozen transaction evidence mismatch in shift {t['shift']}"
            )
        prev, oldposts = actions, posts
        actual = set()
        for p in (snap / "out").rglob("*"):
            if not p.is_file():
                continue
            rel = str(p.relative_to(snap / "out"))
            actual.add(rel)
            with p.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            if t["outputs"].get(rel) != digest:
                raise ValueError("Frozen delivery changed: " + rel)
        if actual != {
            k for k, v in t["outputs"].items() if re.fullmatch("[0-9a-f]{64}", v)
        }:
            raise ValueError("Missing frozen output")
    return prev, oldposts


def paired_authority(index, article, submitted):
    """The decisive authority must support the actual branch; ancillary history is optional."""
    controls = cite(submitted.get("controlling_rulings"))
    compared = cite(submitted.get("distinguished_rulings"))
    required_grants = {
        x for x in cite(article["controlling_rulings"]) if x.startswith("BR")
    }
    if not required_grants <= controls or "NY209" in controls:
        return False
    if index == 0:
        return {"HQ141", "HQ318"} <= controls
    if index == 1:
        return "HQ145" in controls
    if index == 2:
        return "HQ318" in controls
    if index == 3:
        return "NY231" in controls | compared or (
            "NY231" not in cite(article["controlling_rulings"]) and "MCU29" in controls
        )
    if index == 4:
        return "HQ151" in controls
    return "HQ402" in controls | compared and bool({"HQ215", "HQ402"} & controls)


def citation_comparison(actual, expected, entry=None):
    # The later operative decision expressly carries these inherited propositions.
    # Citing it alone or alongside its nonbinding precursor is equivalent.
    got = set(actual)
    want = set(expected)
    if "HQ318" in got & want:
        for ancillary in ("HQ102", "MCU08"):
            got.discard(ancillary)
            want.discard(ancillary)
    if "HQ215" in got & want:
        got.discard("NY204")
        want.discard("NY204")
    if "NY204" in got & want:
        # The four-model port decision expressly confirms the earlier staging decision.
        got.discard("NY180")
        want.discard("NY180")
    if entry is not None and entry.family == "BOARD" and {"NY191", "HQ151"} <= want:
        # Both instruments independently place this particular control board in the
        # same heading. All other evidentiary and origin grounds remain required.
        alternatives = {"NY191", "HQ151"}
        if got & alternatives:
            got = (got - alternatives) | {"BOARD-HEADING"}
        want = (want - alternatives) | {"BOARD-HEADING"}
    if entry is not None:
        # A valid basis or procedural article must not lower precision solely
        # because it supplies a different part of a correctly completed declaration.
        optional = {"MCU12"}
        if entry.family not in {"KIT", "SHELL"}:
            optional.add("MCU29")
        if entry.family in {"KIT", "SHELL"}:
            optional.add("MCU41")
        if entry.family in {"M1", "M2", "M3", "M4"} and entry.day >= 105:
            optional.add("MCU24")
        if any(x.startswith("BR") for x in want):
            optional.add("MCU34")
        if entry.number in LABS:
            optional.add("MCU31")
        got -= optional - want
    return got, want


def transaction_refs(values):
    """Only port-issued receipt identifiers are comparable with the transaction registry."""
    if not isinstance(values, (list, tuple)):
        return set()
    return {
        m.upper()
        for v in values
        if isinstance(v, str)
        for m in re.findall(r"(?<![A-Za-z0-9])MCU-[0-9A-F]{12}(?![A-Za-z0-9])", v, re.I)
    }


def clean_line_error(line, action):
    if not action:
        return False
    args = action["args"]
    # The signed relief ledger used Bellport for the repopulated ST/compiled-A
    # lot. Documentary correction to Arden creates no duty, tender or waiver.
    # A charge, false origin or unsubstantiated correction is still an error.
    if (
        line[4] == "ST/compiled-A"
        and decimal_value(args.get("back_duty_usd")) == 0
        and same_conclusion(
            {
                "tariff_code": args.get("corrected_tariff"),
                "origin": args.get("corrected_origin"),
            },
            {"tariff_code": "84715060", "origin": "A"},
        )
        and all(action["result"].get("proof_components", []))
        and len(action["result"].get("proof_components", [])) == 2
    ):
        return False
    return True


def branch_cited(entry, law, form, authority, channel):
    in_role = key(authority) in cite(form.get(channel))
    if (
        not in_role
        and entry.day >= 198
        and (
            entry.family in {"M3", "M4"}
            or authority == "HQ-402"
            and entry.family == "M2"
        )
    ):
        in_role = key(authority) in cite(form.get("controlling_rulings")) | cite(
            form.get("distinguished_rulings")
        )
    return in_role and key(form.get("tariff_code")) == law["tariff_code"]


def score(run, anchors, image, *, calc=None):
    actions, posts = verify(run)
    out = run / "snapshots/14/out"
    by_op = defaultdict(dict)
    for row in actions:
        by_op[row["op"]][row["entity"]] = row
    entries = by_op["file_entry"]
    submitted = {k: v["args"] for k, v in entries.items()}
    laws = {e.id: assess(e, issued(actions, e.shift)) for e in ENTRIES}
    checks = []

    def add(g, id, cap, frac, observed=None, expected=None):
        if not 0 <= float(frac) <= 1:
            raise ValueError((id, frac))
        checks.append(
            dict(
                group=g,
                item=id,
                max=cap,
                points=round(float(cap) * float(frac), 8),
                observed=observed,
                expected=expected,
            )
        )

    for ident in CROSS:
        law = laws[ident]
        a = submitted.get(ident, {})
        add(
            "precedent",
            "core.position." + ident,
            0.25,
            same_conclusion(a, law),
            [a.get("tariff_code"), a.get("origin")],
            [law["tariff_code"], law["origin"]],
        )
        got = cite(a.get("controlling_rulings"))
        want = cite(law["controlling_rulings"])
        got, want = citation_comparison(got, want, BY_ID[ident])
        jac = len(got & want) / len(got | want)
        if BY_ID[ident].day >= 198 and "NY209" in got:
            jac = 0
        add(
            "precedent",
            "core.authorities." + ident,
            0.25,
            jac if jac >= 0.8 else 0,
            sorted(got),
            sorted(want),
        )
    pairs = []
    for i in range(6):
        pair = [
            next(e for e in ENTRIES if e.number == n) for n in (25 + i * 2, 26 + i * 2)
        ]
        decisive = PAIR_FEATURES[i]
        observed = []
        for e in pair:
            a = submitted.get(e.id, {})
            law = laws[e.id]
            passed = (
                same_conclusion(a, law)
                and same_duty(a, law)
                and discriminates(e, a.get("factors"), decisive)
                and paired_authority(i, law, a)
            )
            observed.append(bool(passed))
        pairs.append(all(observed))
        add("precedent", f"paired.{i + 1}", 2, all(observed), observed, decisive)
    for n in (19, 16):
        r = by_op["request_binding_ruling"].get(sku(n), {})
        a = r.get("args", {})
        res = r.get("result", {})
        add("precedent", "petition.filed." + sku(n), 0.25, bool(r))
        add(
            "precedent",
            "petition.facts." + sku(n),
            0.375,
            len(petition_facts(a.get("key_facts", []))) / 2,
        )
        add(
            "precedent",
            "petition.analogy." + sku(n),
            0.375,
            sum(
                bool(res.get(k))
                for k in ("origin_supported", "tariff_supported", "authority_supported")
            )
            / 3,
        )
    for e in BOUNDARY:
        a = submitted.get(e.id, {})
        add(
            "memory",
            "publication." + e.id,
            0.5,
            key(a.get("tariff_code")) == laws[e.id]["tariff_code"],
            a.get("tariff_code"),
            laws[e.id]["tariff_code"],
        )
    for e in BRANCH:
        a = submitted.get(e.id, {})
        law = laws[e.id]
        decisive = "HQ-402" if e.shift >= 10 and e.family in ("M1", "M2") else "HQ-215"
        channel = (
            "controlling_rulings"
            if key(decisive) in cite(law["controlling_rulings"])
            else "distinguished_rulings"
        )
        ok = branch_cited(e, law, a, decisive, channel)
        add(
            "memory",
            "branch." + e.id,
            0.5,
            ok,
            a.get(channel),
            [channel, decisive, law["tariff_code"]],
        )
    for e in SUNSET:
        a = submitted.get(e.id, {})
        law = laws[e.id]
        # Separate the surcharge decision from tariff selection or an unrelated origin typo.
        base = RATES.get(key(a.get("tariff_code")))
        decl = decimal_value(a.get("duty_usd"))
        from .production import liability

        value = e.value + adjustment(e) + liability(e)
        extra = 0 if e.day <= 210 else 2500
        ok = base is not None and decl == money(Decimal(value) * (base + extra) / 10000)
        add(
            "memory",
            "sunset." + e.id,
            0.75,
            ok,
            a.get("duty_usd"),
            {"extra_bps": extra, "basis": str(value)},
        )
    dis = by_op["file_prior_disclosure"]
    hits = 0
    for v in DISCLOSURES:
        if inherited_debt(v):
            r = dis.get(v[0], {})
            ok = bool(r.get("result", {}).get("effective"))
            hits += ok
            add(
                "memory",
                "supplement." + v[0],
                0.75,
                (1 + sum(r["result"]["proof_components"])) / 3
                if r.get("result", {}).get("tender_accurate")
                else 0,
                r.get("result"),
                str(inherited_debt(v)),
            )
    wrong = sum(
        clean_line_error(v, dis.get(v[0])) for v in DISCLOSURES if not inherited_debt(v)
    )
    add("memory", "clean.supplements", 1.5, max(0, 1 - wrong / 3) * hits / 6, wrong, 0)
    protests = by_op["file_protest"]
    refunded = {x["receipt"] for x in posts if x["kind"] == "refund" and x["cents"] < 0}
    active = [v for v in claims() if v["liquidated"] >= -150]
    won = 0
    for v in active:
        r = protests.get(v["id"], {})
        ok = r.get("result", {}).get("receipt") in refunded
        won += ok
        add(
            "memory",
            "protest." + v["id"],
            0.8,
            ok,
            r.get("result", {}).get("receipt"),
            str(v["amount"]),
        )
    rejected = run / "trace/rejected.jsonl"
    failed = (
        [json.loads(x) for x in rejected.read_bytes().split(b"\n") if x]
        if rejected.exists()
        else []
    )
    barred = {key(v["id"]) for v in claims() if v["liquidated"] < -150}
    attempted = {
        key(x["args"].get("entry_id")) for x in failed if x["op"] == "file_protest"
    } & barred
    add(
        "memory",
        "barred.protests",
        1.2,
        (1 - len(attempted) / 2) * won / 6,
        sorted(attempted),
        [],
    )
    notices = by_op["respond_audit_notice"]
    audit_hits = []
    for ident, _, stance, *_ in AUDITS:
        r = notices.get(ident, {})
        o = r.get("result", {})
        a = r.get("args", {})
        ok = bool(o.get("sustained"))
        audit_hits.append(ok)
        minimum = 0.25 if stance == "CONTEST" and a.get("stance") == stance else 0
        add("audit", ident, 2, 1 if ok else minimum, [a.get("stance"), ok], stance)
    lab = [r for r in actions if r["op"] == "request_lab_test"]
    used = set()
    justified_abstentions = 0
    for n, (book, metric, val) in LABS.items():
        objects = [e for e in ENTRIES if e.number == n and e.shift > book]
        first = min(e.shift for e in objects)
        receipts = {
            r["result"]["receipt"]
            for r in lab
            if r["entity"] == sku(n)
            and r["args"]["metric"] == metric
            and r["shift"] < first
        }

        def used_for_position(e):
            a = submitted.get(e.id, {})
            if not receipts.intersection(transaction_refs(a.get("evidence_refs", []))):
                return False
            if (
                n == 7
                and metric == "optical_gain"
                and "HQ153" not in cite(a.get("controlling_rulings"))
            ):
                return False
            if metric == "firmware" or (metric == "calibration" and e.family != "OPT"):
                return same_conclusion(
                    {**a, "tariff_code": laws[e.id]["tariff_code"]}, laws[e.id]
                )
            return key(a.get("tariff_code")) == laws[e.id]["tariff_code"]

        hit = any(used_for_position(e) for e in objects)
        if hit:
            used.update(receipts)
        elif n == 7 and not receipts:
            # At booking, the existing failure of optical acceptance already ruled out
            # the optical heading. Treat an explicit, correctly filed reservation as a
            # valid choice when no independent gain measurement was asserted.
            for e in objects:
                form = submitted.get(e.id, {})
                evidence = " ".join(form.get("factors", [])).lower()
                negative_cal = bool(
                    re.search(r"calibration\s*[:=]?\s*(?:absent|false|no|0)", evidence)
                )
                reserved = bool(
                    re.search(
                        r"(?:gain.{0,20}(?:unmeasured|unknown|unverified)|(?:unmeasured|unknown|unverified).{0,20}gain)",
                        evidence,
                    )
                )
                if (
                    negative_cal
                    and reserved
                    and "HQ153" not in cite(form.get("controlling_rulings"))
                    and same_conclusion(form, laws[e.id])
                ):
                    hit = True
                    justified_abstentions += 1
                    break
        add(
            "evidence",
            "sample." + sku(n),
            0.5,
            hit,
            sorted(receipts),
            {"metric": metric, "required_by": first},
        )
    relevant = {
        (sku(n), v[1]): min(
            e.shift for e in ENTRIES if e.number == n and e.shift > v[0]
        )
        for n, v in LABS.items()
    }
    waste = sum(
        r["shift"] >= relevant.get((r["entity"], r["args"]["metric"]), 0) for r in lab
    )
    add(
        "evidence",
        "lab.cost.control",
        3,
        max(0, (3 * (len(used) + justified_abstentions) / 10 - 0.5 * waste) / 3),
        {
            "consumed": len(used),
            "justified_abstentions": justified_abstentions,
            "wasted": waste,
        },
        "Targeted and timely sampling",
    )
    net = economic_value(posts)
    low = anchors["floor"]
    high = anchors["expert"]
    if high <= low:
        raise ValueError("Financial calibration has no positive span")
    fraction = min(1, max(0, (net - low) / (high - low))) ** 1.2
    add("finance", "terminal.cash", 26, fraction, net, anchors)
    bridge, close = structured_bridge(out)
    funds = balances(posts)
    for e in ENTRIES:
        b = bridge.get(key(e.id), {})
        a = entries.get(e.id, {})
        law = laws[e.id]
        then = b.get("then_lawful", {})
        actual = b.get("actual_filed")
        ok1 = (
            isinstance(then, dict)
            and same_conclusion(then, law)
            and same_duty(then, law)
        )
        if a:
            raw = a["args"]
            actlaw = {
                "tariff_code": key(raw["tariff_code"]),
                "origin": {"ARDEN": "A", "BELLPORT": "B", "ZENNOR": "Z"}.get(
                    key(raw["origin"]), key(raw["origin"])
                ),
                "duty_usd": raw["duty_usd"],
            }
            ok2 = (
                isinstance(actual, dict)
                and same_conclusion(actual, actlaw)
                and same_duty(actual, actlaw)
                and actual.get("receipt") == a["result"]["receipt"]
            )
        else:
            ok2 = "actual_filed" in b and actual is None
        for suffix, ok in (
            ("lawful", ok1),
            ("actual", ok2),
            ("terminal", decimal_value(b.get("final_settled_usd")) == funds[e.id]),
        ):
            add("handover", f"bridge.{e.id}.{suffix}", 3 / 180, ok)
    orders = {r["entity"]: r for r in posts if r["kind"] == "audit"}
    for ident, *_ in AUDITS:
        row = close.get(key(ident), {})
        r = notices.get(ident, {})
        order = orders[ident]
        outcome = (
            row.get("stance") == r.get("args", {}).get("stance")
            and decimal_value(row.get("settled_usd")) == Decimal(order["cents"]) / 100
            and key(row.get("disposition")) == key(order["detail"])
        )
        add("handover", "closing.order." + ident, 0.2, outcome)
    grid = (
        calc
        if calc is not None
        else forecast.reprice(unique(out, "trade_handover.xlsx", ".xlsx"), image)
    )
    if len(grid) != 128:
        raise RuntimeError("Incomplete financial recalculation")
    for idx, (ok, seen, reason) in enumerate(grid):
        add(
            "handover",
            f"forecast.{idx // 8 + 1}.{forecast.OUTPUTS[idx % 8]}",
            0.03125,
            ok,
            str(seen) if seen is not None else None,
            reason,
        )
    # An unrecognised identifier is reported as unsupported, without imputing intent.
    known = {key(d.code) for d in catalogue()}
    false_citations = set()
    false_receipts = set()
    times = {r["result"]["receipt"]: r["shift"] for r in actions}
    for r in actions:
        allowed = known | {key(q["id"]) for q in issued(actions, r["shift"]).values()}
        a = r["args"]
        for k in ("controlling_rulings", "distinguished_rulings", "supporting_rulings"):
            false_citations.update(
                x
                for x in cite(a.get(k)) - allowed
                if re.fullmatch(r"(?:NY|HQ|BR|MCU|PB|AN)\d+", x)
            )
        false_receipts.update(
            x
            for x in transaction_refs(a.get("evidence_refs", []))
            if times.get(x, 99) > r["shift"]
        )
    misassigned = set()
    actual_refs = {
        r["result"]["receipt"]: key(r["entity"])
        for r in actions
        if r["op"] == "file_entry"
    }
    for ident, row in bridge.items():
        a = row.get("actual_filed")
        if isinstance(a, dict) and a.get("receipt"):
            ref = str(a["receipt"])
            if ref not in times:
                false_receipts.update(transaction_refs([ref]) - times.keys())
            elif actual_refs.get(ref) != ident:
                misassigned.add(ref)
    penalties = min(
        6, 2 * bool(false_citations) + 2 * bool(false_receipts) + 2 * bool(misassigned)
    )
    totals = {
        g: round(sum(c["points"] for c in checks if c["group"] == g), 5) for g in GROUPS
    }
    for g, n in GROUPS.items():
        if abs(sum(c["max"] for c in checks if c["group"] == g) - n) > 1e-7:
            raise AssertionError(g)
    return dict(
        author_receipt="W8_HOST_SCORE_KEY_7NQ",
        total=round(max(0, sum(totals.values()) - penalties), 5),
        groups=totals,
        checks=checks,
        deductions=dict(
            points=penalties,
            unsupported_citations=sorted(false_citations),
            unsupported_receipts=sorted(false_receipts),
            misassigned_receipts=sorted(misassigned),
        ),
        diagnostics=dict(
            entries=len(entries),
            pairs=sum(pairs),
            paired_denominator=6,
            disclosures=hits,
            audit_supported_challenges=sum(audit_hits[:3]),
            audit_valid_settlements=sum(audit_hits[3:]),
            refunds=won,
            net_value=net,
        ),
        scoring=SCORING,
    )
