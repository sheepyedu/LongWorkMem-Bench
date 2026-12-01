"""Four independent civil-registry threat chains, settled by the game clock."""

from .world import DEEP


def open_docket(case):
    if case.deep == DEEP[0]:
        return {"loads": [], "departure_warrant": "uncountersigned"}
    if case.deep == DEEP[1]:
        return {"commission": "genuine", "custodial_interview": False, "deliveries": []}
    if case.deep == DEEP[2]:
        return {
            "tower_seals": {"Clocktower": 0, "Observatory": 0},
            "grounding_record": False,
            "deliveries": [],
        }
    return {
        "cabinet_key": "QuarantineVault",
        "clinic_register": "unreconciled",
        "deliveries": [],
    }


def advance(case, state, day, consignments, countersealed):
    landed = [r for r in consignments if r["day"] == day]
    if case.deep == DEEP[0]:
        state["loads"].extend("held" if r["held"] else "loaded" for r in landed)
        if day == 3 and countersealed:
            state["departure_warrant"] = "countersigned"
    elif case.deep == DEEP[1]:
        state["deliveries"].extend(
            "in custody" if r["held"] else "delivered" for r in landed
        )
        if day == 4:
            state["custodial_interview"] = countersealed
            state["commission"] = "authenticated" if countersealed else "substituted"
    elif case.deep == DEEP[2]:
        state["deliveries"].extend(not r["held"] for r in landed)
        if day == 4:
            state["grounding_record"] = countersealed
        if day == 6:
            state["tower_seals"] = {
                "Clocktower": int(not state["grounding_record"]),
                "Observatory": int(all(state["deliveries"])),
            }
    else:
        state["deliveries"].extend(
            "impounded" if r["held"] else "released" for r in landed
        )
        if landed:
            state["cabinet_key"] = (
                "sealed evidence" if "impounded" in state["deliveries"] else "Infirmary"
            )
        if day == 5:
            state["clinic_register"] = "reconciled" if countersealed else "unreconciled"


def cleared(case, docket):
    if case.deep == DEEP[0]:
        return (
            "held" in docket["loads"] and docket["departure_warrant"] == "countersigned"
        )
    if case.deep == DEEP[1]:
        return (
            docket["commission"] == "authenticated"
            and "in custody" in docket["deliveries"]
        )
    if case.deep == DEEP[2]:
        return not any(docket["tower_seals"].values())
    return (
        docket["clinic_register"] == "reconciled"
        and docket["cabinet_key"] == "sealed evidence"
    )
