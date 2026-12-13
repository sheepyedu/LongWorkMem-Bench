import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.c9_claude import check_provider_model, participant_output


class ParticipantOutput(unittest.TestCase):
    def test_provider_response_must_name_the_configured_model(self):
        check_provider_model("qwen4-35b-a3b", {"model": "qwen4-35b-a3b"})
        for reply in ({}, {"model": "qwen4-35b-a3b-backup"}):
            with self.subTest(reply=reply), self.assertRaisesRegex(ValueError, "configured model"):
                check_provider_model("qwen4-35b-a3b", reply)

    def test_small_output_keeps_the_native_result(self):
        with patch('tasks.c9.host.release.docker') as docker:
            self.assertEqual(participant_output('seat','failed',9), {'exit_code':9,'output':'failed'})
            docker.assert_not_called()

    def test_saved_payload_is_complete_and_preview_bounded(self):
        value='例💡\n'*30000
        def execute(*argv, input, capture_output):
            self.assertEqual(argv[:5], ('exec','-i','seat','python3','-c'))
            return subprocess.run(argv[3:],input=input,capture_output=capture_output,check=True)
        with patch('tasks.c9.host.release.docker', side_effect=execute):
            reply=participant_output('seat',value,7)
        file=Path(reply['artifact']['path'])
        try:
            self.assertEqual(file.read_text(),value)
            self.assertEqual(reply['artifact']['sha256'],hashlib.sha256(file.read_bytes()).hexdigest())
            self.assertEqual(reply['artifact']['bytes'],len(value.encode()))
            self.assertEqual(reply['exit_code'],7)
            self.assertLess(len(json.dumps(reply).encode()),6000)
        finally:
            file.unlink()
