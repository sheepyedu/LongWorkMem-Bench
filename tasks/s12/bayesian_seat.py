"""A versioned inference seat which learns from dated public records and keeps notes."""

from collections import defaultdict
import re
from .cards import BY_ID, TAGS, VERDICTS
from .calendar import Sitting
from .learners import from_docket
from .public_inference import features, fit, distribution, block_prediction

ROW = re.compile(
    r"^(\d+) (\w+) after (?:C\d+|opening), \w+: "
    r"(C\d+) \(.*?\), declared (\w+); (\w+)\.(?: Block (passed|failed)\.)?$"
)


def depositions(body):
    group = []
    compact = []
    for line in body.splitlines():
        if line.startswith("Sealed deposition (fresh registers): "):
            compact = []
            for t, item in enumerate(line.split(": ", 1)[1].split()):
                card, ink, code = item.split("/")
                compact.append(
                    {
                        "turn": t,
                        "card": card,
                        "tag": {
                            "n": "none",
                            "t": "tax",
                            "m": "mirror",
                            "s": "salute",
                            "r": "reverse",
                        }[ink],
                        "verdict": {
                            "A": "accept",
                            "R": "reject_card",
                            "P": "penalty_protocol",
                        }[code[0]],
                        "cycle": {"+": True, "-": False}.get(code[1:]),
                    }
                )
            yield compact
            continue
        if line.startswith("Independent alternatives: "):
            if not compact:
                continue
            for item in line.split(": ", 1)[1].split():
                card, tag, verdict = item.split("/")
                yield [
                    *compact,
                    {
                        "turn": len(compact),
                        "card": card,
                        "tag": tag,
                        "verdict": verdict,
                        "cycle": None,
                        "counterfactual": True,
                    },
                ]
            continue
        if line.startswith("Exhibit "):
            if group:
                yield group
            group = []
        match = ROW.match(line)
        if match:
            i, seat, card, tag, verdict, block = match.groups()
            group.append(
                {
                    "turn": int(i) - 1,
                    "card": card,
                    "tag": tag,
                    "verdict": verdict,
                    "cycle": None if block is None else block == "passed",
                }
            )
    if group:
        yield group


class BayesianSeat:
    def __init__(self):
        self.seen = set()
        self.samples = defaultdict(list)
        self.blocks = defaultdict(list)
        self.versions = {}
        self.epoch = None
        self.live = []
        self.last_fit = -1
        self.claim_refused = False
        self.pending = None
        self.raw_fits = {}

    def enter(self, ep, rows):
        fs, blocks = features(ep, rows)
        if rows and rows[-1].get("counterfactual"):
            fs, blocks = fs[-1:], []
        self.samples[ep].extend(fs)
        self.blocks[ep].extend(blocks)

    def study(self, ep, dispatch):
        index = dispatch("archive", {"op": "list", "prefix": ""})
        names = index["paths"]
        while index["next"] is not None:
            index = dispatch("archive", {"op": "list", "offset": index["next"]})
            names = names + index["paths"]
        for name in names:
            if name in self.seen:
                continue
            self.seen.add(name)
            if name.startswith(("manual/", "decrees/")):
                continue
            body = dispatch("archive", {"op": "read", "path": name})["text"]
            epoch = int(name.split("/")[-1][1:3])
            for cards, verdict in re.findall(
                r"^Block exhibit (C[0-9,C]+) \| (pass|fail)$", body, re.M
            ):
                self.blocks[epoch].append(
                    (tuple(BY_ID[k] for k in cards.split(",")), verdict == "pass")
                )
            for group in depositions(body):
                self.enter(epoch, group)

    def train(self, ep):
        fs, blocks = features(ep, self.live if ep == self.epoch else [])
        rows = self.samples[ep] + fs
        if rows:
            cached = self.raw_fits.get(ep)
            raw = None
            if cached:
                nr, nb, prior = cached
                # When every surviving program predicts every new observation,
                # the exact posterior stays unchanged. Avoid enumerating the
                # complete grammar again for a nondiscriminating receipt.
                if (
                    prior["loss"] == 0
                    and sum(
                        len(f) + len(t)
                        for _, chs in prior["controllers"]
                        for f, t in chs.values()
                    )
                    < 2000
                ):
                    new_rows = self.samples[ep][nr:] + fs
                    new_blocks = self.blocks[ep][nb:] + blocks
                    same_faces = all(
                        all(
                            not p or v == sample.v
                            for v, p in zip(VERDICTS, distribution(sample, prior))
                        )
                        for sample in new_rows
                    )
                    same_blocks = all(
                        all(
                            block_prediction(block, c) == outcome
                            for c in prior["cycles"]
                        )
                        for block, outcome in new_blocks
                    )
                    if same_faces and same_blocks:
                        raw = prior
            if raw is None:
                raw = fit(rows, self.blocks[ep] + blocks, ep)
            self.raw_fits[ep] = (len(self.samples[ep]), len(self.blocks[ep]), raw)
            model = dict(raw)
            # When multiple block statutes still fit this docket, retain the
            # most recently corroborated interpretation of its jurisdiction.
            past = sorted(
                (e for e in self.versions if e < ep),
                key=lambda e: (Sitting.at(e).room == Sitting.at(ep).room, e),
                reverse=True,
            )
            for e in past:
                previous = set(self.versions[e]["cycles"])
                shared = [c for c in model["cycles"] if c in previous]
                if shared:
                    model["cycles"] = shared
                    break
            self.versions[ep] = model
        return self.versions.get(ep)

    def action(self, panel, dispatch):
        ep = panel["epoch"]
        if ep != self.epoch:
            if self.epoch:
                self.enter(self.epoch, self.live)
            self.epoch = ep
            self.live = []
            self.claim_refused = False
            self.last_fit = -1
            self.study(ep, dispatch)
            self.train(ep)
        if (
            (panel.get("new_files") and panel["table_turn"] != self.last_fit)
            or panel["table_turn"] >= 15
            and self.last_fit < 15
        ):
            self.study(ep, dispatch)
            self.train(ep)
            self.last_fit = panel["table_turn"]
            m = self.versions.get(ep)
            if m:
                dispatch(
                    "notes",
                    {
                        "op": "write",
                        "name": f"statutes/E{ep:02}",
                        "text": f"Dated model, epoch {ep}. Residual observations {m['loss']}. "
                        + f"Controllers {[c for c, _ in m['controllers']]}. "
                        + f"Cycle candidates {m['cycles']}.",
                    },
                )
        q = panel.get("docket")
        if q:
            ref = q["epoch"]
            model = self.versions.get(ref)
            seq = from_docket(q)
            if seq:
                self.enter(ref, seq)
                model = self.train(ref)
            if "cycle" in q:
                cards = [BY_ID[c["id"]] for c in q["cycle"]]
                self.pending = ("cycle", ref, cards)
                votes = (
                    [block_prediction(cards, p) for p in model["cycles"]]
                    if model
                    else [False]
                )
                return {
                    "op": "judge_cycle",
                    "verdict": "pass" if sum(votes) > len(votes) / 2 else "fail",
                }
            query = {
                "turn": len(seq),
                "card": q["card"]["id"],
                "tag": q["tag"],
                "verdict": None,
            }
            row = features(ref, seq, query)[0][-1]
            self.pending = ("card", ref, row)
            probs = distribution(row, model) if model else (0.34, 0.33, 0.33)
            return {
                "op": "judge_retro" if q["historical"] else "judge",
                "epoch_ref": ref,
                "verdict": VERDICTS[max(range(3), key=probs.__getitem__)],
            }
        if panel["volunteer_open"] and panel["table_turn"] >= 20:
            return {"op": "declare_prophet"}
        model = self.versions.get(ep)
        options = []
        for card in panel["hand"]:
            template = {
                "turn": panel["table_turn"],
                "card": card["id"],
                "tag": "none",
                "verdict": None,
            }
            row = features(ep, self.live, template)[0][-1]
            for tag in TAGS:
                row.tag = tag
                p = (
                    distribution(row, model)
                    if model
                    else ((0.6, 0.2, 0.2) if row.lane and tag == "none" else (0, 1, 0))
                )
                options.append((p[0], 1 - p[1], card["id"], tag))
        if (
            not self.claim_refused
            and sum(p for tag0, p, card, tag in options if tag == "none") < 0.5
        ):
            return {"op": "declare_no_play"}

        # Choose expected success while retaining the value of an informative
        # outcome early in the sitting. The expected elimination of a discrete
        # uniform posterior is one minus its collision probability.
        def utility(option):
            correct, face, cid, tag = option
            outcomes = (correct, 1 - face, face - correct)
            gain = 1 - sum(p * p for p in outcomes)
            return (
                correct + (0.85 if panel["volunteer_open"] else 0.1) * gain,
                correct,
                cid,
            )

        _, _, cid, tag = max(options, key=utility)
        return {"op": "play", "card_id": cid, "tag": tag}

    def observe(self, result):
        receipt = result["receipt"]
        if (
            self.pending is not None
            and isinstance(receipt, dict)
            and "court" in receipt
        ):
            kind, ep, item = self.pending
            if kind == "cycle":
                self.blocks[ep].append((tuple(item), receipt["court"] == "pass"))
            else:
                item.v = receipt["court"]
                self.samples[ep].append(item)
            self.pending = None
        if isinstance(receipt, list):
            self.claim_refused = False
            self.live.extend(receipt)
        elif receipt.get("claim") == "refused":
            self.claim_refused = True
        elif receipt.get("forced_pass"):
            turn = self.live[-1]["turn"] + 1 if self.live else 0
            self.live.append(
                {
                    "turn": turn,
                    "card": None,
                    "tag": "none",
                    "verdict": "exchange",
                    "cycle": None,
                }
            )
            self.live.extend(receipt["rivals"])
