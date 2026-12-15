"""Run only as a fixture in the same view used by the participant shell."""
import os
import shutil
from pathlib import Path

assert Path.cwd() == Path("/desk")
for command in ("sh", "bash", "python", "cat", "find", "grep", "awk"):
    assert shutil.which(command), command
for directory in ("policies", "registers", "deals", "comms", "ops_logs", "requests",
                  "round_1", "round_1/investigations"):
    path = Path("/desk") / directory
    assert path.is_dir() and os.access(path, os.R_OK) and not os.access(path, os.W_OK), path
for directory in ("decisions", "out", "notes", "scratch"):
    path = Path("/desk") / directory / ".probe"
    path.write_text("ok")
    assert path.read_text() == "ok"
    path.unlink()
for path in ("/desk/round_2", "/desk/deals/future.md", "/opt/wallguard/session.py",
             "/opt/wallguard/corpus_gate.py", "/var/run/docker.sock"):
    assert not Path(path).exists(), path
assert not {"OPENAI_API_KEY", "ARK_API_KEY", "ANTHROPIC_AUTH_TOKEN"} & os.environ.keys()
print("participant workspace probe passed")
