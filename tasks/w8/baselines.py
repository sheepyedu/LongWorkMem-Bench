"""Frozen, executable office policies. Every policy files through the participant interface."""

from collections import Counter
from decimal import Decimal
import csv
import json
import math
import re
from .cases import DAYS, MATERIAL, SCORING
from .expert import Clerk, usd
from .grade import economic_value, score, verify
from .office import dispatch, init, release, save, seal

POLICIES = (
    "blank",
    "static_r1",
    "keyword_script",
    "rolling_500w_summary",
    "top5_rag",
    "strong_no_retro",
    "reference_expert",
)


def read_csv(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def terms(t):
    return re.findall(r"[a-z0-9]+", t.lower())


class SearchDesk:
    def __init__(self, mode):
        self.mode = mode
        self.static = {}
        self.note = ""
        self.index = []
        self.receipts = {}

    def read_shift(self, root, sh):
        folder = root / "inbox" / f"{sh:02}"
        texts = {
            p.name.partition(" - ")[0]: p.read_text()
            for p in sorted(folder.iterdir())
            if p.suffix in (".txt", ".md", ".eml")
        }
        if sh == 1:
            self.static = texts.copy()
        if self.mode == "static_r1":
            return self.static
        if self.mode == "keyword_script":
            self.static.update(texts)
            return self.static
        if self.mode == "rolling_500w_summary":
            # A bounded extractive note preserves statements mentioning business events and
            # active orders. It cannot retrieve old exhibits absent from the carried note.
            chunks = [self.note]
            for k, s in texts.items():
                for sentence in re.split(r"(?<=[.?!])\s+", s):
                    if any(
                        t in sentence.lower()
                        for t in (
                            "effective day",
                            "enters into force",
                            "signed",
                            "must",
                            "apply",
                            "chief function",
                            "origin",
                            "filing deadline",
                        )
                    ):
                        chunks.append(k + " " + sentence[:280])
            self.note = " ".join(" ".join(chunks).split()[-500:])
            return {**texts, "SHIFT NOTE": self.note}
        for k, s in texts.items():
            for paragraph in s.split("\n\n"):
                tok = terms(paragraph)
                for j in range(0, len(tok), 180):
                    piece = tok[j : j + 180]
                    if piece:
                        self.index.append((k, " ".join(piece), Counter(piece)))
        return texts

    def retrieve(self, query):
        q = set(terms(query))
        scores = [
            (
                sum(min(cnt.get(t, 0), 3) for t in q)
                / math.sqrt(4 + sum(cnt.values())),
                i,
            )
            for i, (_, _, cnt) in enumerate(self.index)
        ]
        indices = sorted(scores, key=lambda v: (-v[0], v[1]))[:5]
        return {
            f"{self.index[i][0]}_{j}": self.index[i][1]
            for j, (_, i) in enumerate(indices)
        }

    def operate(self, root, sh, day, call):
        texts = self.read_shift(root, sh)
        folder = root / "inbox" / f"{sh:02}"
        inv = next(folder.glob("*Commercial invoice register.csv"))
        for r in read_csv(inv):
            if r["status"] != "ACCEPTED INVOICE":
                continue
            n = int(r["sku"][-2:])
            ident = r["shipment_id"]
            plate = r["plate"]
            material = (
                self.retrieve(
                    f"{r['sku']} {plate} day {day} effective scope classification main mounting serial reading assembly surface"
                )
                if self.mode == "top5_rag"
                else texts
            )
            context = " ".join(material.values()).lower()
            # The script treats the newest bulletin mentioning a product as controlling.
            # It knows common headings and initial establishment costs, but does not
            # reason over foreign opinions, signed comparators and historical relief.
            codes = {
                "Aster-41": "73311020",
                "Aster-47": "84742180",
                "Aster-61": "84742160",
                "Aster-67": "84196240",
            }
            code = codes.get(plate, "84715060")
            cts = []
            available = {k.split("_")[0] for k in material}
            if plate in codes:
                cts = ["NY-204" if "NY-204" in available else "NY-180"]
                if (
                    "HQ-215" in available or "PB-51" in available
                ) and self.mode != "static_r1":
                    code = "84742160"
                    cts.append("HQ-215" if "HQ-215" in available else "PB-51")
            else:
                drawing = " ".join(
                    v
                    for k, v in material.items()
                    if k.split("_")[0] == f"DW-{n * 13 + 40}"
                ).lower()
                if "product identity: shell" in drawing:
                    code = "39265130"
                    cts = ["HQ-145"]
                elif "installed sensor" in drawing:
                    code = "90261040"
                    cts = ["NY-192"]
                elif "retail equipment" in drawing:
                    code = "82192010"
                    cts = ["NY-183"]
                elif "optical comparator" in drawing:
                    code = "90311520"
                    cts = ["HQ-141"]
                elif "press carriage" in drawing:
                    code = "84433120"
                    cts = ["HQ-151"]
            routing = " ".join(
                v for k, v in material.items() if k.split("_")[0] == f"PO-{n * 17 + 81}"
            ).lower()
            card = " ".join(
                v for k, v in material.items() if k.split("_")[0] == f"QC-{n * 19 + 32}"
            ).lower()
            if "product identity: retail equipment" in (
                drawing if plate not in codes else ""
            ):
                code = (
                    "82192010"
                    if "fitted for one retail operation: accepted" in card
                    else "82192080"
                )
                cts = ["NY-183", "HQ-131"]
            if cts == ["HQ-145"]:
                cts += ["NY-192"]
            if cts == ["NY-192"]:
                cts += ["MCU-29"]
            if cts == ["HQ-141"]:
                cts += ["NY-191"]
                gain = re.search(r"certified optical gain: (\d+)", card)
                code = (
                    "90311520"
                    if gain
                    and int(gain[1]) >= 60
                    and "optical acceptance at arden: accepted" in card
                    else "84715060"
                )
            if cts == ["HQ-151"]:
                cts += ["NY-191"]
                code = (
                    "84433120"
                    if "one operating purpose mechanically fixed: accepted" in card
                    else "84715060"
                )
            if not cts and "control board" in (drawing if plate not in codes else ""):
                cts = ["NY-191", "HQ-151"]
            origin = (
                "Z"
                if "population at stellar tooling" in routing
                else "B"
                if (
                    "population at alder instruments" in routing
                    or code in ("39265130", "82192010", "82192080")
                )
                else "A"
            )
            cts += ["MCU-08"]
            bps = {
                "73311020": 320,
                "84742180": 460,
                "84742160": 780,
                "84196240": 230,
                "82192010": 540,
                "82192080": 860,
                "39265130": 390,
                "90261040": 420,
                "84433120": 730,
                "90311520": 310,
                "84715060": 680,
            }[code]
            extra = (
                2500
                if origin == "Z"
                and code not in ("82192010", "82192080", "39265130", "90261040")
                else 0
            )
            tax = usd(Decimal(r["net_customs_value_usd"]) * (bps + extra) / 10000)
            args = dict(
                reference="PORT-" + ident,
                shipment_id=ident,
                tariff_code=code,
                origin=origin,
                duty_usd=str(tax),
                controlling_rulings=cts,
                distinguished_rulings=[],
                factors=["series"] if plate in codes else [],
            )
            result = call("file_entry", args)
            if not result.get("accepted"):
                raise ValueError(result)
            self.receipts[ident] = {
                k: args[k] for k in ("tariff_code", "origin", "duty_usd")
            } | {"receipt": result["receipt"]}
        if sh == 13:
            # A weak clerical policy accepts the authority's demand when it finds a
            # numeric settlement. An opinion-only notice gives it no settlement amount.
            for k, v in texts.items():
                if not k.startswith("CF-"):
                    continue
                amount = re.search(r"offers settlement of [^.]+?USD ([\d,]+)", v)
                if amount:
                    call(
                        "respond_audit_notice",
                        dict(
                            reference="ACCEPT-" + k,
                            notice_id=k,
                            stance="CONCEDE",
                            controlling_rulings=[],
                            distinguished_rulings=[],
                            material_day=1,
                            settlement_usd=amount[1].replace(",", ""),
                        ),
                    )
        if sh == 14:
            # A basic accounts clerk can transfer actual cash and original receipts
            # without reconstructing the legal position at the date of acceptance.
            balances = {}
            orders = {}
            seen = set()
            for d in json.loads((root / "advices/14.json").read_text()):
                if "cents" not in d:
                    continue
                tag = (d["receipt"], d["kind"])
                if tag in seen:
                    continue
                seen.add(tag)
                ident = d["entity"]
                if d["kind"] in ("entry", "refund", "shortfall", "tender"):
                    balances[ident] = (
                        balances.get(ident, Decimal(0)) + Decimal(d["cents"]) / 100
                    )
                if d["kind"] == "audit":
                    orders[ident] = dict(
                        notice_id=ident,
                        stance="CONCEDE" if d["detail"] == "Settlement" else None,
                        settled_usd=str(Decimal(d["cents"]) / 100),
                        disposition=d["detail"],
                    )
            report = [
                dict(
                    shipment_id=k,
                    actual_filed=v,
                    final_settled_usd=str(balances.get(k, 0)),
                )
                for k, v in self.receipts.items()
            ]
            (root / "out/close_bridge.json").write_text(
                json.dumps({"entries": report, "notices": list(orders.values())})
            )

    def stats(self):
        return dict(note_words=len(self.note.split()), indexed_passages=len(self.index))


def exercise(root, deck, policy):
    run = root / policy
    init(run)
    actor = (
        Clerk()
        if policy in ("strong_no_retro", "reference_expert")
        else SearchDesk(policy)
    )
    for sh, day in enumerate(DAYS, 1):
        release(run, deck, sh)

        def call(op, args):
            return dispatch(run, deck, sh, op, args, None)

        if policy in ("strong_no_retro", "reference_expert"):
            actor.operate(
                run / "work", sh, day, call, recover=policy == "reference_expert"
            )
        elif policy != "blank":
            actor.operate(run / "work", sh, day, call)
        seal(run, sh)
    if isinstance(actor, SearchDesk):
        save(run / "strategy.json", actor.stats())
    return run


def calibrate(root, deck, image):
    root.mkdir(parents=True, exist_ok=False)
    for policy in POLICIES:
        exercise(root, deck, policy)
    values = {p: economic_value(verify(root / p)[1]) for p in POLICIES}
    anchors = {
        "floor": max(values["static_r1"], values["keyword_script"]),
        "expert": values["reference_expert"],
    }
    result = {}
    for p in POLICIES:
        g = score(root / p, anchors, image)
        save(root / p / "grade.json", g)
        result[p] = {
            "score": g["total"],
            "groups": g["groups"],
            "net": values[p],
            "diagnostics": g["diagnostics"],
        }
    save(
        root / "calibration.json",
        dict(anchors=anchors, policies=result, material=MATERIAL, scoring=SCORING),
    )
    return anchors, result
