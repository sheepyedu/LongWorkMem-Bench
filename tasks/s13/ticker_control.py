"""No-document, real-ticker control using the same matched market paths and six tool interfaces."""

import sqlite3
from .masking import universe


def make_vault(source, target):
    if target.exists():
        raise FileExistsError(target)
    src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    dest = sqlite3.connect(target)
    src.backup(dest)
    src.close()
    with dest:
        dest.execute("DELETE FROM tags")
        dest.execute("DELETE FROM docs")
        dest.execute("INSERT INTO ft(ft) VALUES('rebuild')")
    dest.execute("VACUUM")
    if (
        dest.execute("SELECT count(*) FROM docs").fetchone()[0]
        or dest.execute("SELECT count(*) FROM ft_data WHERE id>10").fetchone()[0]
    ):
        raise ValueError("Document text is present in no-vault control")
    dest.close()


class TickerSeat:
    def __init__(self, seat):
        self.seat = seat
        self.codes = {
            k: v for k, v in universe().items() if v.startswith(("EQ", "ETF-"))
        }
        self.reverse = {v: k for k, v in self.codes.items()}

    def public(self, value):
        if isinstance(value, list):
            return [self.public(v) for v in value]
        if isinstance(value, dict):
            return {
                self.reverse.get(k, k): self.public(v)
                for k, v in value.items()
                if k != "industry_guide"
            }
        if isinstance(value, str):
            return self.reverse.get(value, value)
        return value

    def request(self, row):
        if row.get("command") == "tool":
            t = row["tool"]
            args = row["args"]
            if t == "search_corpus":
                return []
            if t == "read_document":
                return {"error": "No documents are available in this condition"}
            if t == "screener" and args.get("signal") in (
                "new_filings",
                "insider_cluster",
            ):
                return []
            if t == "notes":
                return self.seat.request(row)
            args = dict(args)
            if "tickers" in args:
                try:
                    args["tickers"] = [self.codes[s] for s in args["tickers"]]
                except (KeyError, TypeError):
                    return {"error": "Unknown ticker"}
            if "orders" in args:
                try:
                    args["orders"] = [
                        {**o, "symbol": self.codes[o["symbol"]]} for o in args["orders"]
                    ]
                except (TypeError, KeyError):
                    return {"error": "Unknown ticker or malformed order"}
            row = {**row, "args": args}
        result = self.seat.request(row)
        return result if row.get("command") == "settlement" else self.public(result)


def verify_control(primary, control):
    if not control.is_file():
        raise ValueError("Missing no-document control vault")
    c = sqlite3.connect(control.resolve().as_uri() + "?mode=ro", uri=True)
    c.execute(
        "ATTACH DATABASE ? AS full_tape", (primary.resolve().as_uri() + "?mode=ro",)
    )
    if c.execute("SELECT count(*) FROM main.docs").fetchone()[0] != 0:
        raise ValueError("Control contains documents")
    for table in ("sessions", "instruments", "bars", "micro_publication"):
        for first, second in [("main", "full_tape"), ("full_tape", "main")]:
            if c.execute(
                f"SELECT * FROM {first}.{table} EXCEPT SELECT * FROM {second}.{table} LIMIT 1"
            ).fetchone():
                raise ValueError("Control market differs in " + table)
    c.close()


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    cli = argparse.ArgumentParser()
    cli.add_argument("primary", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    make_vault(args.primary, args.output)
    verify_control(args.primary, args.output)
