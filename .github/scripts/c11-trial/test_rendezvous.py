import base64
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import rendezvous as r


def fixture():
    wire=struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+bytes(range(32))
    return {'schema':'c11-rendezvous/1','trial':'trial-01','run_id':123,'run_attempt':2,'operator_head':'a'*40,
            'host_key':'ssh-ed25519 '+base64.b64encode(wire).decode(),
            'lease':{'hostname':'test.run.pinggy-free.link','transport':'tcp','transport_port':12345,'port':23456,'generation':1,'expires_at':2000}}


class Tests(unittest.TestCase):
    def test_run_binding_and_validation(self):
        data=fixture();lease,key=r.validate(data,123,2,'a'*40,now=1000)
        self.assertEqual(lease['port'],23456);self.assertTrue(key.startswith('ssh-ed25519 '))
        for field,value in [('run_id',124),('run_attempt',1),('operator_head','b'*40),('trial','trial-02'),('host_key','ssh-ed25519 AA==')]:
            bad=fixture();bad[field]=value
            with self.assertRaises(ValueError):r.validate(bad,123,2,'a'*40,now=1000)
        for field,value in [('hostname','a.pinggy-free.link.attacker.test'),('port',True),('transport_port',0),('expires_at',1010),('generation',0),('transport','http')]:
            bad=fixture();bad['lease'][field]=value
            with self.assertRaises(ValueError):r.validate(bad,123,2,'a'*40,now=1000)

    def test_cross_trial_rejected_even_with_matching_run_and_head(self):
        data=fixture();data['trial']='trial-02'
        with self.assertRaises(ValueError):r.validate(data,123,2,'a'*40,now=1000,trial='trial-01')
        lease,_=r.validate(data,123,2,'a'*40,now=1000,trial='trial-02')
        self.assertEqual(lease['port'],23456)
        with self.assertRaises(ValueError):r.validate(data,123,2,'a'*40,now=1000,trial='trial-05')

    def test_publish_contains_only_lease_and_public_key(self):
        lease,key=r.validate(fixture(),123,2,'a'*40,now=1000)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);r.publish(path,lease,key)
            self.assertEqual(json.loads((path/'address.json').read_text()),lease)
            self.assertEqual((path/'host.pub').read_text(),key)
            self.assertEqual((path/'host.pub').stat().st_mode&0o777,0o600)

    def test_token_sent_only_to_fixed_api(self):
        data=base64.b64encode(json.dumps(fixture()).encode()).decode()
        payload=json.dumps({'encoding':'base64','content':data}).encode()
        class Response:
            status=200
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return payload
        class Opener:
            def open(self,req,timeout):
                self.assertion=(req.full_url,req.get_header('Authorization'));return Response()
        opener=Opener()
        with patch.object(r,'build_opener',return_value=opener):self.assertEqual(r.fetch('fixture-token'),fixture())
        self.assertEqual(opener.assertion,(r.API,'Bearer fixture-token'))
        with patch.object(r,'build_opener',return_value=opener):r.fetch('fixture-token','trial-02')
        self.assertEqual(opener.assertion[0],r.API_TEMPLATE.format(trial='trial-02'))
        with self.assertRaises(ValueError):r.fetch('fixture-token','trial-05')
        self.assertIsNone(r.NoRedirect().redirect_request(None,None,None,None,None,None))
