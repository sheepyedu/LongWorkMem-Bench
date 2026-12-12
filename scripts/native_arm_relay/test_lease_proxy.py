import asyncio
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import lease_proxy as m


class FakeProcess:
    def __init__(self):self.returncode=None
    def terminate(self):self.returncode=0
    async def wait(self):return self.returncode


class FakeProxy(m.Proxy):
    def __init__(self,ports):
        super().__init__(Path('/key'),Path('/known'),'pinned',19000,interval=.02);self.ports=ports
    async def connect(self,lease):
        port=self.ports[lease.generation];await m.probe(port)
        ch=m.Channel(lease,port,FakeProcess());self.channels.add(ch);return ch


def lease(generation):
    return m.parse_lease({'hostname':'example.run.pinggy-free.link','transport_port':12000+generation,
                          'port':19000,'generation':generation,'expires_at':int(time.time())+60},19000)


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_validation(self):
        initial={'hostname':'a.pinggy.link','transport_port':2222,'port':19000}
        self.assertEqual(m.parse_lease(initial,19000).generation,1)
        with self.assertRaises(ValueError):m.parse_lease(initial,19000,standby=True)
        for field,value in [('hostname','a.pinggy.link.attacker.test'),('hostname','pinggy.link'),
                            ('port',19001),('generation',True),('expires_at',0),('transport_port',True)]:
            bad=dict(initial);bad[field]=value
            with self.assertRaises(ValueError):m.parse_lease(bad,19000)

    async def test_switch_preserves_inflight_without_replay(self):
        held=asyncio.Event();release=asyncio.Event();counts={'old':0,'new':0}
        async def serve_one(name,reader,writer):
            data=await reader.readuntil(b'\r\n\r\n')
            if data.startswith(b'GET /probe '):body=b'{"ready":true}'
            else:
                counts[name]+=1
                if name=='old':held.set();await release.wait()
                body=name.encode()
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\nConnection: close\r\n\r\n'+body)
            await writer.drain();writer.close();await writer.wait_closed()
        oldserver=await asyncio.start_server(lambda r,w:serve_one('old',r,w),'127.0.0.1',0)
        newserver=await asyncio.start_server(lambda r,w:serve_one('new',r,w),'127.0.0.1',0)
        proxy=FakeProxy({1:oldserver.sockets[0].getsockname()[1],2:newserver.sockets[0].getsockname()[1]})
        listener=await asyncio.start_server(proxy.client,'127.0.0.1',0);port=listener.sockets[0].getsockname()[1]
        try:
            await proxy.switch(lease(1));old=proxy.current
            r1,w1=await asyncio.open_connection('127.0.0.1',port)
            w1.write(b'POST /v1/chat/completions HTTP/1.1\r\nContent-Length: 0\r\n\r\n');await w1.drain();await asyncio.wait_for(held.wait(),3)
            await proxy.switch(lease(2))
            self.assertTrue(old.retiring);self.assertIsNone(old.process.returncode)
            r2,w2=await asyncio.open_connection('127.0.0.1',port)
            w2.write(b'GET /result HTTP/1.1\r\n\r\n');await w2.drain()
            self.assertIn(b'new',await asyncio.wait_for(r2.read(200),3));w2.close();await w2.wait_closed()
            release.set();self.assertIn(b'old',await asyncio.wait_for(r1.read(200),3));w1.close();await w1.wait_closed()
            for _ in range(20):
                if old.process.returncode is not None:break
                await asyncio.sleep(.01)
            self.assertEqual(counts,{'old':1,'new':1});self.assertEqual(old.process.returncode,0)
            self.assertFalse(await proxy.switch(lease(1)))
        finally:
            release.set();listener.close();await listener.wait_closed();await proxy.close()
            oldserver.close();newserver.close();await oldserver.wait_closed();await newserver.wait_closed()

class ReceiptTests(unittest.TestCase):
    def test_c9_completed_receipt_requires_verified_grade_and_context(self):
        from arm64_http import valid_result
        receipt = {
            "trial":"trial-01", "status":"complete", "stage_code":"complete", "total":0.0,
            "sealed_stages":4, "certificate_sha256":"a"*64, "score_sha256":"b"*64,
            "context_assertion":{"window":272000, "percent":90, "verified_invocations":5},
        }
        self.assertTrue(valid_result(receipt,"trial-01","C9"))
        for change in ({"total":True}, {"total":101}, {"sealed_stages":6}, {"score_sha256":"bad"}):
            self.assertFalse(valid_result({**receipt,**change},"trial-01","C9"))
        self.assertFalse(valid_result(receipt,"trial-02","C9"))
        self.assertFalse(valid_result(receipt,"trial-01","C10"))

class ProgressTests(unittest.TestCase):
    def test_progress_accepts_only_the_enrolled_trial_and_bounded_counts(self):
        from arm64_http import valid_progress
        report = {"trial":"trial-01", "phase":"grade", "sealed_stages":5,
                  "graded_units":17, "api_requests":231, "tool_receipts":220}
        self.assertTrue(valid_progress(report,"trial-01","C7"))
        for update in ({"trial":"trial-02"}, {"phase":"untrusted"}, {"graded_units":36},
                       {"tool_receipts":True}, {"extra":"private"}):
            self.assertFalse(valid_progress({**report,**update},"trial-01","C7"))
        self.assertFalse(valid_progress(report,"trial-01","C10"))
