import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tasks.s2.audit import collect
from tasks.s2.desk import Desk


class AuditRegression(unittest.TestCase):
    def test_provider_identity_must_match_frozen_run(self):
        with TemporaryDirectory() as directory:
            run = Path(directory)
            (run/'desk-events.jsonl').touch()
            wire = run/'wire'
            wire.mkdir()
            payload = b'{"model":"qwen38-flash-next-fp8"}'
            with gzip.open(wire/'000001.request.json.gz','wb') as stream:
                stream.write(payload)
            event = dict(id=1, window=1, route='/v1/messages', upstream=True, status=200,
                         completed_response=True, request_sha256=hashlib.sha256(payload).hexdigest())
            (run/'gateway.jsonl').write_text(json.dumps(event)+'\n')
            self.assertEqual(collect(run,'qwen38-flash-next-fp8')[1]['provider_completed'], 1)
            with self.assertRaisesRegex(ValueError,'changed models'):
                collect(run,'another-provider')

    def test_conflict_diagnostic_is_independent_of_json_key_order(self):
        desk = SimpleNamespace(_editable=lambda: None)
        for order in (('LITHO1','DEP'), ('DEP','LITHO1')):
            with self.assertRaisesRegex(ValueError, 'DEP is both fixed and varied'):
                Desk.experiment(desk, factors={key:[1,2] for key in order},
                                fixed_settings={'DEP':1,'LITHO1':1}, wafer_budget=4)


if __name__ == '__main__':
    unittest.main()
