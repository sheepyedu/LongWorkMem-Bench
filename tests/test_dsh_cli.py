"""Exercise the public DSH entry point for every published task."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from plugins.dsh import __main__ as cli


class DshCliTest(unittest.TestCase):
    @patch.object(cli, "find_spec", return_value=True)
    @patch.object(cli, "load_route")
    def test_all_tasks_resolve_to_their_runner(self, load_route, _find_sdk):
        groups = {
            "plugins.dsh.work.run": ("w1", "w2", "w4", "w5", "w6"),
            "plugins.dsh.code.run": ("c1", "c2", "c3", "c4"),
            "plugins.dsh.__main__.run_nightline": ("c5",),
            "plugins.dsh.simulation.run": ("s1", "s4", "s5", "s6", "s7"),
        }
        self.assertEqual(set(cli.TASKS), {task for tasks in groups.values() for task in tasks})
        root = Path("probe-dsh").resolve()
        for runner, tasks in groups.items():
            for task in tasks:
                with self.subTest(task=task), patch(runner) as run:
                    cli.main([task, str(root), "--provider", "example", "--model", "model",
                              "--stop-after", "2", "--effort", "low", "--max-tokens", "800"])
                    arguments = (root, load_route.return_value, "low", 800, 2)
                    options = {}
                    if runner.endswith(".code.run"):
                        options["edition"] = None
                    elif runner.endswith(".simulation.run"):
                        options["assets"] = None
                    run.assert_called_once_with(*(arguments if task == "c5" else (task, *arguments)), **options)

    @patch.object(cli, "load_route")
    @patch("plugins.dsh.simulation.replay", return_value={"score": 0})
    def test_offline_replay_uses_assets_without_a_model_key(self, replay, load_route):
        root = Path("probe-dsh").resolve()
        assets = Path("prepared-assets")
        output = StringIO()
        with redirect_stdout(output):
            cli.main(["s7", str(root), "--replay", "--assets", str(assets)])
        replay.assert_called_once_with("s7", root, assets=assets)
        load_route.assert_not_called()
        self.assertIn('"score": 0', output.getvalue())
