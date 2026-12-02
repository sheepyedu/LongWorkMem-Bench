"""Classify a candidate executable that cannot boot without suppressing infrastructure failures."""
from contextlib import contextmanager
from .deployment import Fleet
from .proxy import Link
from .transport import CandidateError


class Unavailable:
    def call(self,r):raise CandidateError("candidate service unavailable")
    independent=call


@contextmanager
def customer(release,label):
    with Fleet() as f:
        try:f.start(label,release)
        except CandidateError:
            yield Unavailable();return
        with Link(f) as link:yield link.client(label)
