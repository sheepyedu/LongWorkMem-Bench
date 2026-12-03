"""Reconcile physical carrier copies to the merchant order population across a sealed cut."""


def read(line, edition, opening, closing, keys, at):
    request = {"edition": edition, "opening": opening, "closing": closing, "traces": keys,
               "at": at, "age_limits_seconds": [3600, 86400, 129600]}
    result = line.request("dispatcher", "exposure-register", request)
    if result["edition"] != edition or result["opening"] != opening or result["closing"] != closing:
        raise ValueError("dispatch opinion used a different pair of archives")
    for side in ("before", "after"):
        book = result[side]
        if [r["trace"] for r in book["entries"]] != sorted(keys):
            raise ValueError("dispatch opinion omitted a merchant receipt")
        if sum(book["commercial_dispositions"].values()) != len(keys):
            raise ValueError("physical carrier copies inflated the commercial population")
    repeated = line.request("dispatcher", "exposure-register", {**request, "traces": list(reversed(keys))})
    if repeated != result:
        raise ValueError("request ordering changed a signed dispatch opinion")
    return result


def monthly(line, edition, cuts, keys, delivered, acceptance):
    opening, intake, closed = cuts
    if set(keys) != set(delivered):
        raise ValueError("the external banking book and admission book cover different receipts")
    count = len(keys)
    observations = []
    # Re-read the same confirmed cuts at the exact service deadline and just before it.
    for elapsed, band in [(3599, 0), (3600, 1), (129600, 3)]:
        at = acceptance + elapsed
        intake_report = read(line, edition, opening, intake, keys, at)
        before, after = intake_report["before"], intake_report["after"]
        if before["commercial_dispositions"] != {"unseen": count}:
            raise ValueError("a new merchant order appeared before admission")
        bands = [0, 0, 0, 0]
        bands[band] = count
        if after["business_age_bands"] != bands or after["physical_dispositions"] != {"available": count}:
            raise ValueError("archived unworked carrier book disagrees with the original desk admission")
        if any(r["first_admission"] != acceptance or r["age_seconds"] != elapsed for r in after["entries"]):
            raise ValueError("merchant ageing was reset by a later read of the original desk")
        finish = read(line, edition, intake, closed, keys, at)
        if finish["before"] != after or finish["after"]["commercial_dispositions"] != {"retired": count}:
            raise ValueError("the two carrier cuts disagree on orders handed to the bank")
        observations.append((elapsed, count, band, intake_report["seal"], finish["seal"]))
    return observations
