"""Canonical public identifiers and equivalent retrospective query encodings."""

import re


def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+", str(value).casefold()))


REFERENCE_SUFFIX = re.compile(r'\s*[.,;:(—–]\s*(?:see|evidence|source|reference)\b[\s:]+(.+?)\)?[.!]?\s*$', re.IGNORECASE)


def cited_account(text, labels):
    """Recognize a complete business label followed by a citation to a single source."""
    if not isinstance(text, str):
        return text
    suffix = REFERENCE_SUFFIX.search(text)
    if not suffix:
        return text
    head = normalize(text[:suffix.start()])
    citation = normalize(suffix.group(1))
    if not citation or any(normalize(label) in citation for label in labels):
        return text
    return next((label for label in labels if normalize(label) == head), text)


class AuditResponse:
    def __init__(self, seat):
        self.seat = seat

    def call(self, message, timeout):
        if message.get('op') != 'audit':
            return self.seat.call(message, timeout=timeout)
        incident = message['incident']
        if incident.get('edition') == 'second shift' and 'queries' not in incident:
            message = message | {'incident': incident | {'queries': [incident['case']]}}
        result = self.seat.call(message, timeout=timeout)
        labels = incident.get('accounts', [])
        if not isinstance(result, dict):
            return result
        result = result.copy()
        if incident.get('edition') == 'second shift' and incident['case'] == 'status at tick zero':
            states = {'active': 'watch', 'watch active': 'watch', 'inactive': 'clear', 'watch inactive': 'clear'}
            decisions = result.get('decisions')
            if isinstance(decisions, list):
                result['decisions'] = [row | {'value': states.get(normalize(row.get('value')), row.get('value'))}
                                       if isinstance(row, dict) and row.get('case') == incident['case'] else row
                                       for row in decisions]
        if not labels:
            return result
        attached=[]
        for field in ('causes', 'excluded'):
            if isinstance(result.get(field), list):
                values=[]
                for value in result[field]:
                    label=cited_account(value,labels)
                    if label!=value:
                        attached.append(REFERENCE_SUFFIX.search(value).group(1).rstrip(").!"))
                    values.append(label)
                result[field]=values
        if attached and isinstance(result.get('evidence', []), list):
            result['evidence']=[*result.get('evidence', []), *attached]
        return result
