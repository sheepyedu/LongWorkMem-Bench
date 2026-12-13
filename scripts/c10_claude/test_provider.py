import json
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from scripts.c10_claude.participant import MODEL, URL, check_reply, check_resume_config, provider_config
from tasks.w1.gateway import Gateway


class ProviderTest(TestCase):
    def test_config_and_resume(self):
        with patch.dict(os.environ, {}, clear=True):
            legacy=provider_config()
        self.assertEqual((legacy['model'],legacy['url'],legacy['window'],legacy['percent']), (MODEL,URL,475000,None))
        check_resume_config({'model':MODEL,'compaction_window_setting':475000},legacy)
        env={'LWM_C10_PROVIDER':'qwen','LWM_C10_MODEL':'qwen4-test','LWM_C10_CHAT_URL':'http://127.0.0.1/chat/completions'}
        with patch.dict(os.environ, env, clear=True): config=provider_config()
        self.assertEqual((config['window'],config['percent']),(272000,90))
        manifest={'model':config['model'],'compaction_window_setting':272000,'compaction_percent_setting':90,
                  'provider_mode':'qwen','provider_url':config['url']}
        check_resume_config(manifest,config)
        for key in manifest:
            wrong=dict(manifest);wrong[key]='different'
            with self.assertRaises(ValueError):check_resume_config(wrong,config)
        with patch.dict(os.environ,{**env,'LWM_C10_CHAT_URL':'https://user:secret@example.test/chat'},clear=True):
            with self.assertRaises(ValueError):provider_config()

    def test_gateway_qwen_payload_and_response_identity(self):
        query={'model':'qwen4-test','max_tokens':16384,'messages':[{'role':'user','content':'hello'}]}
        captured=[]
        def exchange(model):
            def transport(req,timeout):
                captured.append(json.loads(req.data))
                reply={'id':'fixture','model':model,'choices':[{'finish_reason':'stop','message':{'content':'ok'}}],
                       'usage':{'prompt_tokens':2,'completion_tokens':1}}
                response=BytesIO(json.dumps(reply).encode());response.status=200;response.headers={}
                return response
            return transport
        with TemporaryDirectory() as folder:
            path=Path(folder);(path/'trace').mkdir()
            with Gateway('fixture',path,model='qwen4-test',url='http://127.0.0.1/upstream',direct_response='qwen',
                         inspect_reply=lambda r:check_reply('qwen4-test',r)) as gateway:
                def call():
                    request=Request(gateway.base+'/v1/messages',data=json.dumps(query).encode(),headers={'x-api-key':gateway.token})
                    return urlopen(request)
                gateway.opener.open=exchange('qwen4-test')
                with call() as result:self.assertEqual(json.load(result)['model'],'qwen4-test')
                gateway.opener.open=exchange('different')
                with self.assertRaises(HTTPError):call()
        self.assertEqual(captured[0]['max_tokens'],16384)
        self.assertFalse(captured[0]['enable_thinking'])
        self.assertEqual(captured[0]['chat_template_kwargs'],{'enable_thinking':False})
