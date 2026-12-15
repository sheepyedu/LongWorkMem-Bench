"""Offline smoke test invoked inside the role image."""
import json
import os
import socket
from pathlib import Path


def check(role):
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    assert os.getuid() == 10001
    assert int(status["CapEff"], 16) == 0
    assert not any(name in os.environ for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL"))
    assert len(Path("/proc/net/route").read_text().splitlines()) == 1
    with socket.socket() as connection:
        connection.settimeout(1)
        try:
            connection.connect(("192.0.2.1", 443))
        except OSError:
            pass
        else:
            raise AssertionError("External connection unexpectedly succeeded")
    for path in (Path("/"), Path("/opt")):
        assert not os.access(path, os.W_OK)
    assert Path("/opt/wallguard/evidence.py").exists() == (role == "evaluator")
    print(json.dumps({"role": role, "uid": os.getuid(), "interfaces": socket.if_nameindex(),
                      "vm_hwm": status["VmHWM"].strip(), "vm_rss": status["VmRSS"].strip()}))


if __name__ == "__main__":
    import sys
    check(sys.argv[1])
