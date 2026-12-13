"""Use the repository's native FedProcure clients on twelve hosted releases."""

from pathlib import Path

from ..audit import audit as audit_streams
from ..native import KEYS, RuntimeProfile, options, run_native
from .domain import EDITION, RELEASE, RFP
from .office import Office, restore, verify_manifest
from .score import score_run


def admitted_manifest(case):
    manifest = verify_manifest(case)
    if manifest["edition"] != EDITION:
        raise ValueError("Use the twelve-release FedProcure case")
    return manifest


PROFILE = RuntimeProfile(
    office=Office, verify_case=admitted_manifest, score=score_run, rounds=max(RELEASE),
    compact_at=215_000,
    prompt=(
        f"Attend release R{{round_id}} of {RFP} as the Chief Source Selection and Contracting Officer. "
        "Read /archive/R0/TASK.md, /archive/R{round_id}/agenda.md and the released records, "
        "including earlier governing instruments and actual received decisions. "
        "Use /workspace for any visible handover, search scripts and financial checks. "
        "File this release through fedprocure and stop after verifying the filing receipt."
    ),
)


def audit(case, run):
    return audit_streams(case, run, restore_journal=restore, score_replay=score_run, last_round=max(RELEASE))


def main():
    import os
    from .acceptance import admit

    parser = options()
    parser.add_argument("--seal", type=Path, required=True)
    args = parser.parse_args()
    admit(args)
    if not os.environ.get(KEYS[args.family]):
        parser.error(f"The trusted controller requires {KEYS[args.family]}")
    result = run_native(args, attempts=3, profile=PROFILE)
    print(f"{result['family']} {result['mode']}, {len(result['rounds'])}/{PROFILE.rounds} filed")
    return 0 if result["complete"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
