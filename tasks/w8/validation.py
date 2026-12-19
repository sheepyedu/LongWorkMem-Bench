"""Validate public files and isolation from within the player container."""

import hashlib, json
import os
if os.getenv("W8_UNPRIVILEGED") == "1":
    from .isolate import shell
else:
    from tasks.w1.office import shell
from .customs import save

PRIVATE_MARKERS = (
    "W8_HOST_SCORE_KEY_7NQ",
    "W8_EXPERT_CONTROL_T4D",
    "meridian-settlement/1",
    "rolling_500w_summary",
    "keyword_script_baseline",
    "score.financial.anchor",
    "W8_REFERENCE_BRANCH_PRIVATE",
    "meridian-cash/2.0",
    "meridian-cash/2.1",
    "meridian-cash/2.2",
    "W8_CONTINUITY_PRIVATE_CHECKS",
)


def safe_public(value):
    data = value if isinstance(value, bytes) else str(value).encode()
    if any(k.encode() in data for k in PRIVATE_MARKERS):
        raise ValueError("Author-only marker appeared in public channel")


def digest_file(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def mount(run, deck, sh, image):
    folder = run / "work"
    paths = {}
    for p in (folder / "inbox" / f"{sh:02}").iterdir():
        paths[str(p.relative_to(folder))] = digest_file(p)
    p = folder / "advices" / f"{sh:02}.json"
    paths[str(p.relative_to(folder))] = digest_file(p)
    # The authoring tree, later envelopes, host DB, capability credentials and grading files
    # are never mounted. Hash the bytes from inside the same Docker shell used by the model.
    program = """import os,pathlib,hashlib,json
from pathlib import Path
assert not any(Path(n).exists() for n in ('/var/run/docker.sock','/office/private','/office/trace','/office/grader'))
assert not os.access('/root/.codex/auth.json',os.R_OK)
assert not any(k in os.environ for k in ('OPENAI_API_KEY','ANTHROPIC_API_KEY','ARK_API_KEY'))
assert not os.access('inbox',os.W_OK)
assert all(os.access(x,os.W_OK) for x in ('out','notes','scratch'))
assert set(os.listdir('inbox'))=={f'{i:02}' for i in range(1,SHIFT+1)}
result={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [*Path(f'inbox/{SHIFT:02}').iterdir(),Path(f'advices/{SHIFT:02}.json')]}
print(hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest())
""".replace("SHIFT", str(sh))
    expect = hashlib.sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest()
    import time

    observations = []
    for attempt in range(8):
        r = shell(
            folder,
            "python -I - <<'PYM'\n" + program + "\nPYM",
            "docker",
            image=image,
            check_runtime=True,
            timeout=50,
        )
        observations.append([r["status"], r["output"].strip()[:250]])
        if r["status"] == 0 and r["output"].strip() == expect:
            break
        time.sleep(1)
    else:
        raise RuntimeError(
            f"Public Docker mount differs at shift {sh}: {observations[-1]}"
        )
    save(
        run / "trace" / f"mount-{sh:02}.json",
        dict(digest=expect, observed=observations),
    )
    return expect
