"""Serialize measured single-host controls across both tasks."""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import tempfile


@contextmanager
def exclusive_measurement():
    endpoint=os.environ.get("LWM_SCORE_CONTEXT") or os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT") or "default"
    key=sha256(endpoint.encode()).hexdigest()[:12]
    path=Path(tempfile.gettempdir())/f"longworkmem-c10-c11-cpu-{key}.lock"
    with path.open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def observer_docker():
    context=os.environ.get("LWM_SCORE_CONTEXT")
    return ["docker","--context",context] if context else ["docker"]
