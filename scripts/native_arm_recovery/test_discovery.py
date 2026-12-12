import asyncio
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import types
import unittest
from unittest.mock import patch

import lease_proxy
import signed_discovery as d
import signed_publish

with patch.dict(sys.modules,{'asyncssh':types.ModuleType('asyncssh')}):
    import pinggy_lease


class BoundRelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_replacement_uses_pinned_port_and_advances_generation(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            key = types.SimpleNamespace(
                write_private_key=lambda _path: None,
                export_public_key=lambda: b"ssh-ed25519 example",
            )
            http = types.SimpleNamespace(server_port=35277, shutdown=lambda: None, server_close=lambda: None)

            async def closed():
                pass

            ssh = types.SimpleNamespace(get_port=lambda: 32500, close=lambda: None, wait_closed=closed)

            async def start_ssh(directory, port, host_key):
                self.assertEqual((directory, port, host_key), (root, 35277, key))
                return ssh

            async def open_lease(directory, ssh_port, launch, generation):
                self.assertEqual((directory, ssh_port, launch, generation), (root, 32500, 1, 3))
                (root / "stop").touch()
                return pinggy_lease.Lease(
                    types.SimpleNamespace(poll=lambda: 0), "relay.pinggy-free.link", 12345, int(time.time()), generation
                )

            args = types.SimpleNamespace(
                directory=root, model_port=18701, trial="trial-04", listen_port=35277, initial_generation=2,
                task="C7", transactional=True, await_slot=True, minimum_live_leases=2, rotate_after=2400
            )
            with patch.object(pinggy_lease.asyncssh, "generate_private_key", return_value=key, create=True), \
                 patch.object(pinggy_lease, "model_service", return_value=http) as service, \
                 patch.object(pinggy_lease, "start_ssh", start_ssh), \
                 patch.object(pinggy_lease, "open_lease", open_lease):
                await pinggy_lease.main(args)
            self.assertEqual(service.call_args.kwargs["listen_port"], 35277)
            published=json.loads((root / "address.json").read_text())
            self.assertEqual((published["port"], published["generation"]), (35277, 3))


class SignatureTests(unittest.TestCase):
    def test_worker_lease_uses_the_actual_bound_port(self):
        address = {"hostname": "relay.pinggy-free.link", "transport_port": 12345, "port": 38185,
                   "generation": 2, "expires_at": int(time.time()) + 300, "trial": "trial-04"}
        with self.assertRaises(ValueError):
            signed_publish.lease_from_address(address, target=35277)
        lease = signed_publish.lease_from_address({**address, "port": 35277}, target=35277)
        self.assertEqual(lease["port"], 35277)
        self.assertNotIn("trial", lease)

    def test_signed_identity_tamper_and_replay(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);key=root/'id'
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],check=True,capture_output=True)
            public=' '.join((root/'id.pub').read_text().split()[:2])
            pubfile=root/'pin.pub';pubfile.write_text(public+'\n')
            known=root/'known';known.write_text('ranklab-controller '+public+'\n')
            self.assertEqual(d.pinned_key(known,'ranklab-controller',pubfile),public)
            known.write_text('other '+public+'\n')
            with self.assertRaises(ValueError):d.pinned_key(known,'ranklab-controller',pubfile)
            payload={'schema':'c7-relay-lease/1','trial':'trial-01','run_id':123,'run_attempt':1,'operator_head':'a'*40,
                     'lease':{'hostname':'example.run.pinggy-free.link','transport_port':12345,'port':23456,
                              'generation':2,'expires_at':int(time.time())+60}}
            envelope=signed_publish.sign(key,payload,target=23456)
            kwargs=dict(trial='trial-01',run_id=123,attempt=1,head='a'*40,target=23456,last_generation=1)
            self.assertEqual(d.verify(envelope,public,**kwargs).generation,2)
            with self.assertRaises(ValueError):d.verify(envelope,public,**(kwargs|{'last_generation':2}))
            with self.assertRaises(ValueError):d.verify(envelope,public,**(kwargs|{'run_id':124}))
            changed=json.loads(json.dumps(envelope));changed['payload']['lease']['transport_port']=12346
            with self.assertRaises(ValueError):d.verify(changed,public,**kwargs)


class MonitorTests(unittest.IsolatedAsyncioTestCase):
    async def test_stale_member_does_not_block_valid_new_generation(self):
        now=int(time.time())
        old={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':now-1}
        current={'hostname':'two.pinggy.link','transport_port':12346,'port':23456,'generation':2,'expires_at':now+60}
        fresh={'hostname':'three.pinggy.link','transport_port':12347,'port':23456,'generation':3,'expires_at':now+60}
        class Process:
            def __init__(self):self.returncode=None
            def terminate(self):self.returncode=0
            async def wait(self):return 0
        proxy=lease_proxy.Proxy(Path('/key'),Path('/known'),'pinned',23456,interval=.01)
        async def connect(lease):
            ch=lease_proxy.Channel(lease,34560+lease.generation,Process());proxy.channels.add(ch);return ch
        async def check(_):return {'ready':True,'standby':fresh,'leases':[fresh,current,old]}
        proxy.connect=connect
        try:
            await proxy.switch(lease_proxy.parse_lease(current,23456))
            with patch.object(lease_proxy,'probe',check):
                task=asyncio.create_task(proxy.monitor())
                try:
                    for _ in range(100):
                        if proxy.current.lease.generation==3:break
                        await asyncio.sleep(.01)
                    self.assertEqual(proxy.current.lease.generation,3)
                finally:task.cancel();await asyncio.gather(task,return_exceptions=True)
        finally:await proxy.close()

    def test_stale_member_still_requires_valid_target_and_no_collision(self):
        now=int(time.time())
        old={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':now-1}
        fresh={'hostname':'three.pinggy.link','transport_port':12347,'port':23456,'generation':3,'expires_at':now+60}
        self.assertEqual([x.generation for x in lease_proxy.advertised([(old,True),(fresh,True)],23456,{},now=now)],[3])
        with self.assertRaises(ValueError):
            lease_proxy.advertised([(old|{'port':23457},True),(fresh,True)],23456,{},now=now)
        with self.assertRaises(ValueError):
            lease_proxy.advertised([(old|{'generation':3},True),(fresh,True)],23456,{},now=now)

    def test_controller_excludes_expired_but_does_not_stop_draining(self):
        class Process:
            def terminate(self):raise AssertionError('must not stop draining process')
        now=5000
        stale=pinggy_lease.Lease(Process(),'one.pinggy.link',12345,now-pinggy_lease.LEASE_SECONDS,1)
        fresh=pinggy_lease.Lease(Process(),'two.pinggy.link',12346,now-1,2)
        addresses=pinggy_lease.advertised_addresses([stale,fresh],23456,now=now)
        self.assertEqual([x['generation'] for x in addresses],[2])

    async def test_bootstrap_and_warm_use_eighteen_second_caps(self):
        expiry=int(time.time())+60
        old={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':expiry}
        new={'hostname':'two.pinggy.link','transport_port':12346,'port':23456,'generation':2,'expires_at':expiry}
        class Proxy:
            target=23456
            async def switch(self,lease):return True
            async def warm_backup(self,lease):return True
        actual_wait_for=asyncio.wait_for;timeouts=[]
        async def record(awaitable,timeout):
            timeouts.append(timeout)
            return await actual_wait_for(awaitable,timeout)
        with patch.object(lease_proxy.asyncio,'wait_for',record):
            await lease_proxy.bootstrap(Proxy(),new|{'leases':[new,old]})
        self.assertEqual(timeouts,[18,18])

    async def test_openssh_command_uses_pinned_known_hosts_path(self):
        class Process:
            def __init__(self):self.returncode=None
            def terminate(self):self.returncode=0
            async def wait(self):return 0
        captured=[]
        async def spawn(*args,**kwargs):captured.extend(args);return Process()
        async def ready(_):return {'ready':True}
        proxy=lease_proxy.Proxy(Path('/tmp/test-runner-key'),Path('/tmp/exact-known-hosts'),'pinned',23456)
        lease=lease_proxy.Lease('one.pinggy.link',12345,23456,1,int(time.time())+60)
        try:
            with patch.object(lease_proxy.asyncio,'create_subprocess_exec',spawn),patch.object(lease_proxy,'probe',ready):
                await proxy.switch(lease)
            self.assertIn('UserKnownHostsFile=/tmp/exact-known-hosts',captured)
            self.assertIn('StrictHostKeyChecking=yes',captured)
            self.assertIn('HostKeyAlias=pinned',captured)
        finally:await proxy.close()

    async def test_bootstrap_warms_older_after_newest_succeeds(self):
        expiry=int(time.time())+60
        old={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':expiry}
        new={'hostname':'two.pinggy.link','transport_port':12346,'port':23456,'generation':2,'expires_at':expiry}
        class Process:
            def __init__(self):self.returncode=None
            def terminate(self):self.returncode=0
            async def wait(self):return 0
        proxy=lease_proxy.Proxy(Path('/key'),Path('/known'),'pinned',23456)
        seen=[]
        async def connect(lease):
            seen.append(lease.generation);channel=lease_proxy.Channel(lease,34560+lease.generation,Process());proxy.channels.add(channel);return channel
        proxy.connect=connect
        try:
            await lease_proxy.bootstrap(proxy,new|{'leases':[new,old]})
            self.assertEqual(seen,[2,1]);self.assertEqual(proxy.current.lease.generation,2)
            self.assertEqual(proxy.fallback.lease.generation,1);self.assertIsNone(proxy.fallback.process.returncode)
        finally:await proxy.close()

    async def test_bootstrap_tries_older_when_newest_is_dead(self):
        expiry=int(time.time())+60
        old={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':expiry}
        new={'hostname':'two.pinggy.link','transport_port':12346,'port':23456,'generation':2,'expires_at':expiry}
        class Proxy:
            target=23456
            def __init__(self):self.attempts=[]
            async def switch(self,lease):
                self.attempts.append(lease.generation)
                if lease.generation==2:raise OSError('newest lease dead')
                return True
        proxy=Proxy();await lease_proxy.bootstrap(proxy,new|{'leases':[new,old]})
        self.assertEqual(proxy.attempts,[2,1])

    async def test_bootstrap_uses_signed_discovery_if_both_fail(self):
        expiry=int(time.time())+60
        row={'hostname':'one.pinggy.link','transport_port':12345,'port':23456,'generation':1,'expires_at':expiry}
        replacement=lease_proxy.Lease('three.pinggy.link',12347,23456,3,expiry)
        class Proxy:
            target=23456
            def __init__(self):self.attempts=[]
            async def switch(self,lease):
                self.attempts.append(lease.generation)
                if lease.generation==1:raise OSError('lease dead')
                return True
        async def discovery(_):return replacement
        proxy=Proxy();await lease_proxy.bootstrap(proxy,row,discovery)
        self.assertEqual(proxy.attempts,[1,3])

    async def test_validated_old_channel_remains_warm_and_recovers(self):
        class Process:
            def __init__(self):self.returncode=None
            def terminate(self):self.returncode=0
            async def wait(self):return 0
        one=lease_proxy.Lease('one.pinggy.link',12345,23456,1,int(time.time())+60)
        two=lease_proxy.Lease('two.pinggy.link',12346,23456,2,int(time.time())+60)
        proxy=lease_proxy.Proxy(Path('/key'),Path('/known'),'pinned',23456,interval=.01)
        async def connect(lease):
            channel=lease_proxy.Channel(lease,34560+lease.generation,Process());proxy.channels.add(channel);return channel
        async def check(port):
            if port==34562:raise OSError('new lease departed')
            return {'ready':True}
        proxy.connect=connect
        await proxy.switch(one);original=proxy.current
        await proxy.switch(two);departed=proxy.current
        self.assertIs(proxy.fallback,original);self.assertIsNone(original.process.returncode)
        with patch.object(lease_proxy,'probe',check):
            task=asyncio.create_task(proxy.monitor())
            try:
                for _ in range(100):
                    if proxy.current.lease.generation==1:break
                    await asyncio.sleep(.01)
                self.assertIs(proxy.current,original);self.assertEqual(departed.process.returncode,0)
                self.assertEqual(proxy.highest_generation,2)
                conflict=lease_proxy.Lease('other.pinggy.link',12346,23456,2,two.expires_at)
                with self.assertRaises(ValueError):await proxy.switch(conflict)
            finally:task.cancel();await asyncio.gather(task,return_exceptions=True);await proxy.close()

    async def test_dead_current_uses_verified_discovery(self):
        class Process:
            returncode=None
            def terminate(self):self.returncode=0
            async def wait(self):return 0
        one=lease_proxy.Lease('one.pinggy.link',12345,23456,1,int(time.time())+60)
        two=lease_proxy.Lease('two.pinggy.link',12346,23456,2,int(time.time())+60)
        asked=[]
        async def discovery(current):asked.append(current.generation);return two
        proxy=lease_proxy.Proxy(Path('/key'),Path('/known'),'pinned',23456,interval=.01,discovery=discovery)
        async def fake_connect(lease):
            channel=lease_proxy.Channel(lease,34567,Process());proxy.channels.add(channel);return channel
        async def failed_probe(_):raise OSError('synthetic dead lease')
        proxy.connect=fake_connect
        await proxy.switch(one)
        with patch.object(lease_proxy,'probe',failed_probe):
            task=asyncio.create_task(proxy.monitor())
            try:
                for _ in range(100):
                    if proxy.current.lease.generation==2:break
                    await asyncio.sleep(.01)
                self.assertEqual(proxy.current.lease.generation,2);self.assertEqual(asked,[1])
            finally:task.cancel();await asyncio.gather(task,return_exceptions=True);await proxy.close()
