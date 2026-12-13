"""Regression checks for admitting only native, qualified scoring workers."""

import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import linux_preflight
from tasks import native_platform


class NativePlatformTests(unittest.TestCase):
    def test_engine_architecture_is_taken_from_docker(self):
        with patch.object(native_platform.subprocess, "check_output",
                          return_value='["linux", "x86_64", "2", "observer-id"]') as call:
            result = native_platform.engine(["docker", "--context", "observer"])
        self.assertEqual(result, {"platform": "linux/amd64", "cgroup": "2", "daemon": "observer-id"})
        self.assertEqual(call.call_args.args[0][:4], ["docker", "--context", "observer", "info"])

    def test_foreign_image_is_rejected_even_when_docker_can_inspect_it(self):
        digest = "sha256:" + "f" * 64
        with patch.object(native_platform, "_inspect", return_value=["linux", "arm64", digest]):
            self.assertEqual(native_platform.images({"desk": "bench:current"}, platform="linux/arm64"),
                             {"desk": digest})
            with self.assertRaisesRegex(ValueError, "not native on linux/amd64"):
                native_platform.images({"desk": "bench:current"}, platform="linux/amd64")

    def test_elf_headers_distinguish_both_platforms(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "driver"
            for machine, expected in ((62, "linux/amd64"), (183, "linux/arm64")):
                path.write_bytes(b"\x7fELF\x02\x01" + b"\0" * 12 + machine.to_bytes(2, "little"))
                self.assertEqual(native_platform.elf_platform(path), expected)
            path.write_bytes(b"#!/bin/bash")
            with self.assertRaisesRegex(ValueError, "ELF"):
                native_platform.elf_platform(path)

    def test_only_linux_x86_host_and_daemon_qualify(self):
        for system, machine, daemon, override in (
            ("Darwin", "x86_64", "x86_64", ""),
            ("Linux", "aarch64", "x86_64", ""),
            ("Linux", "x86_64", "aarch64", ""),
            ("Linux", "x86_64", "x86_64", "linux/arm64"),
            ("Linux", "amd64", "x86_64", "linux/amd64"),
        ):
            with (self.subTest(system=system, machine=machine, daemon=daemon, override=override),
                  patch.dict(os.environ, DOCKER_DEFAULT_PLATFORM=override),
                  patch("platform.system", return_value=system),
                  patch("platform.machine", return_value=machine),
                  patch.object(native_platform, "_inspect", return_value=["linux", daemon, "2", "id"])):
                if override == "linux/amd64":
                    result = linux_preflight.check()
                    self.assertEqual(result["scope"], "platform-preflight")
                    self.assertEqual(result["worker"]["platform"], "linux/amd64")
                else:
                    with self.assertRaises(ValueError):
                        linux_preflight.check()

    def test_w1_rejects_arm_image_before_session(self):
        from tasks.w1.pilot import docker_image
        with (patch("tasks.w1.pilot.formal_engine", return_value={"platform": "linux/amd64"}),
              patch.object(native_platform, "_inspect", return_value=["linux", "arm64", "sha256:" + "a"*64])):
            with self.assertRaisesRegex(ValueError, "not native"):
                docker_image()

    def test_c9_and_c10_use_their_timing_contexts(self):
        with (patch.dict(os.environ, ARCHCOURT_DOCKER_CONTEXT="arena", LWM_SCORE_CONTEXT="observer"),
              patch.object(linux_preflight, "formal_engine", return_value={"cgroup": "1"}) as engine):
            with self.assertRaisesRegex(ValueError, "cgroup v2"):
                linux_preflight.check("C9", Path("missing"))
            engine.assert_called_with(["docker", "--context", "arena"])
            with self.assertRaisesRegex(ValueError, "memory.peak"):
                linux_preflight.check("C10", Path("missing"))
            engine.assert_called_with(["docker", "--context", "observer"])

    def test_c11_perf_needs_a_sample_even_on_successful_exit(self):
        for status, line in ((1, "1.25;msec;cpu-clock:u;"), (0, ""), (0, "1;msec;task-clock;"),
                             (0, "inf;msec;cpu-clock:u;"), (0, "<not supported>;;cpu-clock:u;"), (0, "0;msec;cpu-clock:u;")):
            with self.assertRaisesRegex(ValueError, "cpu-clock"):
                linux_preflight.require_profile(CompletedProcess([], status, "", line))
        linux_preflight.require_profile(CompletedProcess([], 0, "", "1.25;msec;cpu-clock:u;"))

    def test_s12_and_s13_reject_missing_roles_or_retagged_images(self):
        for role in ("public", "desk"):
            roles = (role, "native", "relay")
            pins = {key: "sha256:" + "a"*64 for key in roles}
            with self.assertRaisesRegex(ValueError, "roles"):
                linux_preflight.check_pins({"native": pins["native"]}, roles)
            with patch.object(linux_preflight, "images", return_value={**pins, role: "sha256:" + "b"*64}):
                with self.assertRaisesRegex(ValueError, "certified"):
                    linux_preflight.check_pins(pins, roles)
            with patch.object(linux_preflight, "images", return_value=pins):
                self.assertEqual(linux_preflight.check_pins(pins, roles), pins)

    def test_s12_staging_checks_digest_and_elf_before_build(self):
        import hashlib
        import tarfile
        from scripts import linux_codex_image as client
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "client.tar.gz"
            binary = root / "binary"
            for machine in (62, 183):
                target = root / str(machine)
                target.mkdir()
                binary.write_bytes(b"\x7fELF\x02\x01" + b"\0"*12 + machine.to_bytes(2, "little"))
                with tarfile.open(archive, "w:gz") as tar:
                    tar.add(binary, arcname=client.MEMBER)
                with self.assertRaisesRegex(ValueError, "digest"):
                    client.stage(archive, target)
                with patch.object(client, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest()):
                    if machine == 183:
                        with self.assertRaisesRegex(ValueError, "architecture"):
                            client.stage(archive, target)
                    else:
                        client.stage(archive, target)
                        self.assertIn(client.MEMBER, (target / "Dockerfile").read_text())
                        self.assertTrue(os.access(target / client.MEMBER, os.X_OK))
                        self.assertEqual((target / "model-catalog.json").read_bytes(),
                                         (client.SOURCE / "model-catalog.json").read_bytes())
