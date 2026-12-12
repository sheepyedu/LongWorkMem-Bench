#!/usr/bin/env python3
"""Optional C10 count-only progress reporter; it never forwards task content."""
import argparse
import ipaddress
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

PHASES=frozenset(('preflight','overlay_preflight','trial','grade','post_verify','collect','complete'))
TRIALS=frozenset(('trial-01','trial-02','trial-03','trial-04'))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None


def endpoint(url):
    parsed=urlsplit(url)
    try:local=ipaddress.ip_address(parsed.hostname).is_loopback
    except (ValueError,TypeError):local=False
    if (parsed.scheme!='http' or not local or not parsed.port or parsed.path!='/progress'
        or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment):
        raise ValueError('progress endpoint must be a direct numeric loopback URL')
    return url


def read_json(path):
    if path.stat().st_size>1048576:raise ValueError('metadata too large')
    return json.loads(path.read_bytes())


class Scanner:
    def __init__(self,trial,root):
        if trial not in TRIALS:raise ValueError('invalid trial ID')
        self.trial=trial;self.root=root;self.phase='preflight';self.cursors={}

    def scan(self):
        try:
            phase=read_json(self.root/'private/progress-phase.json').get('phase')
            if phase in PHASES:self.phase=phase
        except (OSError,ValueError,TypeError,AttributeError):pass
        trace=self.root/'run/trace';run=self.root/'run';frozen=0;built=0
        try:
            turns=read_json(run/'manifest.json')['turns']
            if isinstance(turns,list):
                for n,turn in enumerate(turns[:5],1):
                    if not isinstance(turn,dict) or turn.get('stage')!=n:break
                    source=turn.get('source');binary=turn.get('binary')
                    if not isinstance(source,str) or not re.fullmatch(r'[0-9a-f]{64}',source) or not (run/'artifacts'/f'{source}.tar.gz').is_file():break
                    frozen+=1
                    if isinstance(binary,str) and re.fullmatch(r'[0-9a-f]{64}',binary) and (run/'releases'/f'r{n}').is_dir():built+=1
        except (OSError,ValueError,TypeError,KeyError):pass
        try:
            api=min(1000000,sum(1 for p in trace.glob('api-*.json') if re.fullmatch(r'api-[0-9]+\.json',p.name)))
        except OSError:api=0
        for n in range(1,6):
            path=trace/f'tools-{n}.jsonl';offset,count=self.cursors.get(n,(0,0))
            try:
                size=path.stat().st_size
                if size<offset:offset,count=0,0
                with path.open('rb') as f:
                    f.seek(offset);chunk=f.read(4194304)
                offset+=len(chunk);count+=chunk.count(b'\n')
                self.cursors[n]=(offset,min(count,1000000))
            except OSError:pass
        return {'trial':self.trial,'phase':self.phase,'frozen_stages':frozen,'built_stages':built,
                'api_requests':api,'tool_receipts':min(1000000,sum(n for _,n in self.cursors.values()))}


def post(opener,url,body):
    data=json.dumps(body,separators=(',',':')).encode()
    request=Request(url,data=data,headers={'Content-Type':'application/json'},method='POST')
    with opener.open(request,timeout=4) as response:
        if response.status!=200:raise ValueError('progress not accepted')


def main():
    p=argparse.ArgumentParser();p.add_argument('--trial',choices=sorted(TRIALS),required=True)
    p.add_argument('--run-root',type=Path,required=True);p.add_argument('--url',required=True)
    p.add_argument('--interval',type=int,default=45);a=p.parse_args()
    if not 30<=a.interval<=60:p.error('interval must be 30 to 60 seconds')
    url=endpoint(a.url);scanner=Scanner(a.trial,a.run_root.resolve());opener=build_opener(NoRedirect(),ProxyHandler({}))
    while True:
        try:post(opener,url,scanner.scan())
        except (OSError,ValueError,TypeError,HTTPError,URLError):pass
        time.sleep(a.interval)

if __name__=='__main__':main()
