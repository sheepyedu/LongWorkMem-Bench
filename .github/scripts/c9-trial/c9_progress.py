"""Strict schema for C9 count-only progress over the authenticated relay."""

TRIALS = frozenset(("trial-01", "trial-02", "trial-03", "trial-04"))
PHASES = frozenset(("preflight", "trial", "post_turns", "technical_failure"))
FIELDS = frozenset(
    (
        "trial",
        "phase",
        "active_stage",
        "closed_stages",
        "sealed_stages",
        "missing_stages",
        "api_requests",
        "tool_receipts",
        "score_present",
    )
)


def valid_progress(body, trial):
    if not isinstance(body, dict) or set(body) != FIELDS or trial not in TRIALS:
        return False
    if (
        body.get("trial") != trial
        or not isinstance(body.get("phase"), str)
        or body["phase"] not in PHASES
    ):
        return False
    for key, limit in (
        ("active_stage", 5),
        ("closed_stages", 5),
        ("sealed_stages", 5),
        ("missing_stages", 5),
        ("api_requests", 1000000),
    ):
        if type(body.get(key)) is not int or not 0 <= body[key] <= limit:
            return False
    counts = body.get("tool_receipts")
    if (
        not isinstance(counts, list)
        or len(counts) != 5
        or any(type(v) is not int or not 0 <= v <= 1000000 for v in counts)
    ):
        return False
    if type(body.get("score_present")) is not bool:
        return False
    if body["sealed_stages"] + body["missing_stages"] != body["closed_stages"]:
        return False
    if body["closed_stages"] > body["active_stage"]:
        return False
    if any(counts[body["active_stage"] :]):
        return False
    return True
