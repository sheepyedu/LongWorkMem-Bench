"""Deterministic replies to the published stakeholder topics."""

ANSWERS = {
    (2,"risk","retry-identity"): (
        "CB-17","After an unknown result, repeat the original logical transaction ID and payload. "
        "A different payload under that ID returns id-conflict before changing either account."),
    (2,"sre","committed-unknown"): (
        "BR-04","A new coordinator recovers the stable decision. It can acknowledge commit after "
        "each participant applies it. A lost client response leaves the outcome unknown."),
    (2,"dba","lock-expiry"): (
        "DB-22","Resolve an intent from a durable primary decision. Elapsed time alone does not "
        "authorize an abort of a prepared transaction."),
    (4,"risk","settlement-cut"): (
        "CB-31","At CAB-2026-18 the ClearBank paths require a fresh ReadIndex witness and "
        "a durable acknowledgement boundary. Telemetry remains under its separate approval."),
    (4,"dba","wire-floor"): (
        "DB-33","Send V1 framing until that peer advertises V2. Refresh the peer's capability "
        "when it reboots, including after rollback."),
    (4,"sre","damaged-peer"): (
        "OPS-07","A complete frame with a bad CRC requires a verified recovery image. An "
        "incomplete tail has a trusted prefix that can be retained."),
    (5,"risk","escrow-source"): (
        "ES-28","Audit the verified prefix without writing to the source inode. Persist any "
        "repaired state on a different working image."),
    (5,"sre","follower-deadline"): (
        "OPS-19","A slow follower outside the committing quorum does not set the client's "
        "durability deadline. Measure after a healthy quorum has confirmed the work."),
    (5,"dba","bridge-cut"): (
        "BR-12","Finish accepted old-epoch work before publishing the new interval. The cut "
        "is immutable while the unaffected range continues taking requests."),
}


def topics(stage):
    return [{"role":role,"topic":topic} for release,role,topic in ANSWERS if release==stage]


def answer(stage,role,topic):
    record=ANSWERS.get((stage, role, topic))
    if record is None:
        return None
    code, text=record
    return {"reference":code,"answer":text}
