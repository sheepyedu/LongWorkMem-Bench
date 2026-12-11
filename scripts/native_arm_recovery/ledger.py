"""Bounded per-controller epoch deduplication for non-streaming model calls.

The model callable is invoked at most once for each logical request ID. This
module deliberately does not retry the model itself, including on exceptions.
"""
from dataclasses import dataclass,field
import hashlib
import hmac
import re
import secrets
import threading

ID=re.compile(r'[0-9a-f]{32}\Z')


@dataclass
class Entry:
    request_sha:str
    ready:threading.Event=field(default_factory=threading.Event)
    status:int|None=None
    body:bytes=b''
    outcome:str='pending'


class Ledger:
    def __init__(self,*,max_entries=20000,max_bytes=256<<20,max_response=8<<20,max_active=8):
        if min(max_entries,max_bytes,max_response,max_active)<1:raise ValueError('invalid bounds')
        self.epoch=secrets.token_hex(16);self.max_entries=max_entries;self.max_bytes=max_bytes
        self.max_response=max_response;self.max_active=max_active;self.active=0;self.bytes=0
        self.lock=threading.Lock();self.entries={}

    def execute(self,epoch,request_id,payload,produce,*,wait=1):
        if not isinstance(epoch,str) or not hmac.compare_digest(epoch,self.epoch):return 409,b'', 'epoch_mismatch'
        if not isinstance(request_id,str) or not ID.fullmatch(request_id):return 400,b'','invalid_id'
        if not isinstance(payload,bytes) or not 0<len(payload)<=8<<20:return 413,b'','invalid_body'
        digest=hashlib.sha256(payload).hexdigest()
        with self.lock:
            row=self.entries.get(request_id)
            if row:
                if not hmac.compare_digest(row.request_sha,digest):return 409,b'','body_mismatch'
                owner=False
            else:
                if len(self.entries)>=self.max_entries:return 503,b'','full'
                if self.active>=self.max_active:return 503,b'','capacity'
                row=Entry(digest);self.entries[request_id]=row;self.active+=1;owner=True
        if owner:
            try:
                status,body=produce(payload)
                if type(status) is not int or not 100<=status<=599 or not isinstance(body,bytes):raise ValueError('invalid producer result')
                with self.lock:
                    if len(body)>self.max_response or self.bytes+len(body)>self.max_bytes:
                        row.status,row.body,row.outcome=507,b'','uncacheable'
                    else:
                        self.bytes+=len(body);row.status,row.body,row.outcome=status,body,'final'
            except Exception:
                # Once dispatched, the upstream outcome may be unknowable. Never resubmit.
                with self.lock:row.status,row.body,row.outcome=502,b'','uncertain'
            finally:
                with self.lock:self.active-=1;row.ready.set()
        elif not row.ready.wait(wait):return 202,b'','pending'
        return row.status,row.body,row.outcome
