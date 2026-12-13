"""Authenticate a historical W11 journal with the exact business rules that issued it."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

MODULES = {
    "world.py",
    "graph.py",
    "outcomes.py",
    "ledger.py",
    "dossier.py",
    "exhibits.py",
}

VERIFY = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from as_played import ledger, outcomes
rows = ledger.verify_history(Path(sys.argv[2]))
issued = {label: window for window in range(2, 8) for label in outcomes.consequences(rows, window)}
print(json.dumps([rows, issued], allow_nan=False))
"""


def authenticate(database, freeze):
    certificate = json.loads(freeze)
    packed = Path(__file__).resolve().parents[1] / "evidence/receipt-engine-3.json.gz"
    modules = json.loads(gzip.decompress(packed.read_bytes()))
    if set(modules) != MODULES:
        raise ValueError("Incomplete historical receipt engine")
    with TemporaryDirectory() as tmp:
        package = Path(tmp) / "as_played"
        package.mkdir()
        (package / "__init__.py").touch()
        for name, content in modules.items():
            data = content.encode()
            if sha256(data).hexdigest() != certificate["inputs"]["source"][name]:
                raise ValueError(f"Historical {name} differs from the blind admission")
            (package / name).write_bytes(data)
        output = subprocess.check_output(
            [sys.executable, "-I", "-c", VERIFY, tmp, str(database.resolve())]
        )
    return json.loads(output)
