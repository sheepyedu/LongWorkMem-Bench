import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import receipt_envelope as r


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.cert = cls.root / "recipient.pem"
        cls.private = cls.root / "recipient.key"
        cls.runner = cls.root / "runner"

        def run(args):
            subprocess.run(args, capture_output=True, check=True)

        run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-keyout",
                str(cls.private),
                "-out",
                str(cls.cert),
                "-subj",
                "/CN=synthetic",
                "-days",
                "1",
            ]
        )
        cls.private.chmod(0o600)
        run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(cls.runner)])
        cls.key = (cls.root / "runner.pub").read_text().split()[:2]
        der = subprocess.run(
            ["openssl", "x509", "-in", str(cls.cert), "-outform", "DER"],
            capture_output=True,
            check=True,
        ).stdout
        cls.cert_sha = hashlib.sha256(der).hexdigest()
        cls.common = dict(
            trial="trial-01",
            run_id=123,
            attempt=2,
            head="a" * 40,
            cert=cls.cert,
            cert_sha256=cls.cert_sha,
        )
        cls.public = {
            "trial": "trial-01",
            "status": "complete",
            "stage_code": "complete",
            "sealed_stages": 5,
            "certificate_sha256": "b" * 64,
            "score_sha256": "c" * 64,
            "context_assertion": {
                "window": 272000,
                "percent": 90,
                "verified_invocations": 5,
            },
        }
        cls.enrollment = {
            "trial": "trial-01",
            "run_id": 123,
            "run_attempt": 2,
            "commit": "a" * 40,
            "runner_key": cls.key,
        }

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def encrypted(self):
        return r.encrypt(
            self.public,
            self.public | {"total": 42.125},
            self.enrollment,
            runner_key=self.runner,
            **self.common,
        )

    def test_cms_authenticated_roundtrip_and_no_plaintext(self):
        ciphertext = self.encrypted()
        self.assertNotIn(b"42.125", ciphertext)
        self.assertEqual(
            r.decrypt(
                ciphertext,
                self.public,
                self.enrollment,
                recipient_key=self.private,
                **self.common,
            ),
            42.125,
        )
        r.cms_policy(ciphertext)

    def test_tampering_and_mismatched_run_or_receipt_fail(self):
        ciphertext = self.encrypted()
        bad = bytearray(ciphertext)
        bad[-1] ^= 1
        with self.assertRaises(ValueError):
            r.decrypt(
                bytes(bad),
                self.public,
                self.enrollment,
                recipient_key=self.private,
                **self.common,
            )
        for bad_identity in (
            {"run_id": 124},
            {"attempt": 3},
            {"head": "d" * 40},
            {"trial": "trial-02"},
        ):
            with self.assertRaises(ValueError):
                r.decrypt(
                    ciphertext,
                    self.public,
                    self.enrollment,
                    recipient_key=self.private,
                    **(self.common | bad_identity),
                )
        with self.assertRaises(ValueError):
            r.decrypt(
                ciphertext,
                self.public | {"sealed_stages": 4},
                self.enrollment,
                recipient_key=self.private,
                **self.common,
            )
        with self.assertRaises(ValueError):
            r.decrypt(
                ciphertext,
                self.public,
                self.enrollment,
                recipient_key=self.private,
                **(self.common | {"cert_sha256": "0" * 64}),
            )

    def test_unenrolled_signer_cannot_forge_ciphertext(self):
        with TemporaryDirectory() as tmp:
            attacker = Path(tmp) / "attacker"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(attacker)],
                capture_output=True,
                check=True,
            )
            payload = {
                "schema": "c9-score-envelope/1",
                "trial": "trial-01",
                "run_id": 123,
                "run_attempt": 2,
                "operator_head": "a" * 40,
                "total": 88,
                "public_receipt_sha256": hashlib.sha256(
                    r.canonical(self.public)
                ).hexdigest(),
            }
            sig = subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-n", r.NAMESPACE, "-f", str(attacker)],
                input=r.canonical(payload),
                capture_output=True,
                check=True,
            ).stdout.decode()
            body = r.canonical({"payload": payload, "signature": sig})
            ciphertext = r.run(
                [
                    "openssl",
                    "cms",
                    "-encrypt",
                    "-binary",
                    "-aes-256-gcm",
                    "-outform",
                    "DER",
                    "-recip",
                    str(self.cert),
                    "-keyopt",
                    "rsa_padding_mode:oaep",
                    "-keyopt",
                    "rsa_oaep_md:sha256",
                    "-keyopt",
                    "rsa_mgf1_md:sha256",
                ],
                data=body,
            )
            with self.assertRaises(ValueError):
                r.decrypt(
                    ciphertext,
                    self.public,
                    self.enrollment,
                    recipient_key=self.private,
                    **self.common,
                )

    def test_wrong_recipient_private_key_is_rejected(self):
        ciphertext = self.encrypted()
        with TemporaryDirectory() as tmp:
            wrong = Path(tmp) / "wrong.key"
            subprocess.run(
                [
                    "openssl",
                    "genpkey",
                    "-algorithm",
                    "RSA",
                    "-pkeyopt",
                    "rsa_keygen_bits:2048",
                    "-out",
                    str(wrong),
                ],
                capture_output=True,
                check=True,
            )
            wrong.chmod(0o600)
            with self.assertRaises(ValueError):
                r.decrypt(
                    ciphertext,
                    self.public,
                    self.enrollment,
                    recipient_key=wrong,
                    **self.common,
                )

    def test_reject_wrong_cipher_and_oaep_hash(self):
        for cipher, extra in (
            (
                "-aes-256-cbc",
                ["-keyopt", "rsa_oaep_md:sha256", "-keyopt", "rsa_mgf1_md:sha256"],
            ),
            ("-aes-256-gcm", []),
        ):
            ciphertext = r.run(
                [
                    "openssl",
                    "cms",
                    "-encrypt",
                    "-binary",
                    cipher,
                    "-outform",
                    "DER",
                    "-recip",
                    str(self.cert),
                    "-keyopt",
                    "rsa_padding_mode:oaep",
                    *extra,
                ],
                data=b"synthetic",
            )
            with self.assertRaises(ValueError):
                r.cms_policy(ciphertext)

    def test_private_receipt_shape_and_private_key_location(self):
        for bad in (
            self.public | {"total": -1},
            self.public | {"total": True},
            self.public | {"total": 99, "extra": "secret"},
            self.public | {"sealed_stages": 4, "total": 42},
        ):
            with self.assertRaises(ValueError):
                r.encrypt(
                    self.public,
                    bad,
                    self.enrollment,
                    runner_key=self.runner,
                    **self.common,
                )
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            key = repo / "key"
            key.write_text("synthetic")
            key.chmod(0o600)
            with self.assertRaises(ValueError):
                r.private_key_path(key)
        with self.assertRaises(ValueError):
            r.parse(b'{"trial":"trial-01","trial":"trial-02"}')

    def test_cli_writes_ciphertext_only_and_decrypts_in_memory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            public = root / "public.json"
            private = root / "private.json"
            enrollment = root / "enrollment.json"
            cipher = root / "receipt.der"
            public.write_text(json.dumps(self.public))
            private.write_text(json.dumps(self.public | {"total": 42.125}))
            enrollment.write_text(json.dumps(self.enrollment))
            script = Path(__file__).with_name("receipt_envelope.py")
            common = [
                "--public-receipt",
                str(public),
                "--enrollment",
                str(enrollment),
                "--trial",
                "trial-01",
                "--run-id",
                "123",
                "--run-attempt",
                "2",
                "--operator-head",
                "a" * 40,
                "--recipient-cert",
                str(self.cert),
                "--cert-sha256",
                self.cert_sha,
            ]
            encrypted = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "encrypt",
                    *common,
                    "--private-receipt",
                    str(private),
                    "--runner-key",
                    str(self.runner),
                    "--output",
                    str(cipher),
                ],
                capture_output=True,
                check=True,
            )
            self.assertEqual(encrypted.stdout, b"")
            self.assertNotIn(b"42.125", cipher.read_bytes())
            decrypted = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "decrypt",
                    *common,
                    "--ciphertext",
                    str(cipher),
                    "--recipient-key",
                    str(self.private),
                ],
                capture_output=True,
                check=True,
            )
            self.assertEqual(
                json.loads(decrypted.stdout), {"trial": "trial-01", "total": 42.125}
            )
            self.assertEqual(cipher.stat().st_mode & 0o777, 0o600)
