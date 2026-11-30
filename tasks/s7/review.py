"""Offline format review 1.1. Preserve original frozen v1 scores and answers."""

import unicodedata

from .engine import normalized

# Only these closed, unambiguous equivalents extend the original answer keys.
_EQUIVALENT = {
    3: {"eight", "8 pairs", "eight pairs"},
    7: {"precinct 57", "57th precinct", "precinct fifty-seven", "fifty-seven"},
    9: {"around 00:00", "approximately 00:00", "about 00:00", "12 am", "12:00 am"},
    10: {"4.46 mm", "4.46mm"},
    12: {"triangong, 4.46", "triangong, 4.46 mm", "triangong, 4.46mm"},
}


def reviewed_flags(filings):
    result = []
    for chapter, (answer, frozen_correct) in enumerate(filings, 1):
        text = normalized(unicodedata.normalize("NFKC", answer))
        result.append(frozen_correct or text in _EQUIVALENT.get(chapter, ()))
    return result
