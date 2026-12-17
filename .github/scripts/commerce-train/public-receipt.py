"""Validate the scoped tunnel address and export only a numeric review receipt."""
import os
import json
import math
from pathlib import Path
import re
import sys

DNS_LABELS = r"[a-z0-9-]+(?:\.[a-z0-9-]+)*"
FALLBACK = {"relay_config", "relay_auth", "relay_probe", "trial"}
DRIVER_STAGES = {"preflight", "overlay_preflight", "trial", "grade", "post_verify", "collect"}
FAILURE_DETAIL = re.compile(
    r"(?:trial|grade)_(?:(?:desk|artifact|delivery|pg|freeze|claude|gateway|participant|grade|audit)_\d{1,5}_)?"
    r"(?:child|permission|missing|dependency|timeout|value|runtime|type|attribute|assertion|storage|key|connection|http|os|unexpected_tool|duplicate_in_reply|duplicate_prior_reply)"
)
CONTEXT = {"window": 272000, "percent": 90, "output": 16384, "verified_invocations": 5}


def endpoint(path):
    data = json.loads(path.read_text())
    host, port = data["hostname"], data["port"]
    if type(port) is not int or not 1024 < port < 65536:
        raise ValueError("relay port outside range")
    mode = data.get("transport", "websocket")
    if mode == "websocket" and re.fullmatch(DNS_LABELS+r"\.lhr\.life", host):
        return host, port, mode
    if mode == "tcp" and re.fullmatch(DNS_LABELS+r"\.pinggy(?:-free)?\.link", host):
        remote = data["transport_port"]
        if type(remote) is int and 1024 < remote < 65536:
            return host, port, remote
    raise ValueError("unrecognized tunnel transport")


def safe_receipt(root, stage):
    out = {"trial": os.environ["C10_TRIAL_ID"], "status": "failed", "stage_code": stage if stage in FALLBACK else "trial"}
    try:
        result = json.loads((root / "trial" / "result.json").read_text())
    except (OSError, ValueError):
        return out
    if not isinstance(result, dict):
        return out
    code = result.get("stage_code")
    if result.get("status") == "failed" and isinstance(code, str) and (code in DRIVER_STAGES or FAILURE_DETAIL.fullmatch(code)):
        out["stage_code"] = code
        return out
    total, digest = result.get("total"), result.get("score_sha256")
    if (result.get("status") == "complete" and code == "complete"
            and type(total) in {int, float} and math.isfinite(total) and 0 <= total <= 100.00000001
            and type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest)
            and result.get("stages") == 5 and result.get("context_assertion") == CONTEXT):
        return {"trial": os.environ["C10_TRIAL_ID"], "status": "complete", "stage_code": "complete",
                "total": total, "score_sha256": digest, "stages": 5, "context_assertion": CONTEXT}
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--endpoint":
        print(*endpoint(Path(sys.argv[2])), sep="\n")
    else:
        root = Path(sys.argv[1])
        out = safe_receipt(root, sys.argv[2])
        (root / "receipt.json").write_text(json.dumps(out) + "\n")
        print("C10 outcome", out["status"], "stage", out["stage_code"])
