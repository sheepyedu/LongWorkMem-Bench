"""Validate an out-of-band lease with the trial's already-pinned SSH host key."""
import json
import base64
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import HTTPRedirectHandler,Request,build_opener

from lease_proxy import parse_lease

NAMESPACE='c7-relay-lease-v1'
TRIALS=('trial-01','trial-02','trial-03','trial-04')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()


def pinned_key(known_hosts,alias,public_path):
    expected=public_path.read_text().strip().split()
    if len(expected)!=2 or expected[0]!='ssh-ed25519':raise ValueError('invalid discovery host key')
    matching=[]
    for line in known_hosts.read_text().splitlines():
        fields=line.split()
        if len(fields)>=3 and fields[0]==alias:matching.append(fields[1:3])
    if matching!=[expected]:raise ValueError('discovery key differs from pinned SSH identity')
    return ' '.join(expected)


def verify(envelope,public_key,*,trial,run_id,attempt,head,target,last_generation,now=None):
    if not isinstance(envelope,dict) or set(envelope)!={'payload','signature'}:raise ValueError('invalid signed envelope')
    data=envelope['payload'];signature=envelope['signature']
    if not isinstance(data,dict) or set(data)!={'schema','trial','run_id','run_attempt','operator_head','lease'}:raise ValueError('invalid signed payload')
    if (data['schema']!='c7-relay-lease/1' or data['trial']!=trial or trial not in TRIALS
        or type(run_id) is not int or type(data['run_id']) is not int or data['run_id']!=run_id
        or type(attempt) is not int or type(data['run_attempt']) is not int or data['run_attempt']!=attempt
        or not isinstance(head,str) or not re.fullmatch('[0-9a-f]{40}',head) or data['operator_head']!=head):raise ValueError('run binding mismatch')
    if not isinstance(signature,str) or not signature.startswith('-----BEGIN SSH SIGNATURE-----\n') or len(signature)>8192:raise ValueError('invalid signature')
    key=public_key.strip().split()
    if len(key)!=2 or key[0]!='ssh-ed25519':raise ValueError('invalid pinned host key')
    with TemporaryDirectory(prefix='c7-lease-signature-') as tmp:
        folder=Path(tmp);allowed=folder/'allowed';sig=folder/'signature'
        allowed.write_text('controller '+' '.join(key)+'\n');sig.write_text(signature)
        result=subprocess.run(['ssh-keygen','-Y','verify','-f',str(allowed),'-I','controller',
                               '-n',NAMESPACE,'-s',str(sig)],input=canonical(data),capture_output=True,timeout=5)
        if result.returncode:raise ValueError('signature verification failed')
    lease=parse_lease(data['lease'],target,now=now,standby=True)
    if lease.generation<=last_generation:raise ValueError('stale lease generation')
    return lease


def fetch(public_key,*,trial,run_id,attempt,head,target,last_generation,token=None):
    if trial not in TRIALS:raise ValueError('invalid trial')
    url=f'https://api.github.com/repos/sheepyedu/LongWorkMem-Bench/contents/c7/{trial}.json?ref=coord%2Fc7-{trial}'
    headers={'Accept':'application/vnd.github+json','User-Agent':'c7-signed-lease','X-GitHub-Api-Version':'2022-11-28'}
    if token:headers['Authorization']='Bearer '+token
    with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=12) as response:
        raw=response.read(65537)
    if len(raw)>65536:raise ValueError('oversized response')
    data=json.loads(raw)
    if data.get('encoding')!='base64' or not isinstance(data.get('content'),str):raise ValueError('invalid response')
    content=base64.b64decode(''.join(data['content'].split()),validate=True)
    if len(content)>16384:raise ValueError('oversized signed metadata')
    return verify(json.loads(content),public_key,trial=trial,run_id=run_id,attempt=attempt,head=head,
                  target=target,last_generation=last_generation)
