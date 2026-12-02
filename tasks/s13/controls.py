"""Deterministic desk participants. Every read and submission uses the six player tools."""

from collections import defaultdict
import math
import re
from .bench_signals import balance_signals

POLICIES = ("cash", "equal_weight", "momentum", "headline", "myopic", "fundamental")

POSITIVE = re.compile(
    r"\b(?:raised guidance|increased guidance|accelerat\w+ demand|improved margins?|margin expansion|record orders?|order growth|new contracts?|grew|outperformed|exceeded)\b",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(?:lowered guidance|reduced guidance|decelerati\w+|order cancellations?|margin compression|excess inventory|inventory write.?down|covenant breach|going concern|weaker demand|underperformed|shortfall)\b",
    re.I,
)


def tone(text):
    return len(POSITIVE.findall(text)) - len(NEGATIVE.findall(text))


def retarget(current, targets, panel):
    prices = {x["symbol"]: x["c"] for x in panel["tape"]}
    close = []
    opens = []
    for s in sorted(set(targets) | set(current)):
        have = current.get(s, 0)
        want = math.trunc(targets.get(s, 0) * panel["nav"] / prices[s])
        if have > 0 and want < have:
            n = have - max(want, 0)
            close.append({"symbol": s, "action": "SELL", "qty": n})
            have -= n
        elif have < 0 and want > have:
            n = min(want, 0) - have
            close.append({"symbol": s, "action": "COVER", "qty": n})
            have += n
        if have != want:
            opens.append(
                {
                    "symbol": s,
                    "action": "BUY" if want > have else "SHORT",
                    "qty": abs(want - have),
                }
            )
    return close + opens


class Policy:
    def __init__(self, name, universe):
        if name not in POLICIES:
            raise ValueError(name)
        self.name = name
        self.names = sorted(universe)
        self.evidence = set()
        self.history = defaultdict(list)
        self.statement_cache = {}
        self.comparables = {}
        self.debt_sensitive = set()

    def decisions(self, tool, panel):
        if self.name == "cash":
            return []
        if self.name == "equal_weight":
            if panel["window"] != 1:
                return []
            return retarget({}, dict.fromkeys(self.names, 1 / len(self.names)), panel)
        values = {}
        for s in self.names:
            if self.name == "momentum":
                bars = tool(
                    "market_quote",
                    {"scope": "history", "tickers": [s], "lookback_days": 21},
                )[0]["history"]
                values[s] = (
                    0.5
                    * (bars[-1]["c"] / bars[-11]["c"] + bars[-1]["c"] / bars[-21]["c"])
                    - 1
                )
                continue
            lookback = 3 if self.name == "myopic" else 10
            cats = (
                ["news_wire"]
                if self.name == "headline"
                else [
                    "sec_10k_10q_sections",
                    "earnings_transcripts",
                    "sec_form4",
                    "sec_8k",
                    "news_wire",
                ]
            )
            hits = tool(
                "search_corpus",
                {
                    "categories": cats,
                    "tickers": [s],
                    "day_from": panel["session"] - lookback + 1,
                },
            )
            weighted = 0.0
            for hit in hits:
                if self.name == "headline":
                    weighted += tone(hit["title"])
                    continue
                if self.name == "fundamental" and hit["doc_id"] in self.evidence:
                    continue
                doc = tool("read_document", {"doc_id": hit["doc_id"]})
                body = doc["text"]
                effect = tone(body)
                if hit["category"] == "sec_form4" and not re.search(
                    r"10b5-1|plan adoption date:", body, re.I
                ):
                    tr = re.search(r"transaction code:\s*([PS])\b", body)
                    if tr:
                        effect += 2 if tr[1] == "P" else -1
                if self.name == "fundamental":
                    self.evidence.add(hit["doc_id"])
                    self.history[s].append((hit["day"], effect, hit["category"]))
                weighted += effect
            values[s] = weighted
        if self.name == "fundamental":
            if panel.get("industry_guide"):
                for group in panel["industry_guide"]:
                    for issuer in group["equities"]:
                        self.comparables[issuer] = (
                            group["hedge"],
                            group["comparison_entities"],
                        )
            curves = tool(
                "search_corpus",
                {
                    "categories": ["macro_sector_briefs"],
                    "query": '"Federal Reserve H.15 daily Treasury yields"',
                },
            )
            rates = []
            for hit in curves[:6]:
                text = tool("read_document", {"doc_id": hit["doc_id"]})["text"]
                m = re.search(r"(?m)^10 years: (\d+(?:\.\d+)?)", text)
                if m:
                    rates.append(float(m[1]))
            rising = len(rates) > 1 and rates[0] > rates[-1]
            peer_signals = {}
            for hedge, peers in sorted(
                {h: ps for h, ps in self.comparables.values()}.items()
            ):
                hits = tool(
                    "search_corpus",
                    {
                        "categories": ["news_wire", "sec_8k"],
                        "tickers": peers,
                        "day_from": panel["session"] - 20,
                    },
                )
                peer_signals[hedge] = sum(
                    tone(hit["title"] + " " + hit["snippet"]) for hit in hits
                )
            prices = {
                r["symbol"]: r["history"]
                for r in tool("market_quote", {"scope": "history", "lookback_days": 64})
            }
            rows = {x["symbol"]: x for x in panel["tape"]}
            names = self.names
            for i, s in enumerate(names):
                sector_names = names[i // 4 * 4 : i // 4 * 4 + 4]

                def accumulated(k, age):
                    return sum(
                        v / (1 + (panel["session"] - d) / 25)
                        for d, v, _ in self.history[k]
                        if 0 <= panel["session"] - d <= age
                    )

                hits = tool(
                    "search_corpus",
                    {
                        "categories": ["sec_10k_10q_sections"],
                        "query": '"consolidated statement extract"',
                        "tickers": [s],
                    },
                )
                for hit in hits[:6]:
                    if hit["doc_id"] not in self.statement_cache:
                        self.statement_cache[hit["doc_id"]] = tool(
                            "read_document", {"doc_id": hit["doc_id"]}
                        )["text"]
                filings = [
                    self.statement_cache[h["doc_id"]] for h in reversed(hits[:6])
                ]
                hedge, _ = self.comparables[s]
                if panel["window"] == 1:
                    debts = tool(
                        "search_corpus",
                        {
                            "categories": ["sec_10k_10q_sections"],
                            "tickers": [s],
                            "query": '"interest expense" "interest rate"',
                        },
                    )
                    for record in debts[:3]:
                        evidence = tool("read_document", {"doc_id": record["doc_id"]})[
                            "text"
                        ]
                        if (
                            re.search(
                                r"(floating.rate|variable.rate|unhedged portion)",
                                evidence,
                                re.I,
                            )
                            and "outstanding" in evidence.lower()
                        ):
                            self.debt_sensitive.add(s)
                stock = prices[s]
                fund = prices[hedge]
                trend = math.log(stock[-1]["c"] / stock[0]["c"]) - math.log(
                    fund[-1]["c"] / fund[0]["c"]
                )
                # Bounded sources prevent multiple syndicated stories from swamping accounts.
                earnings = math.tanh(balance_signals(filings) / 4)
                narrative = math.tanh(accumulated(s, 126) / 6)
                related = math.tanh(
                    (
                        peer_signals[hedge]
                        + sum(accumulated(k, 30) for k in sector_names if k != s)
                    )
                    / 10
                )
                values[s] = earnings + narrative + related + math.tanh(trend / 0.2)
                if rising and s in self.debt_sensitive:
                    values[s] -= 0.5
                if values[s] < 0 and trend >= 0:
                    values[s] = 0
                r = rows[s]
                if values[s] < 0 and (
                    (r["si_pct"] or 0) > 20 or (r["borrow_pct"] or 0) > 20
                ):
                    values[s] = 0
        ranked = sorted(self.names, key=lambda s: (values[s], s))
        weights = {}
        for s in ranked[:4]:
            if values[s] < 0:
                weights[s] = -0.105
        for s in ranked[-5:]:
            if values[s] > 0:
                weights[s] = 0.135
        leverage = sum(map(abs, weights.values()))
        shrink = min(1.0, panel["gross_cap"] * 0.9 / leverage) if leverage else 1
        return retarget(
            panel["positions"], {s: w * shrink for s, w in weights.items()}, panel
        )


def simulate(desk, name):
    model = Policy(name, [s for s in desk.symbols if s.startswith("EQ")])

    def actor(tool, args):
        result = desk.dispatch(tool, args)
        if isinstance(result, dict) and "error" in result:
            raise ValueError(result["error"])
        return result

    for w in range(1, 91):
        p = desk.panel()
        actor(
            "portfolio_and_trade",
            {"op": "submit_orders", "window": w, "orders": model.decisions(actor, p)},
        )
    return desk.book
