def _imprint(text):
    from hashlib import sha256
    return sha256(text.encode("utf-8")).hexdigest()


def _book_id(r):
    label = r.get("book")
    if not isinstance(label, str) or not label.strip() or len(label) > 128:
        raise ValueError("supply the book's printed identifier")
    return label
