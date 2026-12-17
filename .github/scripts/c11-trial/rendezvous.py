#!/usr/bin/env python3
"""Read only run-bound public controller metadata from an isolated GitHub branch."""
import argparse
import base64
import binascii
import json
import os
from pathlib import Path
import re
import struct
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_TEMPLATE='https://api.github.com/repos/sheepyedu/LongWorkMem-Bench/contents/c11/{trial}.json?ref=coord%2Fq38next-c11-{trial}'
API=API_TEMPLATE.format(trial='trial-01')
HOST=re.compile(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*\.pinggy(?:-free)?\.link\Z')
HEAD=re.compile(r'[0-9a-f]{40}\Z')
TRIALS=('trial-01','trial-02','trial-03','trial-04')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None


def public_key(value):
    if not isinstance(value,str):raise ValueError('invalid public key')
    fields=value.strip().split()
    if len(fields)!=2 or fields[0]!='ssh-ed25519':raise ValueError('invalid public key')
    try:wire=base64.b64decode(fields[1],validate=True)
    except (ValueError,binascii.Error):raise ValueError('invalid public key') from None
    if len(wire)!=51 or wire[:4]!=struct.pack('>I',11) or wire[4:15]!=b'ssh-ed25519' or wire[15:19]!=struct.pack('>I',32):
        raise ValueError('invalid public key')
    if base64.b64encode(wire).decode()!=fields[1]:raise ValueError('noncanonical public key')
    return ' '.join(fields)+'\n'


def validate(data,run_id,attempt,head,now=None,trial='trial-01'):
    if trial not in TRIALS:raise ValueError('invalid local trial')
    if not isinstance(data,dict) or set(data)!={'schema','trial','run_id','run_attempt','operator_head','lease','host_key'}:
        raise ValueError('invalid envelope')
    if (data['schema']!='c11-rendezvous/1' or data['trial']!=trial or
        type(data['run_id']) is not int or data['run_id']!=run_id or
        type(data['run_attempt']) is not int or data['run_attempt']!=attempt or
        not isinstance(data['operator_head'],str) or not HEAD.fullmatch(data['operator_head']) or data['operator_head']!=head):
        raise ValueError('enrollment identity mismatch')
    lease=data['lease']
    if not isinstance(lease,dict) or set(lease)!={'hostname','transport','transport_port','port','generation','expires_at'}:
        raise ValueError('invalid lease')
    if not isinstance(lease['hostname'],str) or not HOST.fullmatch(lease['hostname']) or lease['transport']!='tcp':raise ValueError('invalid host or transport')
    if any(type(lease[k]) is not int or not 1024<lease[k]<65536 for k in ('transport_port','port')):raise ValueError('invalid port')
    if type(lease['generation']) is not int or not 1<=lease['generation']<=2**31-1:raise ValueError('invalid generation')
    if type(lease['expires_at']) is not int or lease['expires_at']<=(int(time.time()) if now is None else now)+30:
        raise ValueError('expired lease')
    return lease,public_key(data['host_key'])


def fetch(token,trial='trial-01'):
    if trial not in TRIALS:raise ValueError('invalid local trial')
    headers={'Accept':'application/vnd.github+json','User-Agent':'c11-trial-rendezvous','X-GitHub-Api-Version':'2022-11-28'}
    if token:headers['Authorization']='Bearer '+token
    request=Request(API_TEMPLATE.format(trial=trial),headers=headers)
    with build_opener(NoRedirect()).open(request,timeout=15) as response:
        if response.status!=200:raise ValueError('rendezvous request failed')
        payload=response.read(65537)
    if len(payload)>65536:raise ValueError('rendezvous too large')
    result=json.loads(payload)
    if result.get('encoding')!='base64' or not isinstance(result.get('content'),str):raise ValueError('invalid GitHub response')
    contents=base64.b64decode(''.join(result['content'].split()),validate=True)
    if len(contents)>8192:raise ValueError('metadata too large')
    return json.loads(contents)


def publish(root,lease,key):
    # The runner is single-user and root is its private per-run directory.
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name,data in (('address.json',json.dumps(lease)+'\n'),('host.pub',key)):
        temp=root/(name+'.tmp');path=root/name
        with temp.open('x') as stream:stream.write(data)
        temp.chmod(0o600);os.replace(temp,path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--operator-head',required=True)
    p.add_argument('--run-id',required=True,type=int);p.add_argument('--run-attempt',required=True,type=int);p.add_argument('--timeout',type=int,default=900)
    p.add_argument('--trial',choices=TRIALS,default='trial-01')
    a=p.parse_args()
    if not HEAD.fullmatch(a.operator_head) or a.run_id<1 or a.run_attempt<1 or not 1<=a.timeout<=1800:raise ValueError('invalid local identity')
    deadline=time.monotonic()+a.timeout;token=os.environ.get('GITHUB_TOKEN')
    while True:
        try:
            lease,key=validate(fetch(token,a.trial),a.run_id,a.run_attempt,a.operator_head,trial=a.trial)
            publish(a.output,lease,key);print('run-bound rendezvous accepted',flush=True);return
        except (HTTPError,URLError,OSError,ValueError,TypeError,KeyError,json.JSONDecodeError):
            if time.monotonic()>=deadline:raise RuntimeError('run-bound rendezvous unavailable') from None
            time.sleep(10)

if __name__=='__main__':main()
