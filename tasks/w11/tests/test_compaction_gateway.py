import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tasks.w1.gateway import Gateway, MODEL, RetryableResponseError, anthropic, collect_chat_stream
from tasks.w11.claude import inspect_compaction_reply

PREFIX = 'CRITICAL: Respond with TEXT ONLY. Do NOT call any tools.'
MARKER = 'Your task is to create a detailed summary of the conversation so far'
USAGE = {'prompt_tokens': 253574, 'completion_tokens': 4562}

def reply(content='', finish='stop'):
    return {'id':'one','model':MODEL,'choices':[{'finish_reason':finish,'message':{'role':'assistant','content':content}}], 'usage':USAGE}

def payload(text):
    return {'model':MODEL,'max_tokens':16384,'messages':[{'role':'user','content':text}]}

class CompactionGatewayTest(unittest.TestCase):
    def test_reasoning_alias_preserved_and_supplied_to_tool_history(self):
        chunks = [
            {'id':'id','model':MODEL,'choices':[{'delta':{'reasoning':'first '}}]},
            {'choices':[{'delta':{'reasoning':'second','tool_calls':[{'index':0,'id':'call','function':{'name':'mcp__station__shell','arguments':'{}'}}]},'finish_reason':'tool_calls'}]},
            {'choices':[],'usage':USAGE},
        ]
        stream = BytesIO(b''.join(b'data: '+json.dumps(x).encode()+b'\n\n' for x in chunks))
        obj = collect_chat_stream(stream)
        self.assertEqual(obj['choices'][0]['message']['reasoning'], 'first second')
        self.assertEqual(obj['usage'], USAGE)
        memory = {}
        anthropic(obj,memory)
        self.assertEqual(memory['call'],'first second')

    def test_only_empty_native_compaction_is_rejected(self):
        compaction = PREFIX+'\n\n'+MARKER+' in detail'
        with self.assertRaises(RetryableResponseError): inspect_compaction_reply(payload(compaction), reply())
        for text, obj in [('normal task',reply()), (MARKER,reply()), (PREFIX,reply()), (compaction,reply('summary')), (compaction,reply('', 'length'))]:
            inspect_compaction_reply(payload(text),obj)
        tool_reply=reply();tool_reply['choices'][0]['message']['tool_calls']=[{'id':'x'}]
        inspect_compaction_reply(payload(compaction),tool_reply)

    def test_gateway_returns_retryable_502_then_real_reply_with_receipts(self):
        q = payload(PREFIX+'\n\n'+MARKER)
        responses=[reply(),reply('summary')]
        def transport(_req,timeout):
            result=BytesIO(json.dumps(responses.pop(0)).encode());result.status=200;result.headers={};return result
        def call(gw,query):
            req=Request(gw.base+'/v1/messages',data=json.dumps(query).encode(),headers={'x-api-key':gw.token,'Content-Type':'application/json'})
            with urlopen(req) as response: return json.load(response)
        with TemporaryDirectory() as folder:
            run=Path(folder);(run/'trace').mkdir()
            with Gateway('fixture',run,inspect_result=inspect_compaction_reply) as gw, patch.object(gw.opener,'open',transport):
                with self.assertRaises(HTTPError) as error: call(gw,q)
                self.assertEqual(error.exception.code,502)
                self.assertEqual(call(gw,q)['content'][0]['text'],'summary')
            a,b=[json.loads((run/'trace'/f'api-{i:04}.json').read_text()) for i in (1,2)]
            self.assertEqual((a['upstream_status'],a['status'],a['failure_kind']),(200,502,'retryable_response'))
            self.assertEqual((a['response']['usage'],b['response']['usage']),(USAGE,USAGE))
            self.assertEqual(a['request'],b['request'])

    def test_inspect_result_rejection_keeps_actual_response(self):
        def transport(_req,timeout):
            obj=BytesIO(json.dumps(reply('actual')).encode());obj.status=200;obj.headers={};return obj
        def reject(_request, _reply): raise RetryableResponseError('retry')
        with TemporaryDirectory() as folder:
            run=Path(folder);(run/'trace').mkdir()
            with Gateway('fixture',run,inspect_result=reject) as gw, patch.object(gw.opener,'open',transport):
                req=Request(gw.base+'/v1/messages',data=json.dumps(payload('ordinary')).encode(),headers={'x-api-key':gw.token,'Content-Type':'application/json'})
                with self.assertRaises(HTTPError): urlopen(req)
            record=json.loads((run/'trace/api-0001.json').read_text())
            self.assertEqual(record['response'],reply('actual'))
            self.assertEqual(record['upstream_status'],200)
