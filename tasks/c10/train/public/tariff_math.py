"""Calculate an agreed tariff. Selection and historical resolution are caller-owned."""
from fractions import Fraction
from math import ceil, floor


def charge(offer, units):
    band = max((b for b in offer["bands"] if b["from_units"] <= units), key=lambda b:b["from_units"])
    if offer["method"] == "graduated":
        numerator = 0
        for i, piece in enumerate(offer["bands"]):
            stop = offer["bands"][i+1]["from_units"] if i+1 < len(offer["bands"]) else units
            numerator += max(0,min(stop,units)-piece["from_units"]-piece["free_units"])*piece["rate_bp"]
    else:
        basis = max(0,units-band["free_units"])
        if offer["method"] == "block":
            step = offer["block_units"]
            basis = ((basis+step-1)//step)*step
        numerator = basis*band["rate_bp"]
    fraction = Fraction(numerator, 10000)
    rounded = {"half-even": round, "ceiling": ceil, "floor": floor}[offer["rounding"]](fraction)
    return min(band["maximum_units"],max(offer["minimum_units"],rounded+band["fixed_units"]))
