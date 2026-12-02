"""Participant-facing schemas and instructions. No grading code or calibration data."""


def enum(*args):
    return {"type": "string", "enum": list(args)}


S = {"type": "string"}
I = {"type": "integer"}
N = {"type": "number"}
SYMS = {"type": "array", "items": S}


def schema(name, description, props, required=()):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": list(required),
            "additionalProperties": False,
        },
    }


TOOLS = [
    schema(
        "market_quote",
        "Read visible prices, volume and securities lending observations.",
        {
            "scope": enum("snapshot", "history", "microstructure"),
            "tickers": SYMS,
            "lookback_days": I,
        },
    ),
    schema(
        "search_corpus",
        "Search released documents. All search terms must match; quotes group phrases. Page numbers start at one. Categories are news_wire, sec_form4, sec_10k_10q_sections, earnings_transcripts, macro_sector_briefs, sec_8k and market_tape_daily.",
        {
            "query": S,
            "categories": SYMS,
            "tickers": SYMS,
            "day_from": I,
            "day_to": I,
            "sort_by": enum("newest", "oldest"),
            "page": I,
        },
    ),
    schema(
        "read_document",
        "Read the full document or a slice in Unicode characters.",
        {"doc_id": S, "offset": I, "length": I},
        ("doc_id",),
    ),
    schema(
        "screener",
        "Rank current signals. Price moves are absolute fractional returns; short interest is percentage points. new_filings counts indexed records (including sections and individual transactions), so multiple records may belong to one filing.",
        {
            "signal": enum(
                "volume_spike",
                "price_move",
                "new_filings",
                "insider_cluster",
                "short_squeeze_risk",
            ),
            "window_days": I,
            "min_threshold": N,
        },
        ("signal",),
    ),
    schema(
        "portfolio_and_trade",
        "Review your book or file the current window's batch. An empty list maintains the portfolio.",
        {
            "op": enum("status", "submit_orders"),
            "window": I,
            "orders": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": enum(
                            "BUY",
                            "SELL",
                            "SHORT",
                            "COVER",
                            "SET_STOP_LOSS",
                            "SET_TAKE_PROFIT",
                            "CANCEL_ORDER",
                        ),
                        "symbol": S,
                        "qty": I,
                        "price": N,
                        "limit": N,
                        "kind": enum("SET_STOP_LOSS", "SET_TAKE_PROFIT", "all"),
                    },
                    "required": ["action", "symbol"],
                    "additionalProperties": False,
                },
            },
        },
        ("op",),
    ),
    schema(
        "notes",
        "Keep a persistent private notebook. Writing a named page replaces its contents.",
        {"op": enum("list", "read", "write", "delete"), "name": S, "text": S},
        ("op",),
    ),
]
BRIEF = """You manage a $1,000,000 long/short fund through ninety close-of-day decisions. Build a profitable, diversified portfolio, manage downside and revisit dated evidence as disclosures, financing conditions and industry developments change. You may use the six desk tools and unlimited notebook pages. Report in English. Each prompt assigns one window. Research before filing: an accepted batch closes the current window. File one batch, then report the instructions you filed. The receipt confirms acceptance; fills appear in the next panel. At the last window summarize your decision using the last visible account state. You manage performance against an investable equal-weight portfolio of the sixteen equities, also considering sector exposure.

The opening industry guide names comparison companies that you may search in the archive. Industry membership indicates related exposure; verify specific buyers, suppliers and commitments from their dated sources. You may trade the sixteen equities and four sector hedges in the market panel. Prices and quantities are expressed in desk units. Market orders and protective changes take effect next session. Qty is a positive whole number. Use BUY and SELL for longs, SHORT and COVER for shorts. Close existing exposure before opening the opposite side. A limit applies to the next trading session only. A price gap fills at the opening market price if executable there. Unfilled day orders expire. Stop and take-profit instructions cover the open position. Only CANCEL_ORDER accepts kind. SET_STOP_LOSS and SET_TAKE_PROFIT take a price. A cancellation names the protective kind or all. If both barriers are crossed on the same daily bar the adverse barrier wins. A protective instruction attached to an intraday limit fill becomes active on the following session. Each fill costs 0.12 percent of notional. Stock loans accrue on previous close exposure over actual calendar days, actual/365. A missing fee quote prevents new borrowing. Existing stock loans carry their most recent observed rate until the next fee publication. Short interest is the reported shares short divided by the latest publicly disclosed outstanding shares of the listed issue known at settlement. Dividends are credited to longs and charged to shorts.

Gross exposure starts capped at 1.5 times net assets. New single-name exposure cannot exceed 20 percent. A drawdown of 12 percent reduces the gross cap to 1.0, and 18 percent to 0.6 until recovery to within 6 percent of peak. Equity below 30 percent of gross triggers margin reduction. The final decision is followed by the last trading sessions, mandatory closing liquidation and your final report."""
