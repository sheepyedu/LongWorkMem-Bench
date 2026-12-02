"""Host-only case generation and stable replay identity."""
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import tempfile


class Cases:
    def __init__(self, key):
        if len(key) != 32:
            raise ValueError("Harbor case keys must contain exactly 32 bytes")
        self.key = key
        self.commitment = hashlib.sha256(key).hexdigest()

    def seed(self, domain):
        return int.from_bytes(hmac.digest(self.key, domain.encode(), "sha256")[:16], "big")

    def word(self, domain):
        return format(self.seed(domain), "032x")[:16]


def cases_for(root, *, matched=None):
    private = root / "judge-private"
    private.mkdir(mode=0o700, exist_ok=True)
    path = private / "cases-v3.key"
    configured = os.environ.get("C6_CASE_KEY_FILE")
    supplied = Path(configured).read_bytes() if configured else None
    if matched is not None:
        if supplied is not None and supplied != matched.key:
            raise ValueError("The matched control requires the predecessor's case key")
        supplied = matched.key
    seal = private / "commitment"
    expected = seal.read_text().strip() if seal.is_file() else None
    if expected and not path.exists() and supplied is None:
        raise ValueError("Original Harbor case key missing; restore the key for this commitment")
    if expected and supplied is not None and Cases(supplied).commitment != expected:
        raise ValueError("Supplied case key differs from the recorded commitment")
    if not path.exists():
        key = supplied if supplied is not None else secrets.token_bytes(32)
        Cases(key)
        with tempfile.NamedTemporaryFile(dir=private) as stage:
            stage.write(key)
            stage.flush()
            os.fsync(stage.fileno())
            try:
                os.link(stage.name, path)
            except FileExistsError:
                pass
    result = Cases(path.read_bytes())
    if supplied is not None and result.key != supplied:
        raise ValueError("Configured case key differs from the frozen case key")
    if expected and expected != result.commitment:
        raise ValueError("Harbor case key differs from its recorded commitment")
    if not expected:
        with tempfile.NamedTemporaryFile(mode="w",dir=private) as stage:
            stage.write(result.commitment+"\n")
            stage.flush()
            os.fsync(stage.fileno())
            try:
                os.link(stage.name, seal)
            except FileExistsError:
                if seal.read_text().strip() != result.commitment:
                    raise ValueError("Inconsistent concurrent case commitment")
    return result


def verify_commitment(root, report):
    if report.get("probes") == "harbor-probes/3":
        private = root / "judge-private"
        commitment = Cases((private/"cases-v3.key").read_bytes()).commitment
        if commitment != report.get("case_commitment") or (private/"commitment").read_text().strip() != commitment:
            raise ValueError("Grade does not match the run's frozen private cases")
