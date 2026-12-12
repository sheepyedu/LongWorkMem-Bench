"""Prepare, but never publish, a run-bound lease signed by the SSH host key."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from lease_proxy import parse_lease
from signed_discovery import NAMESPACE,TRIALS,canonical


def lease_from_address(address, *, target):
    """Build signed lease fields from the actual controller address."""
    if not isinstance(address, dict):
        raise ValueError("invalid controller address")
    names = ("hostname", "transport_port", "port", "generation", "expires_at")
    lease = {name: address.get(name) for name in names}
    parse_lease(lease, target, standby=True)
    return lease


def sign(host_private_key,payload,*,target):
    if not isinstance(payload,dict) or set(payload)!={'schema','trial','run_id','run_attempt','operator_head','lease'}:
        raise ValueError('invalid signed payload')
    if (payload['schema']!='c7-relay-lease/1' or payload['trial'] not in TRIALS
        or type(payload['run_id']) is not int or payload['run_id']<1
        or type(payload['run_attempt']) is not int or payload['run_attempt']<1
        or not isinstance(payload['operator_head'],str) or not re.fullmatch('[0-9a-f]{40}',payload['operator_head'])):
        raise ValueError('invalid run binding')
    parse_lease(payload['lease'],target,standby=True)
    with TemporaryDirectory(prefix='c7-lease-sign-') as tmp:
        message=Path(tmp)/'payload';message.write_bytes(canonical(payload))
        result=subprocess.run(['ssh-keygen','-Y','sign','-f',str(host_private_key),'-n',NAMESPACE,str(message)],
                              capture_output=True,timeout=5)
        if result.returncode:raise ValueError('lease signing failed')
        signature=(Path(tmp)/'payload.sig').read_text()
    return {'payload':payload,'signature':signature}
