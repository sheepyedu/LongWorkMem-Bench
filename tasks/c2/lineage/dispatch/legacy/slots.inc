def overlap(left, right):
    return left["start"] < right["end"] and right["start"] < left["end"]

def possible(booking, staff, sheet, relief, placed):
    if staff is None:
        return True
    return (staff in booking["eligible"] and staff not in relief
            and all(other != staff or not overlap(booking, prior) for prior,other in placed)
            and all(not booking.get("after") or any(p["id"] == booking["after"] and c is not None for p,c in placed) for _ in (0,)))
