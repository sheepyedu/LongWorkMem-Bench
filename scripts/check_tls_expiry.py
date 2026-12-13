"""Check a TLS endpoint's verified leaf without sending application data."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import socket
import ssl
import time


WARNING_DAYS = 7
SECONDS_PER_DAY = 86_400
CERT_HAS_EXPIRED = 10


def probe(host, port, *, cafile=None, warn_days=WARNING_DAYS, timeout=5):
    try:
        context = ssl.create_default_context(cafile=cafile)
    except OSError:
        return {"status": "verification_error", "reason": "trust_store"}

    try:
        with socket.create_connection((host, port), timeout=timeout) as tcp:
            with context.wrap_socket(tcp, server_hostname=host) as tls:
                expires = ssl.cert_time_to_seconds(tls.getpeercert()["notAfter"])
                fingerprint = sha256(tls.getpeercert(binary_form=True)).hexdigest()
    except ssl.SSLCertVerificationError as exc:
        status = "expired" if exc.verify_code == CERT_HAS_EXPIRED else "verification_error"
        return {"status": status, "verification_code": exc.verify_code}
    except ssl.SSLError:
        return {"status": "verification_error", "reason": "handshake"}
    except OSError:
        return {"status": "offline"}

    remaining = expires - int(time.time())
    status = "ok"
    if remaining <= 0:
        status = "expired"
    elif remaining <= warn_days * SECONDS_PER_DAY:
        status = "expiring"
    return {
        "status": status,
        "expires_at_utc": datetime.fromtimestamp(expires, timezone.utc).isoformat(),
        "seconds_remaining": remaining,
        "fingerprint_sha256": fingerprint,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="TLS hostname or certificate IP SAN")
    parser.add_argument("port", type=int)
    parser.add_argument("--cafile", help="PEM file containing the expected private CA or pinned certificate")
    parser.add_argument("--warn-days", type=int, default=WARNING_DAYS)
    args = parser.parse_args()
    if not 1 <= args.port <= 65_535:
        parser.error("port must be between 1 and 65535")
    if args.warn_days < 0:
        parser.error("--warn-days must be nonnegative")

    result = probe(args.host, args.port, cafile=args.cafile, warn_days=args.warn_days)
    print(json.dumps(result))
    return {"ok": 0, "expiring": 1}.get(result["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
