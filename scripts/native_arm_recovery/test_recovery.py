import json
import importlib.util
import socket
import struct
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event,Thread
import unittest
from urllib.error import HTTPError,URLError
from urllib.request import ProxyHandler,Request,build_opener

from arm64_http import model_service
from client import RecoveringOpener,Uncertain
from ledger import Ledger


class Tests(unittest.TestCase):
    def test_concurrent_duplicate_executes_once_and_body_conflict_fails(self):
        ledger=Ledger();entered=Event();release=Event();count=[];result=[]
        def producer(body):count.append(1);entered.set();release.wait(3);return 200,b'ok'
        def owner():result.append(ledger.execute(ledger.epoch,'a'*32,b'body',producer))
        thread=Thread(target=owner);thread.start();self.assertTrue(entered.wait(2))
        self.assertEqual(ledger.execute(ledger.epoch,'a'*32,b'body',producer,wait=.01)[2],'pending')
        self.assertEqual(ledger.execute(ledger.epoch,'a'*32,b'changed',producer)[2],'body_mismatch')
        release.set();thread.join()
        self.assertEqual(ledger.execute(ledger.epoch,'a'*32,b'body',producer),(200,b'ok','final'))
        self.assertEqual(len(count),1)

    def test_capacity_oversize_and_exception_fail_closed(self):
        ledger=Ledger(max_entries=1,max_bytes=2,max_response=2)
        self.assertEqual(ledger.execute(ledger.epoch,'b'*32,b'x',lambda _: (200,b'big'))[2],'uncacheable')
        self.assertEqual(ledger.execute(ledger.epoch,'b'*32,b'x',lambda _: self.fail('duplicate'))[2],'uncacheable')
        self.assertEqual(ledger.execute(ledger.epoch,'c'*32,b'x',lambda _: (200,b'1'))[2],'full')
        other=Ledger();calls=[]
        def broken(_):calls.append(1);raise OSError('unknown upstream outcome')
        self.assertEqual(other.execute(other.epoch,'d'*32,b'x',broken)[2],'uncertain')
        self.assertEqual(other.execute(other.epoch,'d'*32,b'x',broken)[2],'uncertain');self.assertEqual(len(calls),1)
        self.assertEqual(other.execute('0'*32,'d'*32,b'x',broken)[2],'epoch_mismatch')

    def test_default_limits_cover_long_trial(self):
        ledger=Ledger();self.assertEqual((ledger.max_entries,ledger.max_bytes),(20000,256<<20))
        for n in range(2500):
            self.assertEqual(ledger.execute(ledger.epoch,f'{n:032x}',b'x',lambda _: (200,b'y'))[2],'final')
        self.assertEqual(len(ledger.entries),2500)

    def test_lost_response_recovers_same_request_with_one_upstream(self):
        calls=[]
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']));calls.append(1)
                body=json.dumps({'model':'qwen4-35b-a3b','choices':[],'usage':{}}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);thread=Thread(target=upstream.serve_forever,daemon=True);thread.start()
        with TemporaryDirectory() as tmp:
            service=model_service(Path(tmp),upstream.server_port,'trial-01',transactional=True)
            url=f'http://127.0.0.1:{service.server_port}/v1/chat/completions';real=build_opener(ProxyHandler({}))
            class DropFirst:
                dropped=False;ids=[]
                def open(self,req,timeout):
                    result=real.open(req,timeout=timeout)
                    if req.get_method()=='POST':
                        self.ids.append(req.get_header('X-relay-request-id'))
                        if not self.dropped:
                            self.dropped=True;result.read();result.close();raise URLError('synthetic lost response')
                    return result
            drop=DropFirst();transport=RecoveringOpener(url,model='qwen4-35b-a3b',max_wait=4,pause=.01,opener=drop)
            req=Request(url,data=json.dumps({'model':'qwen4-35b-a3b','stream':False}).encode())
            try:
                with transport.open(req,timeout=4) as response:
                    self.assertEqual(json.load(response)['model'],'qwen4-35b-a3b')
                    self.assertEqual(response.headers['x-relay-request-id'],drop.ids[0])
                self.assertEqual(len(calls),1);self.assertEqual(len(drop.ids),2);self.assertEqual(len(set(drop.ids)),1)
                transport.epoch='0'*32
                with self.assertRaises(Uncertain):transport.open(req,timeout=2)
                self.assertEqual(len(calls),1)
            finally:service.shutdown();service.server_close()
        upstream.shutdown();upstream.server_close();thread.join()

    def test_bad_model_or_provider_error_latches_circuit(self):
        for provider_status in (200,502):
            calls=[]
            class Upstream(BaseHTTPRequestHandler):
                def log_message(self,*args):pass
                def do_POST(self):
                    self.rfile.read(int(self.headers['Content-Length']));calls.append(1)
                    body=json.dumps({'model':'wrong'}).encode()
                    self.send_response(provider_status);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);thread=Thread(target=upstream.serve_forever,daemon=True);thread.start()
            with TemporaryDirectory() as tmp:
                service=model_service(Path(tmp),upstream.server_port,'trial-01',transactional=True)
                url=f'http://127.0.0.1:{service.server_port}/v1/chat/completions'
                transport=RecoveringOpener(url,model='qwen4-35b-a3b',max_wait=3,pause=.01)
                req=Request(url,data=json.dumps({'model':'qwen4-35b-a3b','stream':False}).encode())
                try:
                    with self.assertRaises((Uncertain,HTTPError)):transport.open(req,timeout=3)
                    with self.assertRaises(Uncertain):transport.open(req,timeout=3)
                    self.assertEqual(len(calls),1)
                finally:service.shutdown();service.server_close()
            upstream.shutdown();upstream.server_close();thread.join()

    def test_reviewed_gateway_retains_model_and_transaction_audit(self):
        spec=importlib.util.spec_from_file_location('reviewed_gateway',Path(__file__).parent/'recovery_gateway.py')
        gateway=importlib.util.module_from_spec(spec);spec.loader.exec_module(gateway)
        calls=[]
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])));calls.append(payload['model'])
                body=json.dumps({'id':'fixture','model':'qwen4-35b-a3b','choices':[{'message':{'content':'ok'},'finish_reason':'stop'}],
                                 'usage':{'prompt_tokens':2,'completion_tokens':1}}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);thread=Thread(target=upstream.serve_forever,daemon=True);thread.start()
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'trace').mkdir();service=model_service(root,upstream.server_port,'trial-01',transactional=True)
            url=f'http://127.0.0.1:{service.server_port}/v1/chat/completions'
            try:
                with gateway.Gateway('fixture',root,model='qwen4-35b-a3b',url=url) as g:
                    g.opener=RecoveringOpener(url,model='qwen4-35b-a3b',max_wait=3,pause=.01)
                    request=Request(g.base+'/v1/messages',data=json.dumps({'model':'qwen4-35b-a3b','max_tokens':99,'messages':[{'role':'user','content':'hello'}]}).encode(),headers={'x-api-key':g.token})
                    with build_opener(ProxyHandler({})).open(request,timeout=5) as response:self.assertEqual(json.load(response)['model'],'qwen4-35b-a3b')
                receipt=json.loads((root/'trace/api-0001.json').read_text())
                self.assertEqual(receipt['response']['model'],'qwen4-35b-a3b')
                self.assertEqual(len(receipt['relay_request_id']),32);self.assertEqual(len(receipt['relay_epoch']),32)
                self.assertEqual(calls,['qwen4-35b-a3b'])
            finally:service.shutdown();service.server_close()
        upstream.shutdown();upstream.server_close();thread.join()

    def test_disconnected_client_does_not_trigger_double_error(self):
        accepted=Event();release=Event()
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']));accepted.set();release.wait(3)
                body=b'{"model":"qwen4-35b-a3b"}'
                self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        upstream=ThreadingHTTPServer(('127.0.0.1',0),Upstream);thread=Thread(target=upstream.serve_forever,daemon=True);thread.start()
        with TemporaryDirectory() as tmp:
            service=model_service(Path(tmp),upstream.server_port,'trial-01',transactional=True);errors=[]
            service.handle_error=lambda *args:errors.append('handler_error')
            try:
                opener=build_opener(ProxyHandler({}))
                with opener.open(f'http://127.0.0.1:{service.server_port}/relay/epoch',timeout=3) as response:epoch=json.load(response)['epoch']
                body=b'{"model":"qwen4-35b-a3b","stream":false}'
                sock=socket.create_connection(('127.0.0.1',service.server_port),timeout=3)
                request=(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Length: '+str(len(body)).encode()+
                         b'\r\nX-Relay-Epoch: '+epoch.encode()+b'\r\nX-Relay-Request-Id: '+b'a'*32+b'\r\n\r\n'+body)
                sock.sendall(request);self.assertTrue(accepted.wait(3))
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));sock.close();release.set()
                time.sleep(.2);self.assertEqual(errors,[])
            finally:release.set();service.shutdown();service.server_close()
        upstream.shutdown();upstream.server_close();thread.join()
