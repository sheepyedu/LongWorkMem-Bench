"""Regression checks for admitting only native, qualified scoring workers."""

import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks import native_platform
from tasks.c10.host.deployment import Fleet
from tasks.c11.orbitcraft.host.measurement import profile_preflight
from tasks.s13 import runtime_receipt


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

    def test_c10_rejects_memory_peak_from_a_different_cgroup(self):
        fleet = Fleet()
        fleet.nodes["test"] = "node"
        memory = 512 * 2**20
        for measured_limit in (memory, memory * 2):
            with patch("tasks.c10.host.deployment.docker", side_effect=[
                CompletedProcess([], 0, str(memory).encode()),
                CompletedProcess([], 0, f"{measured_limit}\n123456\n".encode()),
            ]):
                if measured_limit == memory:
                    self.assertEqual(fleet.memory_peak("test"), 123456)
                else:
                    with self.assertRaisesRegex(RuntimeError, "Cannot verify C10 memory accounting"):
                        fleet.memory_peak("test")

    def test_c11_rejects_unavailable_perf_even_when_command_exits_zero(self):
        with patch("tasks.c11.orbitcraft.host.measurement.docker", return_value=
                   CompletedProcess([], 0, b"", b"<not supported> cpu-clock:u")):
            with self.assertRaisesRegex(RuntimeError, "profiling unavailable"):
                profile_preflight()

    def test_s13_does_not_reuse_arm_receipt_on_amd64(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            release = root / "release-gates.json"
            release.write_text("{}")
            receipt = root / "runtime.json"
            receipt.write_text(json.dumps({
                "schema": runtime_receipt.SCHEMA,
                "release_sha256": runtime_receipt.digest(release),
                "platform": "linux/arm64",
                "offline_tool_roundtrip": True,
                "witness_windows": 90,
                "images": runtime_receipt.DEFAULTS,
            }))
            with patch.object(runtime_receipt, "engine", return_value={"platform": "linux/amd64"}):
                with self.assertRaisesRegex(ValueError, "release and engine"):
                    runtime_receipt.select(root, {"images": {}}, receipt)
