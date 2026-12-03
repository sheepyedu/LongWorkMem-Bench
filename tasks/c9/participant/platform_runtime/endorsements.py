"""Verification of detached Ed25519 signatures on the precise bytes retained by a desk."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def verify(public_key, signature, body):
    if len(public_key)!=32 or len(signature)!=64:
        raise ValueError("invalid Ed25519 key or signature length")
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        key=folder/"key.der"
        payload=folder/"original"
        proof=folder/"signature"
        key.write_bytes(bytes.fromhex("302a300506032b6570032100")+public_key)
        payload.write_bytes(body)
        proof.write_bytes(signature)
        checked=subprocess.run(["openssl","pkeyutl","-verify","-pubin","-rawin","-keyform","DER",
                                "-inkey",str(key),"-in",str(payload),"-sigfile",str(proof)],
                               capture_output=True,timeout=5)
        if checked.returncode:
            raise ValueError("detached signature does not authenticate the filed original")
