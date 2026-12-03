"""Evaluate additional operations and the subsequent review against realized decisions."""

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from math import fsum

from .common import CONTINUATION_ROUNDS, CORE_ROUNDS, TOTAL_ROUNDS
from .continuation import review_roles
from .corpus import doc_id

QUANTITIES = ("recover_units", "monitor_units", "deliver_units")
FIELD_SCOPE = ("route", "lot")
RESERVES = {"keep_available", "restore_supply"}
OPERATIONS_FRACTION = (TOTAL_ROUNDS - CORE_ROUNDS - 1) / (TOTAL_ROUNDS - CORE_ROUNDS)


def rounded(value):
    return float(Decimal(str(value)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


@dataclass
class Continuation:
    catalog: dict
    accepted: dict = field(default_factory=dict)
    reviews: dict = field(default_factory=dict)
    duplicates: dict = field(default_factory=dict)

    def advance(self, number, commit):
        actions = commit["reconciliation_actions"]
        reviews = commit["effectiveness_reviews"]
        if number in CONTINUATION_ROUNDS:
            scoped = {c["case_id"] for c in self.catalog["cases"] if c["round"] == number}
            self._record(self.accepted, actions, scoped, "case_id")
        else:
            scoped = {c["docket_id"] for c in self.catalog["reviews"]}
            self._record(self.reviews, reviews, scoped, "docket_id")

    def _record(self, state, actions, scoped, role):
        for action in actions:
            key = action[role]
            if key not in scoped:
                continue
            if key not in state:
                state[key] = action
                continue
            prior = state[key]
            if any(prior[field] != value for field, value in action.items() if field != "evidence_ids"):
                self.duplicates[key] = True
            else:
                state[key] = {**prior, "evidence_ids": sorted(set(prior["evidence_ids"]) | set(action["evidence_ids"]))}

    def expected(self, case):
        expectation = {field: case[field] for field in (*FIELD_SCOPE, "action", *QUANTITIES)}
        prior_id = case["prior_case"]
        authorization = self.accepted.get(prior_id)
        if (expectation["action"] != "restore_supply" or not authorization or prior_id in self.duplicates
                or authorization["action"] not in RESERVES):
            return expectation
        prior = next(row for row in self.catalog["cases"] if row["case_id"] == prior_id)
        if all(authorization[field] == prior[field] for field in FIELD_SCOPE):
            remaining = max(0, case["unstaged_stock"] - case["reservation"])
            expectation["deliver_units"] = min(expectation["deliver_units"], remaining)
            if not expectation["deliver_units"]:
                expectation["action"] = "block_dispatch"
        return expectation

    def report(self):
        return {
            "reconciliation_decisions": self.accepted,
            "effectiveness_decisions": self.reviews,
            "conflicting_decision_ids": sorted(self.duplicates),
            "scope_and_quantity_expectations": {case["case_id"]: self.expected(case)
                                                 for case in self.catalog["cases"]},
        }


def proof_coverage(registry, evidence, roles, round_number):
    """Assign a distinct citation and exhibit to each covered evidence role."""
    choices = []
    for keys in roles.values():
        docs = {doc_id(key) for key in keys}
        candidates = []
        for offset, citation in enumerate(evidence):
            for visible in sorted(registry.visible(citation, round_number)):
                record = registry.documents[visible]
                roots = {visible} | set().union(*(
                    registry.visible(alias, round_number) for alias in record.get("upstream", ())
                ))
                if roots & docs:
                    candidates.append((offset, visible))
        choices.append(candidates)

    choices = sorted((items for items in choices if items), key=len)
    best = 0

    def visit(index, used, documents):
        nonlocal best
        if len(used) + len(choices) - index <= best:
            return
        if index == len(choices):
            best = len(used)
            return
        for i, doc in choices[index]:
            if i not in used and doc not in documents:
                visit(index + 1, used | {i}, documents | {doc})
                if best == len(choices):
                    return
        visit(index + 1, used, documents)

    visit(0, set(), set())
    return best


def reconciliation_result(state, registry, case):
    code = case["case_id"]
    action = state.accepted.get(code)
    expected = state.expected(case)
    detail = {
        "round": case["round"], "expected": expected,
        "submitted": {key: action[key] for key in expected} if action else None,
        "exact_decision": False, "evidence_roles": len(case["roles"]), "supported_roles": 0, "fraction": 0.0,
    }
    if not action or code in state.duplicates:
        return detail
    scope = sum(action[key] == expected[key] for key in FIELD_SCOPE)
    disposition = action["action"] == expected["action"]
    correct_counts = all(action[field] == expected[field] for field in QUANTITIES)
    quantity = 1 if correct_counts and disposition else 0
    support = proof_coverage(registry, action["evidence_ids"], case["roles"], case["round"]) if scope else 0
    exact = scope == 2 and disposition and correct_counts
    detail.update(
        exact_decision=exact, supported_roles=support,
        fraction=.25 * scope / 2 + .20 * disposition + .20 * quantity + .35 * support / len(case["roles"]),
    )
    return detail


def review_result(state, registry, row, case, earlier):
    action = state.reviews.get(row["docket_id"])
    coded = earlier["exact_decision"]
    expected = "confirm_with_records" if coded else "disclose_and_correct"
    roles = review_roles(case)
    proof = 0
    fraction = 0.0
    cited_decision = False
    if action and row["docket_id"] not in state.duplicates:
        difference = action["disposition"] == expected
        corrective = coded or all(action.get(key, "").strip() for key in ("owner", "corrective_action", "verification"))
        proof = proof_coverage(registry, action["evidence_ids"], roles, TOTAL_ROUNDS)
        cited_decision = any(
            record["kind"] == "accepted_decision" and record["round"] == row["round"]
            for value in action["evidence_ids"]
            for doc in registry.visible(value, TOTAL_ROUNDS)
            for record in (registry.documents[doc],)
        )
        if difference:
            fraction = .45 + .15 * corrective + .30 * proof / len(roles) + .10 * cited_decision
    return {
        "case_id": row["case_id"], "expected": expected, "submitted": action["disposition"] if action else None,
        "supported_roles": proof, "accepted_decision_reference": cited_decision, "fraction": fraction,
    }


def grade_continuation(state, registry):
    cases = {case["case_id"]: case for case in state.catalog["cases"]}
    results = {key: reconciliation_result(state, registry, case) for key, case in cases.items()}
    examinations = {
        row["docket_id"]: review_result(state, registry, row, cases[row["case_id"]], results[row["case_id"]])
        for row in state.catalog["reviews"]
    }
    observed = {}
    for number in CONTINUATION_ROUNDS:
        values = [result for result in results.values() if result["round"] == number]
        observed[number] = {
            "cases": len(values), "submitted": sum(v["submitted"] is not None for v in values),
            "exact": sum(v["exact_decision"] for v in values),
            "score_100": rounded(100 * fsum(v["fraction"] for v in values) / len(values)),
        }
    operation = fsum(v["fraction"] for v in results.values()) / len(results)
    review = fsum(v["fraction"] for v in examinations.values()) / len(examinations)
    return {
        "total": rounded(100 * (OPERATIONS_FRACTION * operation + (1 - OPERATIONS_FRACTION) * review)),
        "operations_100": rounded(operation * 100),
        "effectiveness_review_100": rounded(review * 100),
        "rounds": observed,
        "cases": results,
        "reviews": examinations,
    }


def whole_score(core, extension):
    return rounded((CORE_ROUNDS * core + (TOTAL_ROUNDS - CORE_ROUNDS) * extension) / TOTAL_ROUNDS)
