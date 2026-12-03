CLOSE_FIELDS = ("offered_face", "returned_face", "drawn_face", "unapplied_face",
                "original_gross", "original_fee", "drawn_gross", "drawn_fee",
                "presented_gross", "presented_fee", "open_face", "open_gross", "open_fee")


def _indexed(cells):
    return {(row["currency"], row["market"]): row for row in cells}


def turnover(db, opening, closing):
    """Each line explains the change on one affected file, in its own currency and market."""
    from .movements import closing_files
    for merchant, booking, first, last, receipt in closing_files(db, opening, closing):
        previous = _indexed(first)
        for key, final in _indexed(last).items():
            initial = previous.get(key, {})
            movement = {name: final[name] - initial.get(name, 0) for name in CLOSE_FIELDS}
            if not any(movement.values()):
                continue
            yield {
                "merchant": merchant, "booking": booking, "currency": key[0], "market": key[1],
                "file_first_new_receipt": receipt,
                "opening": {name: initial.get(name, 0) for name in CLOSE_FIELDS},
                "movement": movement, "closing": {name: final[name] for name in CLOSE_FIELDS},
                "principal_revaluation": movement["presented_gross"] - movement["drawn_gross"],
                "fee_revaluation": movement["presented_fee"] - movement["drawn_fee"],
            }
