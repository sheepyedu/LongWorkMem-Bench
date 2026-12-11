import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('trial',Path(__file__).with_name('trial.py'))
trial=importlib.util.module_from_spec(spec);spec.loader.exec_module(trial)


class TestTrial(unittest.TestCase):
    def test_overlay_original_task_root_and_unchanged_source(self):
        repo=Path('/var/tmp/CPU-DEV/c7-arm64-provider').resolve()
        if not repo.exists():self.skipTest('checkout unavailable')
        files=[repo/'tasks/c9/host/qualification.py',repo/'tasks/w1/gateway.py',repo/'scripts/c9_claude.py']
        before=[trial.sha(x) for x in files]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/'overlay';trial.overlay(repo,Path(__file__).parent/'patched',dest)
            code="from pathlib import Path;from tasks.c9.host.qualification import ROOT;import tasks.w1.gateway as w;import sys;assert ROOT==Path(sys.argv[1])/'tasks/c9';assert Path(w.__file__).resolve().is_relative_to(Path(sys.argv[2]))"
            env=os.environ.copy();env.update(PYTHONPATH=str(dest),PYTHONDONTWRITEBYTECODE='1')
            subprocess.run([sys.executable,'-c',code,str(repo),str(dest)],cwd=tmp,env=env,check=True)
            message={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26'}}
            result=subprocess.run([sys.executable,str(dest/'scripts/c9_claude.py'),'--serve',str(root/'unused.sock')],
                                  cwd=tmp,env=env,input=json.dumps(message)+'\n',text=True,capture_output=True,check=True)
            self.assertEqual(json.loads(result.stdout)['result']['serverInfo']['name'],'archcourt')
        self.assertEqual(before,[trial.sha(x) for x in files])

    def test_marker_binds_worker_paths_and_certificate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);campaign=root/'campaign';campaign.mkdir();(campaign/'acceptance.json').write_text('{}');marker=root/'marker.json'
            with patch.object(trial,'worker',return_value={'boot_id':'one'}):
                trial.marker(root,root,campaign,marker);trial.verify_marker(root,root,campaign,marker)
                (campaign/'acceptance.json').write_text('{"changed":true}')
                with self.assertRaises(ValueError):trial.verify_marker(root,root,campaign,marker)
            with patch.object(trial,'worker',return_value={'boot_id':'two'}):
                with self.assertRaises(ValueError):trial.verify_marker(root,root,campaign,marker)

    def test_reject_nonloopback(self):
        trial.loopback('http://127.0.0.1:1234/v1/chat/completions')
        for url in ('https://example.test:443/','http://127.0.0.1:2/?secret=x','http://u:p@127.0.0.1:2/'):
            with self.assertRaises(ValueError):trial.loopback(url)

    def test_safe_artifact_and_private_total(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);support=root/'workspace/operator/.github/scripts/c9-trial';support.mkdir(parents=True)
            source='''import json,sys\nfrom pathlib import Path\nif sys.argv[1]=='run':\n p=Path(sys.argv[sys.argv.index('--trial')+1]);p.mkdir();(p/'result.json').write_text(json.dumps({'status':'complete','stage_code':'complete','total':43.5,'sealed_stages':3,'certificate_sha256':'a'*64,'score_sha256':'b'*64,'context_assertion':{'window':272000,'percent':90,'verified_invocations':5},'private':'do-not-publish'}))\n'''
            (support/'trial.py').write_text(source);(support/'lease_proxy.py').write_text('import time;time.sleep(20)\n')
            (support/'rendezvous.py').write_text('import sys\nfrom pathlib import Path\np=Path(sys.argv[sys.argv.index("--output")+1]);(p/"host.pub").write_text("ssh-ed25519 public\\n");(p/"address.json").write_text("{}")\n')
            temp=root/'temp/c9-trial';temp.mkdir(parents=True);(temp/'runner.key').touch()
            bin=root/'bin';bin.mkdir();curl=bin/'curl'
            curl.write_text('''#!/bin/sh\nfor arg in "$@"; do\n case "$arg" in @*) cp "${arg#@}" "$CAPTURED_RECEIPT";; esac\ndone\nexit 0\n''');curl.chmod(0o755)
            env=os.environ.copy();env.update(PATH=str(bin)+os.pathsep+env['PATH'],GITHUB_WORKSPACE=str(root/'workspace'),RUNNER_TEMP=str(root/'temp'),CAPTURED_RECEIPT=str(root/'captured.json'),OPERATOR_COMMIT='a'*40,GITHUB_RUN_ID='1',GITHUB_RUN_ATTEMPT='1')
            subprocess.run(['bash',str(Path(__file__).with_name('run-trial.sh'))],env=env,capture_output=True,check=True)
            public=json.loads((temp/'receipt.json').read_text());private=json.loads((root/'captured.json').read_text())
            self.assertNotIn('total',public);self.assertNotIn('private',public);self.assertEqual(private['total'],43.5)
            self.assertNotIn('private',private);self.assertEqual(private['trial'],'trial-01')

    def test_distinct_trial_failure_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);support=root/'workspace/operator/.github/scripts/c9-trial';support.mkdir(parents=True)
            (support/'trial.py').write_text('raise SystemExit(1)\n')
            env=os.environ.copy();env.update(GITHUB_WORKSPACE=str(root/'workspace'),RUNNER_TEMP=str(root/'temp'),C9_TRIAL_ID='trial-04')
            run=subprocess.run(['bash',str(Path(__file__).with_name('run-trial.sh'))],env=env,capture_output=True)
            self.assertNotEqual(run.returncode,0)
            receipt=json.loads((root/'temp/c9-trial/receipt.json').read_text())
            self.assertEqual(receipt,{'trial':'trial-04','status':'failed','stage_code':'admission'})
