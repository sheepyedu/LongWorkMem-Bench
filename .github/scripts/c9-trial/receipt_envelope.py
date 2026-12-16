#!/usr/bin/env python3
"""Encrypt and authenticate a minimal C9 score receipt for later private recovery."""

import argparse
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory

TRIALS = {"trial-01", "trial-02", "trial-03", "trial-04"}
NAMESPACE = "c9-score-envelope-v1"
CONTEXT = {"window": 272000, "percent": 90, "verified_invocations": 5}
PUBLIC_FIELDS = {
    "trial",
    "status",
    "stage_code",
    "sealed_stages",
    "certificate_sha256",
    "score_sha256",
    "context_assertion",
}


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode()


def unique_pairs(pairs):
    value = {}
    for k, v in pairs:
        if k in value:
            raise ValueError("duplicate JSON key")
        value[k] = v
    return value


def parse(data, limit=65536):
    if len(data) > limit:
        raise ValueError("input exceeds limit")

    def reject_constant(_):
        raise ValueError("nonfinite JSON number")

    return json.loads(
        data, object_pairs_hook=unique_pairs, parse_constant=reject_constant
    )


def read_limited(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("input exceeds limit")
    return data


def read_json(path):
    return parse(read_limited(path, 65536))


def run(args, *, data=b"", limit=1 << 20):
    executables = {"openssl": "/usr/bin/openssl", "ssh-keygen": "/usr/bin/ssh-keygen"}
    if not args or args[0] not in executables:
        raise ValueError("unsupported executable")
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C",
        "LC_ALL": "C",
        "HOME": os.environ.get("HOME", "/"),
    }
    try:
        result = subprocess.run(
            [executables[args[0]], *args[1:]],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
            check=True,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("cryptographic operation failed") from None
    if len(result.stdout) > limit:
        raise ValueError("cryptographic output exceeds limit")
    return result.stdout


def private_key_path(path):
    p = path.resolve(strict=True)
    if not p.is_file() or stat.S_IMODE(p.stat().st_mode) & 0o077:
        raise ValueError("private key permissions invalid")
    if p == Path("/mnt/oss") or Path("/mnt/oss") in p.parents:
        raise ValueError("private key on OSS")
    for parent in (p.parent, *p.parents):
        if (parent / ".git").exists():
            raise ValueError("private key in repository")
    workspace = os.environ.get("GITHUB_WORKSPACE")
    if workspace:
        root = Path(workspace).resolve()
        if p == root or root in p.parents:
            raise ValueError("private key in workspace")
    return p


def public_key(key):
    if (
        not isinstance(key, list)
        or len(key) != 2
        or key[0] != "ssh-ed25519"
        or not isinstance(key[1], str)
    ):
        raise ValueError("invalid runner key")
    try:
        wire = base64.b64decode(key[1], validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("invalid runner key") from None
    if (
        len(wire) != 51
        or wire[:4] != struct.pack(">I", 11)
        or wire[4:15] != b"ssh-ed25519"
        or wire[15:19] != struct.pack(">I", 32)
        or base64.b64encode(wire).decode() != key[1]
    ):
        raise ValueError("invalid runner key")
    return " ".join(key)


def identity(trial, run_id, attempt, head, enrollment):
    if (
        trial not in TRIALS
        or type(run_id) is not int
        or run_id < 1
        or type(attempt) is not int
        or attempt < 1
        or not isinstance(head, str)
        or not re.fullmatch("[0-9a-f]{40}", head)
    ):
        raise ValueError("invalid expected run identity")
    if not isinstance(enrollment, dict) or set(enrollment) != {
        "trial",
        "run_id",
        "run_attempt",
        "commit",
        "runner_key",
    }:
        raise ValueError("invalid enrollment shape")
    if (
        enrollment["trial"] != trial
        or type(enrollment["run_id"]) is not int
        or enrollment["run_id"] != run_id
        or type(enrollment["run_attempt"]) is not int
        or enrollment["run_attempt"] != attempt
        or enrollment["commit"] != head
    ):
        raise ValueError("enrollment identity mismatch")
    return public_key(enrollment["runner_key"])


def valid_public(value, trial):
    if (
        not isinstance(value, dict)
        or set(value) != PUBLIC_FIELDS
        or value["trial"] != trial
        or value["status"] != "complete"
        or value["stage_code"] != "complete"
    ):
        raise ValueError("invalid public score receipt")
    if type(value["sealed_stages"]) is not int or not 0 <= value["sealed_stages"] <= 5:
        raise ValueError("invalid seal count")
    if (
        value["context_assertion"] != CONTEXT
        or not isinstance(value["context_assertion"], dict)
        or any(type(v) is not int for v in value["context_assertion"].values())
    ):
        raise ValueError("invalid context")
    for k in ("certificate_sha256", "score_sha256"):
        if not isinstance(value[k], str) or not re.fullmatch("[0-9a-f]{64}", value[k]):
            raise ValueError("invalid digest")
    return value


def valid_total(value):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not 0 <= value <= 100.00000001
    ):
        raise ValueError("invalid numeric score")
    return value


def certificate(path, expected_sha256):
    if not re.fullmatch("[0-9a-f]{64}", expected_sha256):
        raise ValueError("invalid certificate pin")
    der = run(["openssl", "x509", "-in", str(path), "-outform", "DER"])
    if hashlib.sha256(der).hexdigest() != expected_sha256:
        raise ValueError("certificate pin differs")
    detail = run(["openssl", "x509", "-in", str(path), "-noout", "-text"]).decode()
    match = re.search(
        r"Public Key Algorithm:\s*rsaEncryption.*?Public-Key:\s*\((\d+) bit\)",
        detail,
        re.S,
    )
    if not match or int(match.group(1)) < 2048:
        raise ValueError("recipient certificate requires RSA 2048 or stronger")
    dates = (
        run(["openssl", "x509", "-in", str(path), "-noout", "-dates"])
        .decode()
        .splitlines()
    )
    try:
        values = {
            k: datetime.strptime(v, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            for k, v in (line.split("=", 1) for line in dates)
        }
        if not values["notBefore"] <= datetime.now(timezone.utc) <= values["notAfter"]:
            raise ValueError("certificate not valid now")
    except (ValueError, KeyError):
        raise ValueError("certificate validity check failed") from None


def cms_policy(ciphertext):
    if not 1 <= len(ciphertext) <= 65536:
        raise ValueError("invalid ciphertext size")
    info = run(
        ["openssl", "cms", "-cmsout", "-print", "-inform", "DER"],
        data=ciphertext,
        limit=1 << 20,
    ).decode(errors="replace")
    if (
        info.count("id-smime-ct-authEnvelopedData") != 1
        or info.count("d.ktri:") != 1
        or any(x in info for x in ("d.kari:", "d.kekri:", "d.pwri:", "d.ori:"))
        or info.count("algorithm: rsaesOaep") != 1
        or info.count("algorithm: aes-256-gcm") != 1
    ):
        raise ValueError("unexpected CMS algorithms")
    try:
        params = info.split("algorithm: rsaesOaep", 1)[1].split("encryptedKey:", 1)[0]
    except IndexError:
        raise ValueError("missing OAEP parameters") from None
    if (
        params.count("OBJECT            :sha256") != 2
        or params.count("OBJECT            :mgf1") != 1
        or "cont [ 0 ]" not in params
        or "cont [ 1 ]" not in params
    ):
        raise ValueError("unexpected OAEP parameters")


def sign(data, key, expected_public):
    key = private_key_path(key)
    actual = run(["ssh-keygen", "-y", "-f", str(key)], limit=4096).decode().split()
    if len(actual) < 2 or " ".join(actual[:2]) != expected_public:
        raise ValueError("runner key differs from enrollment")
    signature = run(
        ["ssh-keygen", "-Y", "sign", "-n", NAMESPACE, "-f", str(key)],
        data=data,
        limit=8192,
    ).decode()
    if not signature.startswith("-----BEGIN SSH SIGNATURE-----\n"):
        raise ValueError("invalid signature")
    return signature


def verify_signature(data, signature, key):
    if (
        not isinstance(signature, str)
        or len(signature) > 8192
        or not signature.startswith("-----BEGIN SSH SIGNATURE-----\n")
    ):
        raise ValueError("invalid signature")
    with TemporaryDirectory(prefix="c9-score-signature-") as temp:
        root = Path(temp)
        allowed = root / "allowed"
        sig = root / "signature"
        allowed.write_text("runner " + key + "\n")
        sig.write_text(signature)
        run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-n",
                NAMESPACE,
                "-f",
                str(allowed),
                "-I",
                "runner",
                "-s",
                str(sig),
            ],
            data=data,
            limit=4096,
        )


def encrypt(
    public,
    private,
    enrollment,
    *,
    trial,
    run_id,
    attempt,
    head,
    cert,
    cert_sha256,
    runner_key,
):
    key = identity(trial, run_id, attempt, head, enrollment)
    valid_public(public, trial)
    if (
        not isinstance(private, dict)
        or set(private) != PUBLIC_FIELDS | {"total"}
        or {k: private[k] for k in PUBLIC_FIELDS} != public
    ):
        raise ValueError("private receipt differs from public receipt")
    total = valid_total(private["total"])
    certificate(cert, cert_sha256)
    payload = {
        "schema": "c9-score-envelope/1",
        "trial": trial,
        "run_id": run_id,
        "run_attempt": attempt,
        "operator_head": head,
        "total": total,
        "public_receipt_sha256": hashlib.sha256(canonical(public)).hexdigest(),
    }
    body = canonical(payload)
    envelope = canonical({"payload": payload, "signature": sign(body, runner_key, key)})
    ciphertext = run(
        [
            "openssl",
            "cms",
            "-encrypt",
            "-binary",
            "-aes-256-gcm",
            "-outform",
            "DER",
            "-recip",
            str(cert),
            "-keyopt",
            "rsa_padding_mode:oaep",
            "-keyopt",
            "rsa_oaep_md:sha256",
            "-keyopt",
            "rsa_mgf1_md:sha256",
        ],
        data=envelope,
        limit=65536,
    )
    cms_policy(ciphertext)
    return ciphertext


def decrypt(
    ciphertext,
    public,
    enrollment,
    *,
    trial,
    run_id,
    attempt,
    head,
    cert,
    cert_sha256,
    recipient_key,
):
    key = identity(trial, run_id, attempt, head, enrollment)
    valid_public(public, trial)
    certificate(cert, cert_sha256)
    recipient_key = private_key_path(recipient_key)
    cms_policy(ciphertext)
    raw = run(
        [
            "openssl",
            "cms",
            "-decrypt",
            "-binary",
            "-inform",
            "DER",
            "-recip",
            str(cert),
            "-inkey",
            str(recipient_key),
        ],
        data=ciphertext,
        limit=65536,
    )
    envelope = parse(raw)
    if not isinstance(envelope, dict) or set(envelope) != {"payload", "signature"}:
        raise ValueError("invalid encrypted envelope")
    value = envelope["payload"]
    fields = {
        "schema",
        "trial",
        "run_id",
        "run_attempt",
        "operator_head",
        "total",
        "public_receipt_sha256",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("invalid payload")
    verify_signature(canonical(value), envelope["signature"], key)
    if (
        value["schema"] != "c9-score-envelope/1"
        or value["trial"] != trial
        or type(value["run_id"]) is not int
        or value["run_id"] != run_id
        or type(value["run_attempt"]) is not int
        or value["run_attempt"] != attempt
        or value["operator_head"] != head
        or value["public_receipt_sha256"]
        != hashlib.sha256(canonical(public)).hexdigest()
    ):
        raise ValueError("payload identity or receipt mismatch")
    return valid_total(value["total"])


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("encrypt", "decrypt"):
        q = sub.add_parser(name)
        q.add_argument("--public-receipt", type=Path, required=True)
        q.add_argument("--enrollment", type=Path, required=True)
        q.add_argument("--trial", choices=sorted(TRIALS), required=True)
        q.add_argument("--run-id", type=int, required=True)
        q.add_argument("--run-attempt", type=int, required=True)
        q.add_argument("--operator-head", required=True)
        q.add_argument("--recipient-cert", type=Path, required=True)
        q.add_argument("--cert-sha256", required=True)
        if name == "encrypt":
            q.add_argument("--private-receipt", type=Path, required=True)
            q.add_argument("--runner-key", type=Path, required=True)
            q.add_argument("--output", type=Path, required=True)
        else:
            q.add_argument("--ciphertext", type=Path, required=True)
            q.add_argument("--recipient-key", type=Path, required=True)
    a = p.parse_args()
    os.umask(0o077)
    common = dict(
        trial=a.trial,
        run_id=a.run_id,
        attempt=a.run_attempt,
        head=a.operator_head,
        cert=a.recipient_cert,
        cert_sha256=a.cert_sha256,
    )
    try:
        public = read_json(a.public_receipt)
        enrollment = read_json(a.enrollment)
        if a.command == "encrypt":
            ciphertext = encrypt(
                public,
                read_json(a.private_receipt),
                enrollment,
                runner_key=a.runner_key,
                **common,
            )
            fd = os.open(
                a.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
            )
            with os.fdopen(fd, "wb") as stream:
                stream.write(ciphertext)
        else:
            total = decrypt(
                read_limited(a.ciphertext, 65536),
                public,
                enrollment,
                recipient_key=a.recipient_key,
                **common,
            )
            print(json.dumps({"trial": a.trial, "total": total}, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        p.exit(1, "receipt envelope validation failed\n")


if __name__ == "__main__":
    main()
