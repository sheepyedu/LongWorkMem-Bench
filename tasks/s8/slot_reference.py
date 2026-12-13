"""Public clerk's capacity book. Operates on already issued offer sheets."""


class BookingClerk:
    def __init__(self):
        self.options = {}
        self.links = {}
        self.receipts = {}

    def ingest(self, text):
        for line in text.splitlines():
            bits = line.split(" | ")
            if len(bits) == 3 and bits[0] in ("SELECT", "AMEND"):
                options = self.options.setdefault(bits[1], {})
                for assignment in bits[2].split():
                    label, resources = assignment.split("=")
                    options[label] = tuple(resources.split("/"))
            if len(bits) == 3 and bits[0] == "LINK":
                self.links[bits[1], bits[2][0]] = bits[2]

    def reserve(self, text):
        call = next(
            (
                line
                for line in text.splitlines()
                if line.startswith("Booking call in service order: ")
            ),
            None,
        )
        if not call:
            return []
        tickets = call.split(": ")[1].split()
        candidates = {
            (k, p): (k, *resources)
            for k in tickets
            for p, resources in self.options[k].items()
        }
        columns = {}
        for row, resources in candidates.items():
            for resource in resources:
                columns.setdefault(resource, set()).add(row)

        def cover(pending):
            if not pending:
                return []
            key = min(pending, key=lambda k: len(pending[k]))
            for row in sorted(pending[key]):
                resources = candidates[row]
                excluded = set.union(*(pending[k] for k in resources))
                next_cols = {
                    k: rows - excluded
                    for k, rows in pending.items()
                    if k not in resources
                }
                solution = cover(next_cols)
                if solution is not None:
                    return [row, *solution]
            return None

        plan = cover(columns)
        if plan is None:
            raise ValueError("No compatible public manifest")
        box_for_ticket = {
            ticket: box for (box, stage), ticket in self.links.items() if stage == "r"
        }
        commands = []
        for ticket, choice in plan:
            if ticket.startswith("k"):
                commands.append(["bookslot", ticket, choice])
            else:
                original = self.links[box_for_ticket[ticket], "k"]
                commands.append(["bookreturn", ticket, choice, self.receipts[original]])
        return commands
