"""Strict RPC framing. Failure to produce a valid business result is an observed
candidate error; losing the independent transport is an infrastructure fault."""
import http.client
import json
import math
import socket


class CandidateError(RuntimeError):
    pass


class UnixConnection(http.client.HTTPConnection):
    def __init__(self,sock,timeout=5):
        super().__init__("workload",timeout=timeout);self.socket_path=sock
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX);self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def decode(raw):
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError("duplicate object member")
            result[k]=v
        return result
    def bad_number(v):raise ValueError("nonfinite number")
    def finite_float(text):
        value=float(text)
        if not math.isfinite(value):raise ValueError("numeric value outside finite range")
        return value
    try:
        r=json.loads(raw,object_pairs_hook=unique,parse_constant=bad_number,parse_float=finite_float)
        if not isinstance(r,dict) or type(r.get('ok')) is not bool:raise ValueError("invalid response envelope")
        if not r['ok']:raise CandidateError("business process rejected the request")
        return r["data"]
    except (KeyError,ValueError,UnicodeError,RecursionError) as error:raise CandidateError("malformed business response") from error


def same_json(left,right):
    """Object key order and a numeric spelling do not change a JSON value."""
    if type(left) is bool or type(right) is bool:return type(left) is type(right) and left==right
    if isinstance(left,(float,int)) and isinstance(right,(float,int)):return left==right
    if type(left) is not type(right):return False
    if isinstance(left,list):return len(left)==len(right) and all(same_json(x,y) for x,y in zip(left,right))
    if isinstance(left,dict):return left.keys()==right.keys() and all(same_json(left[k],right[k]) for k in left)
    return left==right


class Client:
    def __init__(self,socket_path):
        self.socket_path=str(socket_path);self.http=None
    def call(self,request):
        if self.http is None:self.http=UnixConnection(self.socket_path)
        self.http.request("POST","/dispatch",body=json.dumps(request,allow_nan=False,separators=(",",":")).encode(),
                          headers={"Content-Type":"application/json"})
        r=self.http.getresponse();body=r.read(4*1024*1024+1)
        if r.status!=200 or len(body)>4*1024*1024:raise CandidateError("invalid service response")
        return decode(body)
    def independent(self,request):
        c=Client(self.socket_path)
        try:return c.call(request)
        finally:c.close()
    def close(self):
        if self.http:self.http.close();self.http=None
