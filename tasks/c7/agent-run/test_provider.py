import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("rank_live", Path(__file__).with_name("live.py"))
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


class StopRun(Exception):
    pass


class ProviderTest(unittest.TestCase):
    def exercise(self, env, expected_model, expected_url, expected_window, expected_percent=None, **provider):
        seen = {}
        class FakeGateway:
            def __init__(self, key, run, **kw):
                seen.update(key=key, **kw)
            def __enter__(self): return self
            def __exit__(self, *args): pass
        def fake_claude(*args, **kwargs):
            seen["window"] = kwargs["compact_window"]
            seen["percent"] = kwargs["compact_percent"]
            raise StopRun()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env, clear=True), \
             patch("tasks.w1.gateway.Gateway", FakeGateway), patch("tasks.w1.claude.run_claude", fake_claude), \
             patch.object(live, "docker"), patch.object(live.subprocess, "check_output", return_value="test"):
            with self.assertRaises(StopRun): live.main(Path(tmp)/"run", **provider)
        self.assertEqual(seen["model"], expected_model)
        self.assertEqual(seen["url"], expected_url)
        self.assertEqual(seen["key"], "secret")
        self.assertEqual(seen["window"], expected_window)
        self.assertEqual(seen["percent"], expected_percent)
        seen["inspect_reply"]({"model": expected_model})
        with self.assertRaises(ValueError): seen["inspect_reply"]({"model": "wrong"})

    def test_original_defaults(self):
        self.exercise({"ARK_API_KEY":"secret", "PATH":"/bin"}, live.MODEL,
                      "https://ark.cn-beijing.volces.com/api/v3/chat/completions", None)

    def test_configured_provider(self):
        self.exercise({"PATH":"/bin", "CUSTOM_KEY":"secret", "LWM_C7_KEY_ENV":"CUSTOM_KEY",
                       "LWM_C7_MODEL":"qwen-test", "LWM_C7_CHAT_URL":"http://127.0.0.1/chat/completions",
                       "LWM_C7_COMPACT_WINDOW":"272000", "LWM_C7_COMPACT_PERCENT":"90"}, "qwen-test",
                      "http://127.0.0.1/chat/completions", 272000, 90)

    def test_queue_precedes_standalone_defaults(self):
        env = {"PATH": "/bin", "LWM_C7_MODEL": "other", "LWM_C7_CHAT_URL": "other",
               "LWM_C7_COMPACT_WINDOW": "272000"}
        self.exercise(env, "queue-model", "http://localhost/queue", 200000,
                      model="queue-model", url="http://localhost/queue", key="secret",
                      compact_window=200000)
