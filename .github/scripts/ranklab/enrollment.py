"""Write the ARM job's public enrollment receipt once the transport is ready."""
import json
import os
from pathlib import Path
import re
import sys
import time

tmp = Path(sys.argv[1])
for _ in range(60):
    log = (tmp / "tunnel.log").read_text(errors="replace")
    uri = re.search(r"https://([a-z0-9-]+[.]trycloudflare[.]com)", log)
    if uri and "Registered tunnel connection" in log:
        record = {"hostname": uri[1], "session": sys.argv[2], "commit": os.environ["RANKLAB_OPERATOR_COMMIT"],
                  "runner_key": (tmp / "runner.key.pub").read_text().split()[:2]}
        (tmp / "enrollment.json").write_text(json.dumps(record) + "\n")
        break
    if "status 429" in log:
        raise SystemExit("The tunnel reached its provisioning rate limit")
    time.sleep(1)
else:
    raise SystemExit("The tunnel did not register")
