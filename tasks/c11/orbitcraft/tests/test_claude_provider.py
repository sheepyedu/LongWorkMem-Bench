import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tasks.c11.orbitcraft import claude
from tasks.w1.gateway import QWEN4


class ProviderConfiguration(unittest.TestCase):
    def exercise(self, *, model=None, url=None, provider=None):
        captured = {}
        @contextmanager
        def desk(*args):
            yield Mock()
        @contextmanager
        def client(*args):
            yield Path('/tmp/client')
        @contextmanager
        def broker(*args, **kwargs):
            yield 'http://127.0.0.1', 'token'
        @contextmanager
        def gateway(key, run, **kwargs):
            captured.update(key=key, **kwargs)
            yield SimpleNamespace(opener=None)
        def attendance(desk, shell, run, gw, meta, client, cfg, i, seconds):
            captured['meta'] = dict(meta)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with (patch.dict(os.environ, {'ARK_API_KEY': 'legacy', 'C11_API_KEY': 'custom'}),
                  patch.object(claude, 'verify_admission', return_value={}),
                  patch.object(claude, 'Desk', desk),
                  patch.object(claude, 'native_client', client),
                  patch.object(claude, 'broker', broker),
                  patch.object(claude, 'Gateway', gateway),
                  patch.object(claude, 'frozen_mcp', return_value={}),
                  patch.object(claude, 'attendance', side_effect=attendance),
                  patch.object(claude, 'store'),
                  patch.object(claude.subprocess, 'check_output', return_value='version'),
                  patch.object(claude, 'Judge') as judge):
                claude.run(root, root / 'run', provider, upstream_url=url, model=model)
        return captured

    def test_legacy_and_provider_command_defaults(self):
        for provider, key in ((None, 'legacy'), (['command'], 'remote')):
            row = self.exercise(provider=provider)
            self.assertEqual((row['model'], row['url'], row['key']), (claude.MODEL, claude.URL, key))
            self.assertEqual((row['meta']['compact_window'], row['meta']['compact_percent'], row['meta']['max_output_tokens']), (100000, 65, 8192))
            self.assertTrue(row['direct_response'])

    def test_custom_qwen_and_generic_profiles(self):
        for model, direct in ((QWEN4, True), ('other-model', False)):
            row = self.exercise(model=model, url='http://127.0.0.1/v1/chat/completions')
            self.assertEqual((row['model'], row['meta']['model'], row['key']), (model, model, 'custom'))
            self.assertEqual((row['meta']['compact_window'], row['meta']['compact_percent'], row['meta']['max_output_tokens']), (272000, 90, 8192))
            self.assertEqual(row['direct_response'], direct)
            row['inspect_reply']({'model': model})
            with self.assertRaisesRegex(ValueError, 'Unexpected provider model'):
                row['inspect_reply']({'model': 'unexpected'})

    def test_incomplete_pair_rejected_before_admission(self):
        for kwargs in ({'model': 'x'}, {'upstream_url': 'http://example.test'}, {'model': '', 'upstream_url': 'x'}, {'model': 'x', 'upstream_url': 'https://user:secret@example.test/v1/chat/completions'}, {'model': 'x', 'upstream_url': 'https://example.test/v1/chat/completions?key=secret'}):
            with self.assertRaises(ValueError):
                claude.run(Path('/missing'), Path('/missing'), None, **kwargs)

    def test_attendance_uses_recorded_profile(self):
        desk = Mock(error=None)
        shell = SimpleNamespace(lock=__import__('threading').Lock())
        meta = {'session': 's', 'turns': [], 'compact_window': 272000, 'compact_percent': 90}
        with TemporaryDirectory() as folder, patch.object(claude, 'run_claude') as call, patch.object(claude, 'attendance_prompt', return_value='prompt'), patch.object(claude, 'store'):
            claude.attendance(desk, shell, Path(folder), SimpleNamespace(count=0), meta, Path(folder), {}, 1)
        self.assertEqual((call.call_args.kwargs['compact_window'], call.call_args.kwargs['compact_percent'], call.call_args.kwargs['max_output_tokens']), (272000, 90, 8192))
