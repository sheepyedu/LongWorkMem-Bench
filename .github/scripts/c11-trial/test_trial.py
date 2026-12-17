import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import trial

class TestDriver(unittest.TestCase):
    def test_only_credential_free_loopback(self):
        for u in ('http://127.0.0.1:18780/v1/chat/completions','http://[::1]:123/v1'):
            trial.loopback(u)
        for u in ('https://127.0.0.1:123/v1','http://example.com:123/v1','http://a@127.0.0.1:123/v1','http://127.0.0.1:123/v1?q=1'):
            with self.assertRaises(ValueError): trial.loopback(u)
    def test_marker_binds_boot_and_certificate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'acceptance').mkdir();cert=root/'acceptance/admission.json';cert.write_text('{}')
            with patch.object(trial,'worker',return_value={'boot_id':'a'}):a=trial.record(root,root)
            cert.write_text('{"other":1}')
            with patch.object(trial,'worker',return_value={'boot_id':'a'}):b=trial.record(root,root)
            self.assertNotEqual(a,b)
            with patch.object(trial,'worker',return_value={'boot_id':'b'}):c=trial.record(root,root)
            self.assertNotEqual(b,c)

if __name__=='__main__':unittest.main()

class TestReceiptFilter(unittest.TestCase):
    def test_private_score_is_removed_from_public_receipt(self):
        import subprocess, sys
        shell=Path(__file__).with_name('run-trial.sh').read_text()
        program=shell.split('<<\'PY\'\n',1)[1].split('\nPY\n',1)[0]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'trial').mkdir()
            result={'trial':'trial-01','status':'complete','stage_code':'complete','total':42.0,'sealed_stages':5,'certificate_sha256':'a'*64,'score_sha256':'b'*64,'context_assertion':{'window':272000,'percent':90,'output':8192,'verified_invocations':5}}
            (p/'trial/result.json').write_text(json.dumps(result))
            subprocess.run([sys.executable,'-c',program,d,'trial','trial-01'],check=True,capture_output=True)
            public=json.loads((p/'receipt.json').read_text());private=json.loads((p/'private-receipt.json').read_text())
            self.assertEqual(private['total'],42.0);self.assertNotIn('total',public);self.assertEqual(public['status'],'complete')
            result['sealed_stages']=4;(p/'trial/result.json').write_text(json.dumps(result))
            subprocess.run([sys.executable,'-c',program,d,'trial','trial-01'],check=True,capture_output=True)
            self.assertEqual(json.loads((p/'receipt.json').read_text())['status'],'failed')
