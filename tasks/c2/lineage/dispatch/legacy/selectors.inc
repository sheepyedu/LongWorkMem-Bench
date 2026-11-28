def advance_order(items):
    return sorted(items, key=lambda item: (item["start"], item["rank"] != "urgent", item["id"]))
