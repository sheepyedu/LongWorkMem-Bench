"""Render the current desk's incoming briefing papers for both native clients."""

import hashlib

MIN_PACKET_BYTES = 64_000


def render(session):
    if session.phase != "investigating":
        raise ValueError("Dispatch papers can only be rendered for an open round.")
    number = session.round_number
    papers = [item for item in session.releases
              if item.round == number and item.path.split("/", 1)[0] in {
                  "comms", "deals", "registers", "ops_logs",
              }]
    # The desk subscribes to multiple source systems. A stable path-based
    # ordering supplies mixed reports without considering their contents.
    papers.sort(key=lambda item: hashlib.sha256(item.path.encode()).digest())
    entries = []
    size = 0
    for item in papers:
        entries.append(f"\n--- BEGIN /desk/{item.path} ---\n{item.body.decode()}--- END ---\n")
        size += len(item.body)
        if size >= MIN_PACKET_BYTES:
            break
    if size < MIN_PACKET_BYTES:
        raise ValueError(f"Round {number} does not have enough dispatch papers.")
    heading = ("\n\nIncoming desk papers for this round follow. Their original files "
               "and the rest of the cumulative archive are available under /desk. "
               "Use the current panel to identify the live queue. The papers include "
               "routine work from all four business lines.\n")
    return heading + "".join(entries)
