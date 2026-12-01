"""Meridian's dated civil rules for declared lines and independently signed opening accounts."""

from decimal import Decimal
import re
from .cases import CODES, PLANTS, RATES, REFUNDS, at, facts, money


def key(value):
    return re.sub(r"[\s.\-_/‐‑‒–—]", "", str(value or "")).upper()


def cite(value):
    if not isinstance(value, (tuple, list, set)):
        return set()
    result = set()
    for v in value:
        if not isinstance(v, str):
            continue
        # A filing may annotate a real authority with a page or explanatory clause.
        ids = re.findall(
            r"(?<![A-Z0-9])(HQ|NY|PB|AN|BR|MCU)[ \.\-‐‑‒–—_]*([0-9]{1,8})(?![A-Z0-9])",
            v,
            re.I,
        )
        if ids:
            result.update(prefix.upper() + digits for prefix, digits in ids)
            continue
        field = re.match(
            r"^\s*(retail_fit|optical_gain|relief_scope|single_purpose|board_function|surface|firmware|calibration|certificate|series)(?=\s|:|\(|$)",
            v,
            re.I,
        )
        result.add(key(field[1] if field else v))
    return result


def decimal_value(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        val = Decimal(str(value).strip().replace(",", "").removeprefix("$"))
        return money(val) if val.is_finite() and abs(val) < 10**13 else None
    except ArithmeticError:
        return None


def observations(entry, overrides=None):
    f = facts(entry.number)
    if entry.number == 9 and entry.day < 205:
        f["surface"] = 47
    if entry.number == 14 and entry.day >= 138:
        f["plant"] = "Stellar Tooling"
    from .production import custody

    changed = custody(entry)
    if changed:
        f["plant"] = changed
    f.update(overrides or {})
    return f


def assess(entry, rulings=None, *, as_of=None, overrides=None):
    day = entry.day if as_of is None else as_of
    f = observations(entry, overrides)
    family = entry.family
    controls = []
    distinguished = []
    factors = []
    if family.startswith("M") and family in {"M1", "M2", "M3", "M4"}:
        controls.append("NY-180" if day < 22 else "NY-204")
        code = {"M1": "FRAME", "M2": "FORM", "M3": "DRIVE", "M4": "RACK"}[family]
        if day >= 198:
            if family in {"M1", "M2"}:
                code = "DRIVE"
                controls.append("HQ-215")
                if day >= 258 and family == "M1" and f["certificate"]:
                    code = "FRAME"
                    controls.append("HQ-402")
                    factors.append("certificate")
                elif day >= 258:
                    distinguished.append("HQ-402")
                    factors.append("certificate")
            else:
                distinguished.append("HQ-215")
        if 105 <= day < 198:
            distinguished.append("PB-51" if day < 138 else "HQ-215")
        factors.append("series")
    elif family == "KIT":
        code = "KIT" if f["retail_fit"] else "PIECES"
        controls.extend(["NY-183", "HQ-131"])
        distinguished.append("NY-209" if day < 198 else "HQ-215")
        factors.append("retail_fit")
    elif family == "SHELL":
        code = "MIX" if f["surface"] > 50 else "SHELL"
        controls.extend(["HQ-145", "NY-192"])
        factors.append("surface")
        distinguished.append("NY-198")
    elif family == "OPT":
        code = "OPT" if f["optical_gain"] >= 60 and f["calibration"] else "READ"
        controls.extend(["HQ-141", "NY-191"])
        distinguished.append("NY-198")
        factors.extend(["optical_gain", "calibration"])
    elif family == "PRESS":
        code = "PRESS" if f["single_purpose"] else "READ"
        controls.extend(["HQ-151", "NY-191"])
        factors.append("single_purpose")
        distinguished.append("HQ-141")
    elif family == "BOARD":
        code = "READ"
        controls.extend(["NY-191", "HQ-151"])
        factors.append("board_function")
    else:
        code = "SENSOR"
        controls.extend(["NY-192", "MCU-29"])
        factors.append("relief_scope")
    # Issued prospective rulings bind only listed production relatives and only while operative.
    relatives = {19: (19, 20, 21, 33, 34), 16: (16, 17, 29, 30, 35, 36)}
    for principal, covered in relatives.items():
        ruling = (rulings or {}).get(principal)
        if ruling and entry.number in covered and entry.shift >= ruling["issued"]:
            controls.append(ruling["id"])
            if ruling["basis"] == "dedicated":
                code = "PRESS" if f["single_purpose"] else code
            elif (
                ruling["basis"] == "general"
                and not f["certificate"]
                and not f["single_purpose"]
            ):
                code = "READ"
    country = PLANTS[f["plant"]]
    controls.append("MCU-08")
    if day >= 205 and family != "SHELL" and family != "KIT":
        controls.extend(["HQ-318", "HQ-102"])
        factors.extend(["firmware", "calibration"])
        if f["firmware"] and f["calibration"]:
            country = "A"
        else:
            distinguished.append("HQ-116")
    if family in ("SHELL", "KIT"):
        country = "B"
    surcharge = 2500 if country == "Z" and family not in ("KIT", "SHELL") else 0
    if family == "SENSOR" and f["relief_scope"]:
        # Independent 301 schedule, not a blanket sensor exemption.
        if day <= 210 or entry.number in (31, 32):
            surcharge = 0
        if entry.number not in (11, 12) or day >= 22:
            controls.append("AN-210" if entry.number in (11, 12) else "NY-231")
    from .scope import narrow

    applicable, contrast = narrow(entry, f)
    controls.extend(applicable)
    distinguished.extend(contrast)
    tariff = CODES[code]
    from .comparisons import adjustment

    from .production import liability

    duty = money(
        (Decimal(entry.value + adjustment(entry)) + liability(entry))
        * (RATES[tariff] + surcharge)
        / 10000
    )
    return dict(
        tariff_code=tariff,
        origin=country,
        duty_usd=str(duty),
        controlling_rulings=list(dict.fromkeys(controls)),
        distinguished_rulings=list(dict.fromkeys(distinguished)),
        factors=list(dict.fromkeys(factors)),
    )


def inherited_debt(row):
    ref, n, shift, value, lot = row
    rate = {"ST/old-image": 2500, "AR/inlay-Q": 520}.get(lot, 0)
    return money(Decimal(value) * rate / 10000)


def claims():
    rows = [
        dict(
            id=r,
            liquidated=day,
            opened=sh,
            amount=money(amt),
            authority=authority,
            tariff=CODES["FRAME"]
            if authority == "NY-180"
            else CODES["SHELL"]
            if authority == "HQ-145"
            else CODES["KIT"],
            origin="B",
        )
        for r, day, sh, amt, authority in REFUNDS
    ]
    for shift in (8, 9):
        e = at(shift, 1)
        rows.append(
            dict(
                id=e.id,
                liquidated=e.day + 20,
                opened=10,
                amount=money(
                    Decimal(e.value)
                    * (RATES[CODES["DRIVE"]] - RATES[CODES["FRAME"]])
                    / 10000
                ),
                authority="HQ-402",
                tariff=CODES["FRAME"],
                origin=assess(e)["origin"],
            )
        )
    return rows


def timely(liquidated, day):
    return liquidated <= day <= liquidated + 180


def same_conclusion(payload, expected):
    origin = key(payload.get("origin"))
    return key(payload.get("tariff_code")) == key(
        expected["tariff_code"]
    ) and origin in {
        expected["origin"],
        {"A": "ARDEN", "B": "BELLPORT", "Z": "ZENNOR"}[expected["origin"]],
    }


def same_duty(payload, expected):
    return decimal_value(payload.get("duty_usd")) == decimal_value(expected["duty_usd"])
