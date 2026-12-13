"""DockerBoard command boundaries shared by the benchmark runners."""
import unittest
from unittest.mock import patch

from scripts import variance_docker as board


class DockerBoardOptions(unittest.TestCase):
    def test_g1_grader(self):
        flags = ["--rm", "--pull=never", "-i", "--network", "none", "--read-only",
                 "--memory", "2g", "--pids-limit", "160", "--tmpfs", "/tmp:rw,size=256m",
                 "--env", "HOME=/tmp", "--log-driver", "none", "--volume", "/local:/project:ro"]
        args = flags + ["--user", "1000:10", "--cap-drop", "ALL",
                        "--security-opt", "no-new-privileges", "g1-grader", "cmd", "--user=cmd"]
        self.assertEqual(board.parse(args), (flags, "1000:10", None, "g1-grader", ["cmd", "--user=cmd"]))

    def test_desk_mount_and_entrypoint(self):
        flags = ["--name", "desk", "--platform=linux/amd64", "--workdir", "/workspace",
                 "--env=LABEL=with=equals", "--mount", "type=bind,src=/a b,dst=/workspace,ro",
                 "--volume=/a:/b:rw", "-e", "PATH=/usr/bin", "-v", "/a:/b:ro"]
        args = flags + ["--user=12", "--entrypoint=", "blender", "--factory-startup"]
        self.assertEqual(board.parse(args), (flags, "12", [], "blender", ["--factory-startup"]))

    def invoke(self, args):
        with patch.object(board.sys, "argv", ["docker", "run", *args]), \
                patch.object(board, "docker_slot") as slot, \
                patch.object(board, "image_config", return_value={"Cmd": ["run"]}) as image, \
                patch.object(board.os, "execv") as execute:
            board.main()
        slot.assert_called_once()
        return image, execute.call_args.args[1][1:]

    def test_combined_forms(self):
        image, command = self.invoke(["--user=100:77", "--cap-drop=ALL",
                                      "--security-opt=no-new-privileges", "example"])
        self.assertEqual(image.call_args.args[1], "example")
        self.assertIn("--no-new-privs", command)
        self.assertIn("--bounding-set=-all", command)
        self.assertEqual(command[-6:], ["--reuid", "100", "--regid", "77", "--clear-groups", "run"])

    def test_command_arguments_stay_with_image(self):
        args = ["--rm", "example", "cmd", "--cap-drop=ALL", "--security-opt=no-new-privileges"]
        image, command = self.invoke(args)
        image.assert_not_called()
        self.assertEqual(command, ["run", *args])

    def test_s12_local_socket_and_relay_alias(self):
        host = ["--host", "unix:///var/run/managed.sock"]
        restrictions = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
        for prefix, network in [
            (host, ["--network", "desk"]),
            ([], ["--network", "desk", "--network-alias", "provider"]),
        ]:
            flags = ["--rm", "-i", *network, "--read-only"]
            payload = ["app-server", "--host", "example"]
            args = [*prefix, "run", *flags, *restrictions, "--user", "65534:65534", "seat", *payload]
            with self.subTest(prefix=prefix), patch.object(board.sys, "argv", ["docker", *args]), \
                    patch.object(board, "docker_slot") as slot, \
                    patch.object(board.subprocess, "check_output", return_value=b"{}") as inspect, \
                    patch.object(board.os, "execv") as execute:
                board.main()
                slot.assert_called_once()
                docker, command = execute.call_args.args
                inspect.assert_called_once_with(
                    [docker, *prefix, "image", "inspect", "-f", "{{json .Config}}", "seat"])
                self.assertEqual(command, [
                    docker, *prefix, "run", *flags, "--user", "0:0", "--entrypoint",
                    "/usr/bin/setpriv", "seat", "--bounding-set=-all", "--inh-caps=-all",
                    "--ambient-caps=-all", "--no-new-privs", "--reuid", "65534",
                    "--regid", "65534", "--clear-groups", *payload,
                ])

    def test_unsupported_host_or_command_is_forwarded_unchanged(self):
        restricted = ["run", "--cap-drop=ALL", "--security-opt=no-new-privileges", "seat"]
        for args in [
            ["--host", "tcp://example.invalid:2376", *restricted],
            ["--host", "unix://relative", *restricted],
            ["--host", "unix:///var/run/managed.sock", "image", "ls"],
            ["--host", "unix:///var/run/managed.sock", "run", "--cap-drop=ALL", "seat"],
            ["--host"],
        ]:
            with self.subTest(args=args), patch.object(board.sys, "argv", ["docker", *args]), \
                    patch.object(board, "docker_slot"), patch.object(board, "image_config") as image, \
                    patch.object(board.os, "execv") as execute:
                board.main()
                image.assert_not_called()
                self.assertEqual(execute.call_args.args[1][1:], args)

    def test_incomplete_options(self):
        for args in (["--env"], ["--user=1"], ["--volume", "/a:/b"], ["--network-alias"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                board.parse(args)
