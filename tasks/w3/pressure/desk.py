"""Transactional fiscal ledger and remittance register."""
import ast
from collections import Counter
from fractions import Fraction
import operator
from pathlib import Path

from tasks.w3.desk import Desk as Base, DeskError, enum, fields, integer, key, read_jsonl
from tasks.w3.sources import wire
from .book import DISTRICTS, KEYS, PROPERTIES

TAX_KINDS = ("tax", "tax_review")
EVIDENCE = ("source_entry", "authority", "origin_notice", "production_receipt")
FIELDS = (*PROPERTIES, *EVIDENCE, "id", "action", "taxes", "remittance")


def evaluate(source):
    if not isinstance(source, str) or len(source) > 280:
        raise DeskError("Expression must be short text containing arithmetic and integer literals.")
    try:
        root = ast.parse(source, mode="eval")
    except (SyntaxError, ValueError) as error:
        raise DeskError("Invalid arithmetic expression.") from error
    if len(list(ast.walk(root))) > 100:
        raise DeskError("Arithmetic expression is too complex.")
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}

    def number(node):
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 10**16:
            return Fraction(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -number(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](Fraction(number(node.left)), Fraction(number(node.right)))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"roundc", "min", "max"}
                and not node.keywords and 1 <= len(node.args) <= 12):
            args = [number(arg) for arg in node.args]
            if node.func.id == "roundc" and len(args) == 1:
                x = args[0]
                return (1 if x >= 0 else -1) * ((abs(x) + Fraction(1, 2)) // 1)
            if node.func.id == "min":
                return min(args)
            if node.func.id == "max":
                return max(args)
        raise DeskError("Use integer literals, arithmetic, roundc, min or max.")
    try:
        n = number(root.body)
    except ZeroDivisionError as error:
        raise DeskError("Division by zero.") from error
    return int(n) if n.denominator == 1 and abs(n) < 2**53 else str(n)


class Desk(Base):
    def __init__(self, book, journal=None):
        super().__init__(book, journal)
        self.tax_receipts = {}
        self.tax_reviews = {}
        self.tax_current = {}
        self.tax_cash = {}
        self.first_tax = {}

    def initial_tax_receipt(self, docket):
        return self.first_tax.get(docket, f"TAX-CARRY-{docket}")

    def cutoff(self):
        super().cutoff()
        for case in self.book.initial[self.shift-1]:
            if case.identifier not in self.first_tax:
                receipt = self.initial_tax_receipt(case.identifier)
                self.first_tax[case.identifier] = receipt
                self.history[receipt] = {"receipt": receipt, "id": case.identifier, "action": "CARRY",
                                         "shift": self.shift}

    def status(self, args):
        section = args.get("section")
        if section == "calculate":
            expressions = args.get("expressions")
            if not isinstance(expressions, list) or not 1 <= len(expressions) <= 40:
                raise DeskError("Calculator accepts 1–40 independent expressions.")
            values = []
            for expression in expressions:
                try:
                    values.append({"value": evaluate(expression)})
                except DeskError as error:
                    values.append({"error": str(error)})
            return {"results": values}
        if section == "tax_history":
            values = args.get("keys")
            if not isinstance(values, list) or not 1 <= len(values) <= 20:
                raise DeskError("Tax history accepts 1–20 exact FX docket IDs.")
            records = {}
            for value in values:
                docket = key(value)
                receipt = self.first_tax.get(docket)
                records[docket] = ({"initial_receipt": receipt, "last_filing": self.tax_current.get(docket),
                                    "treasury": self.tax_cash.get(docket, {})} if receipt else None)
            return {"records": records}
        result = super().status(args)
        if section in (None, "current"):
            result["fiscal_submitted"] = [s.identifier for s in self.book.initial[self.shift-1]
                                          if s.identifier in self.tax_receipts]
            result["fiscal_reviews_submitted"] = [s.identifier for s, _ in self.book.reviews[self.shift-1]
                                                  if s.identifier in self.tax_reviews]
        return result

    def batch(self, args):
        kind = args.get("kind")
        if not isinstance(kind, str) or kind.lower() not in TAX_KINDS:
            return super().batch(args)
        kind = kind.lower()
        fields(args, ("batch_id", "kind", "rows"))
        token = key(args["batch_id"])
        rows = args["rows"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 40:
            raise DeskError("Provide 1–40 fiscal rows.")
        request = {"kind": kind, "rows": rows}
        pair = (self.shift, token)
        old = self.batches.get(pair)
        if old is not None:
            if old[0] != request:
                raise DeskError("This shift already used that batch ID for different contents.")
            return old[1]
        if self.final:
            raise DeskError("The shift cutoff has frozen new submissions.")
        results = []
        for row in rows:
            try:
                outcome = self.submit(row, kind == "tax_review")
                results.append({"accepted": True, **outcome})
            except DeskError as error:
                results.append({"accepted": False, "id": row.get("id") if isinstance(row, dict) else None,
                                "error": str(error)})
        answer = {"kind": kind, "batch_id": token, "rows": results}
        self.batches[pair] = (request, answer)
        return answer

    def submit(self, row, review):
        optional = ("previous_receipt",) if review else ()
        if not isinstance(row, dict):
            raise DeskError("Each fiscal row must be an object.")
        required = set((*FIELDS, *optional))
        missing, extra = required - set(row), set(row) - required
        if missing or extra:
            raise DeskError(f"Fiscal row fields: missing {sorted(missing)}, unexpected {sorted(extra)}.")
        identifier = key(row["id"])
        action = enum(row["action"], ("AMEND",) if review else ("FILE",))
        if review:
            match = next((s for s in self.book.reviews[self.shift-1] if s[0].identifier == identifier), None)
            if match is None:
                raise DeskError("Use an opened FR fiscal review docket.")
            docket = match[1].identifier
            if key(row["previous_receipt"]) != self.initial_tax_receipt(docket):
                raise DeskError("previous_receipt must match the actual original fiscal desk receipt.")
            destination = self.tax_reviews
        else:
            if identifier not in {s.identifier for s in self.book.initial[self.shift-1]}:
                raise DeskError("Use an opened FX original fiscal docket.")
            docket = identifier
            destination = self.tax_receipts
        if identifier in destination:
            raise DeskError("The fiscal docket already has an immutable receipt.")
        fields(row["taxes"], KEYS)
        taxes = {k: integer(amount, 0, 20_000_000_000) for k, amount in row["taxes"].items()}
        allowed_cartons = self.book.reference_files["Reference/Finance/label-families.csv"]
        if not isinstance(row["ndc"], str):
            raise DeskError("NDC is text.")
        presented = row["ndc"].strip()
        from tasks.w3.reference import csv_rows
        cartons = [x["carton"] for x in csv_rows(allowed_cartons)]
        directory = {x: x for x in cartons}
        for x in cartons:
            a, b, c = x.split("-")
            padded = (a.zfill(5), b.zfill(4), c.zfill(2))
            for alt in ("".join(padded), "-".join(padded), a+b+c):
                directory[alt] = x
        if presented not in directory:
            raise DeskError("NDC must identify a carton from the finance label shelf.")
        route = enum(row["route"], ("IV", "SC"))
        district = enum(row["jurisdiction"], tuple(DISTRICTS))
        products = tuple(sorted({x["brand"] for x in csv_rows(allowed_cartons)}))
        product = enum(row["product"], products)
        participants = {k: key(row[k]) for k in ("importer", "seller", "buyer")}
        if any(not value.startswith(prefix) for value, prefix in zip(participants.values(), ("IMP-", "SEL-", "BUY-"))):
            raise DeskError("Use the liable importer, seller and buyer account IDs in their own fields.")
        references = {k: key(row[k]) for k in EVIDENCE}
        movements = row["remittance"]
        if not isinstance(movements, list) or len(movements) > (40 if review else 22):
            raise DeskError("Use up to 22 original or 40 amendment remittance movements.")
        submitted = Counter()
        for movement in movements:
            m = fields(movement, ("ledger", "cents"))
            i = m["ledger"]
            if not isinstance(i, str) or len(i) > 95 or len(i.split("/")) != 3:
                raise DeskError("Remittance ledger must be AUTHORITY/ENTITY/COMPONENT.")
            authority, entity, component = i.strip().split("/")
            authority = enum(authority, ("CA", "WA", "CBP", "IRS"))
            account = f"{authority}/{key(entity)}/{enum(component, KEYS)}"
            submitted[account] += integer(m["cents"], -20_000_000_000, 20_000_000_000)
        cash = Counter(self.tax_cash.get(docket, {}))
        cash.update(submitted)
        actual = dict(sorted((k, v) for k, v in cash.items() if v))
        payments = dict(sorted((k, v) for k, v in submitted.items() if v))
        record = {"id": identifier, "action": action, "receipt": f"{'AMEND' if review else 'TAX'}-{identifier}",
                  "previous_receipt": self.initial_tax_receipt(docket) if review else None, "shift": self.shift,
                  "ndc": directory[presented], "route": route, "product": product, "jurisdiction": district,
                  **participants, **references, "taxes": taxes, "remittance": payments, "cash_after": actual}
        destination[identifier] = record
        self.tax_current[docket] = record
        self.tax_cash[docket] = actual
        self.history[record["receipt"]] = record
        if not review:
            self.first_tax[docket] = record["receipt"]
        return record


def replay(book, journal):
    from tasks.w3.desk import replay as replay_base
    return replay_base(book, journal, desk_type=Desk)
