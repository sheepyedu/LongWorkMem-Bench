"""Published procedural briefs for the third blinded text-seat condition."""

BRIEFS = (
    "Recover your belongings in the hotel room, then meet the witness and your partner downstairs.",
    "Inspect the yard, the tracks and the recovered exhibit. Examine its components before discussing the examination.",
    "Revisit the hotel group, interview the upstairs witness and reconstruct the possible sites at the guest-room window.",
    "Investigate the village lodging, inspect the Feld opening and its occupant's belongings, and visit the coastal overlook at Land's End.",
    "Attend the plaza confrontation and return to the guest room. Inspect the note and revisit the window.",
    "Cross from the village landing. Inspect the man's exhibit, compare it with the forensic examination and visit the reeds. Investigate both the movement there and the reed bed itself.",
    "Return to the village and speak to your precinct colleagues.",
)


def public_brief(view):
    chapter = view.get("chapter")
    if chapter and 1 <= chapter <= len(BRIEFS):
        view["assignment"] = BRIEFS[chapter - 1]
    elif chapter and "assignment" in view:
        view["assignment"] += (
            " Use consult to register the relevant passages in each named source. "
            "Use a catalogue to choose a conversation, then pass its numeric ID and "
            "a search word together to find passages. A single search word with no "
            "conversation or speaker only matches catalogue titles. Reopening an "
            "old field record does not register a transcript."
        )
    return view
