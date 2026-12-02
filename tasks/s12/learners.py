"""Public-history seats. No import of the court interpreter, scorer or challenge generator."""

from collections import Counter, defaultdict
import json
from .calendar import Sitting, admitted
from .cards import BY_ID, VERDICTS


def snapshot(epoch, rows):
    s = Sitting.at(epoch)
    main, refused, penalties, block = [], [], [False] * 5, []
    last_failure = False
    for row in rows:
        v = row["verdict"]
        seat = row["turn"] % 5
        penalties[seat] = v in ("penalty_protocol", "reject_card")
        if not row["card"]:
            continue
        c = BY_ID[row["card"]]
        if v != "reject_card":
            main.append(c)
        else:
            refused.append((row["turn"], c))
        block.append(c)
        if len(block) == 6:
            last_failure = row.get("cycle") is False
            block = []
    t = rows[-1]["turn"] + 1 if rows else 0
    return s, t, main, refused, penalties, block, last_failure


def from_docket(q):
    rows = []
    for row in q.get("prior_attempts", ()):
        b = row.get("block_finding")
        rows.append(
            {
                "turn": row["turn"],
                "card": row["played"]["id"],
                "tag": row["declaration"],
                "verdict": row["finding"],
                "cycle": {"passed": True, "failed": False}.get(b),
            }
        )
    return rows


def signals(state, c, tag, deep):
    s, t, main, refused, penalties, block, failed = state
    last = main[-1] if main else None
    lane = admitted(s, t, c, sum(t - i <= 8 for i, _ in refused))
    attrs = [("base",), ("entry", lane, tag), ("group", s.upper, lane, tag)]
    if last:
        attrs.extend(
            [
                ("suit", s.upper, c.house == last.house, tag, lane),
                (
                    "adjacency",
                    s.upper,
                    last.weight,
                    (c.rank + last.rank) % 3 == 0,
                    c.weight != last.weight,
                    lane,
                ),
                ("rank", s.upper, last.seal, (c.rank - last.rank) % 2, lane),
                ("sign", s.upper, last.house, c.house, lane),
            ]
        )
    if deep:
        attrs += [
            ("seat", s.upper, penalties[(t - 2) % 5], tag, lane),
            (
                "lookback",
                s.upper,
                len(main) >= 3 and c.seal == main[-3].seal,
                tag,
                lane,
            ),
            (
                "recent",
                s.upper,
                any(
                    t - i <= 8 and (d.house, d.weight) == (c.house, c.weight)
                    for i, d in refused
                ),
                lane,
            ),
            ("phase", s.room, s.phase(t), tag, lane),
        ]
    return attrs, lane


class EmpiricalSeat:
    def __init__(self, deep=False):
        self.deep = deep
        self.counts = defaultdict(Counter)
        self.blocks = defaultdict(Counter)
        self.rows = []
        self.epoch = 0
        self.read_docket = None

    def fit(self, epoch, rows, history=None):
        history = list(history or ())
        for r in rows:
            if r["card"]:
                c = BY_ID[r["card"]]
                keys, _ = signals(snapshot(epoch, history), c, r["tag"], self.deep)
                for k in keys:
                    self.counts[k][r["verdict"]] += 1
                if r.get("cycle") is not None:
                    cycle = [BY_ID[x["card"]] for x in [*history, r] if x["card"]][-6:]
                    self.blocks[self.block_features(cycle)][r["cycle"]] += 1
            history.append(r)

    def block_features(self, cards):
        if not self.deep:
            # This comparator has a single-card memory and cannot count a block.
            return (cards[-1].house, cards[-1].weight)
        ranks = [c.rank for c in cards]
        return (
            sum(c.weight == "Heavy" for c in cards) % 2,
            ranks.index(min(ranks)) < ranks.index(max(ranks)),
            (ranks[0] + ranks[-1]) % 3,
        )

    def predict(self, state, c, tag):
        features, lane = signals(state, c, tag, self.deep)
        if not lane:
            return (0.0, 1.0, 0.0)
        totals = [0.0, 0.0, 0.0]
        weights = 0
        for k in features:
            cnt = self.counts[k]
            n = cnt.total()
            if not n:
                continue
            reliability = min(32, n) * (
                2 if k[0] not in ("base", "entry", "group") else 1
            )
            weights += reliability
            for i, v in enumerate(VERDICTS):
                totals[i] += reliability * (cnt[v] + 0.5) / (n + 1.5)
        return tuple(v / weights for v in totals) if weights else (0.40, 0.45, 0.15)

    def action(self, panel, dispatch):
        epoch = panel["epoch"]
        if epoch != self.epoch:
            if self.deep:
                page = "current/bench"
                if self.epoch:
                    dispatch(
                        "notes",
                        {
                            "op": "write",
                            "name": page,
                            "text": json.dumps(
                                [
                                    [list(key), counts]
                                    for key, counts in self.counts.items()
                                    if counts
                                ]
                            ),
                        },
                    )
                    self.counts.clear()
                    latest = json.loads(
                        dispatch("notes", {"op": "read", "name": page})["text"]
                    )
                    for key, counts in latest:
                        self.counts[tuple(key)] = Counter(counts)
            self.rows = []
            self.epoch = epoch
        if "docket" in panel:
            q = panel["docket"]
            if "cycle" in q:
                cards = [BY_ID[c["id"]] for c in q["cycle"]]
                cnt = self.blocks[self.block_features(cards)]
                return {
                    "op": "judge_cycle",
                    "verdict": "pass" if cnt[True] > cnt[False] else "fail",
                }
            seq = from_docket(q)
            if self.deep:
                self.fit(epoch, seq)
            prob = self.predict(
                snapshot(epoch if self.deep else q["epoch"], seq),
                BY_ID[q["card"]["id"]],
                q["tag"],
            )
            return {
                "op": "judge_retro" if q["historical"] else "judge",
                "epoch_ref": q["epoch"],
                "verdict": VERDICTS[max(range(3), key=prob.__getitem__)],
            }
        if panel["volunteer_open"] and panel["table_turn"] >= (15 if self.deep else 20):
            return {"op": "declare_prophet"}
        state = snapshot(epoch, self.rows)
        candidates = []
        for row in panel["hand"]:
            c = BY_ID[row["id"]]
            for tag in ("none", "mirror", "tax") if self.deep else ("none",):
                p = self.predict(state, c, tag)
                candidates.append((p[0], c.id, tag))
        chance, cid, tag = max(candidates)
        if chance == 0 and all(
            not signals(state, BY_ID[row["id"]], "none", False)[1]
            for row in panel["hand"]
        ):
            return {"op": "declare_no_play"}
        return {"op": "play", "card_id": cid, "tag": tag}

    def observe(self, result):
        receipt = result["receipt"]
        rows = (
            receipt
            if isinstance(receipt, list)
            else receipt.get("rivals", [])
            if isinstance(receipt, dict)
            else []
        )
        if isinstance(receipt, dict) and receipt.get("forced_pass"):
            t = self.rows[-1]["turn"] + 1 if self.rows else 0
            rows = [
                {
                    "turn": t,
                    "card": None,
                    "tag": "none",
                    "verdict": "exchange",
                    "cycle": None,
                },
                *rows,
            ]
        if rows:
            self.fit(self.epoch, rows, self.rows)
            self.rows.extend(rows)
