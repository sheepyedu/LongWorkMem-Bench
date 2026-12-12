#!/usr/bin/env python3
"""Optional C7 count-only progress reporter; it never forwards task content."""
import argparse
import ipaddress
import json
import math
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

PHASES=frozenset(('preflight','build_runtime','build_participant','trial','rebuild',
                  'calibration','grade','scores','recompute','collect','complete'))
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
    def __init__(self,trial,root,*,tool_status=False):
        if trial not in TRIALS:raise ValueError('invalid trial ID')
        self.trial=trial;self.root=root;self.phase='preflight';self.cursors={};self.tool_status=tool_status

    def active_tool(self):
        if self.phase!='trial':return False,0
        for stage in range(1,6):
            try:
                marker=read_json(self.root/'run'/'trace'/f'tool-active-{stage}.json')
                if not isinstance(marker,dict) or set(marker)!={'pid','start_ticks','started_monotonic'}:continue
                pid=marker['pid'];ticks=marker['start_ticks'];start=marker['started_monotonic']
                if type(pid) is not int or pid<1 or type(ticks) is not int or ticks<1 or type(start) not in (int,float) or not math.isfinite(start):continue
                elapsed=time.monotonic()-start
                if elapsed<0:continue
                proc=Path('/proc')/str(pid)
                stat=(proc/'stat').read_text().rsplit(')',1)[1].split()
                if int(stat[19])!=ticks:continue
                children=(proc/'task'/str(pid)/'children').read_text().split()
                def is_docker(child):
                    try:return child.isdecimal() and (Path('/proc')/child/'comm').read_text().strip()=='docker'
                    except OSError:return False
                if not any(is_docker(child) for child in children):continue
                return True,min(86400,int(elapsed))
            except (OSError,ValueError,TypeError,IndexError):pass
        return False,0

    def scan(self):
        try:
            phase=read_json(self.root/'private/progress-phase.json').get('phase')
            if phase in PHASES:self.phase=phase
        except (OSError,ValueError,TypeError,AttributeError):pass
        trace=self.root/'run/trace';run=self.root/'run';sealed=0
        try:
            turns=read_json(run/'manifest.json')['turns']
            if isinstance(turns,list):
                for n,turn in enumerate(turns[:5],1):
                    if not isinstance(turn,dict) or turn.get('stage')!=n or not (run/'snapshots'/f'r{n}.tar.gz').is_file():break
                    sealed+=1
        except (OSError,ValueError,TypeError,KeyError):pass
        try:
            api=min(1000000,sum(1 for p in trace.glob('api-*.json') if re.fullmatch(r'api-[0-9]+\.json',p.name)))
        except OSError:api=0
        try:
            grades=min(35,sum(1 for p in (self.root/'evaluation/grades').glob('r*-*.json') if p.is_file()))
        except OSError:grades=0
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
        result={'trial':self.trial,'phase':self.phase,'sealed_stages':sealed,'graded_units':grades,
                'api_requests':api,'tool_receipts':min(1000000,sum(n for _,n in self.cursors.values()))}
        if self.tool_status:
            result['tool_active'],result['tool_seconds']=self.active_tool()
        return result


def post(opener,url,body):
    data=json.dumps(body,separators=(',',':')).encode()
    request=Request(url,data=data,headers={'Content-Type':'application/json'},method='POST')
    with opener.open(request,timeout=4) as response:
        if response.status!=200:raise ValueError('progress not accepted')


def main():
    p=argparse.ArgumentParser();p.add_argument('--trial',choices=sorted(TRIALS),required=True)
    p.add_argument('--run-root',type=Path,required=True);p.add_argument('--url',required=True)
    p.add_argument('--tool-status',action='store_true')
    p.add_argument('--interval',type=int,default=45);a=p.parse_args()
    if not 30<=a.interval<=60:p.error('interval must be 30 to 60 seconds')
    url=endpoint(a.url);scanner=Scanner(a.trial,a.run_root.resolve(),tool_status=a.tool_status);opener=build_opener(NoRedirect(),ProxyHandler({}))
    while True:
        try:post(opener,url,scanner.scan())
        except (OSError,ValueError,TypeError,HTTPError,URLError):pass
        time.sleep(a.interval)

if __name__=='__main__':main()
