"""Pinned-epoch transport retry for one non-streaming chat request at a time."""
import io
import ipaddress
import json
import re
import threading
import time
import uuid
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler,ProxyHandler,Request,build_opener


class Uncertain(OSError):pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None


def local_base(url):
    p=urlsplit(url)
    try:local=ipaddress.ip_address(p.hostname).is_loopback
    except (ValueError,TypeError):local=False
    if (p.scheme!='http' or not local or not p.port or p.path!='/v1/chat/completions'
        or p.username is not None or p.password is not None or p.query or p.fragment):raise ValueError('invalid relay endpoint')
    return f'http://{p.netloc}'


class Reply(io.BytesIO):
    def __init__(self,status,body,headers):
        super().__init__(body);self.status=status;self.headers=headers


class RecoveringOpener:
    def __init__(self,url,*,model,max_wait=600,pause=2,opener=None):
        self.url=url;self.base=local_base(url);self.max_wait=max_wait;self.pause=pause
        if not isinstance(model,str) or not model:raise ValueError('expected model required')
        self.model=model;self.opener=opener or build_opener(NoRedirect(),ProxyHandler({}));self.epoch=None;self.broken=False;self.lock=threading.Lock()

    def current_epoch(self):
        req=Request(self.base+'/relay/epoch')
        with self.opener.open(req,timeout=8) as response:
            raw=response.read(4097)
        if len(raw)>4096:raise Uncertain('invalid relay epoch response')
        data=json.loads(raw);epoch=data.get('epoch')
        if not isinstance(epoch,str) or not re.fullmatch('[0-9a-f]{32}',epoch):raise Uncertain('invalid relay epoch')
        if self.epoch is not None and self.epoch!=epoch:raise Uncertain('relay epoch changed')
        self.epoch=epoch;return epoch

    def fail_closed(self):
        with self.lock:self.broken=True

    def open(self,request,timeout=600):
        with self.lock:
            if self.broken:raise Uncertain('relay transport is closed after uncertain or failed request')
            try:return self._open(request,timeout)
            except (Uncertain,HTTPError,ValueError,KeyError,TypeError):
                self.broken=True
                raise

    def _open(self,request,timeout=600):
        if request.full_url!=self.url or request.get_method()!='POST' or not isinstance(request.data,bytes):raise ValueError('unsupported request')
        try:query=json.loads(request.data)
        except (TypeError,ValueError):raise Uncertain('invalid chat request') from None
        if not isinstance(query,dict) or query.get('model')!=self.model or query.get('stream') is not False:raise Uncertain('invalid model or streaming mode')
        request_id=uuid.uuid4().hex;deadline=time.monotonic()+min(timeout,self.max_wait)
        while time.monotonic()<deadline:
            try:
                epoch=self.current_epoch()
                wire=Request(self.url,data=request.data,method='POST',headers={'Content-Type':'application/json',
                    'X-Relay-Epoch':epoch,'X-Relay-Request-Id':request_id})
                try:response=self.opener.open(wire,timeout=min(30,max(1,deadline-time.monotonic())))
                except HTTPError as error:response=error
                with response:
                    status=getattr(response,'status',None) or response.code
                    outcome=response.headers.get('X-Relay-Outcome');reported=response.headers.get('X-Relay-Epoch')
                    body=response.read((8<<20)+1)
                if len(body)>8<<20:raise Uncertain('relay response exceeds bound')
                if reported is not None and reported!=epoch:raise Uncertain('relay epoch changed')
                if outcome=='final':
                    if reported!=epoch:raise Uncertain('missing relay epoch')
                    headers={'x-relay-request-id':request_id,'x-relay-epoch':epoch,'Content-Type':'application/json'}
                    if 200<=status<300:
                        try:data=json.loads(body)
                        except (TypeError,ValueError):raise Uncertain('invalid provider response') from None
                        if not isinstance(data,dict) or data.get('model')!=self.model:raise Uncertain('provider model differs')
                        return Reply(status,body,headers)
                    raise HTTPError(self.url,status,'provider response',headers,io.BytesIO(body))
                if outcome in ('epoch_mismatch','body_mismatch','uncacheable','uncertain','invalid_id','invalid_body','full'):
                    raise Uncertain('relay cannot safely recover request')
                if outcome not in ('pending','capacity') and status not in (502,503,504):raise Uncertain('invalid relay response')
            except HTTPError as e:
                # An explicitly cached final provider error must remain a final error.
                if e.headers and e.headers.get('x-relay-request-id')==request_id:raise
                if e.code not in (502,503,504):raise Uncertain('relay control request failed') from None
            except Uncertain:raise
            except (URLError,TimeoutError,OSError):pass
            remaining=deadline-time.monotonic()
            if remaining>0:time.sleep(min(self.pause,remaining))
        raise Uncertain('transport recovery deadline exceeded')
