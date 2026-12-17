#!/usr/bin/env python3
"""Pin SSH forwarding leases and switch only new loopback TCP connections."""
import argparse
import asyncio
import contextlib
from dataclasses import dataclass
import json
from pathlib import Path
import re
import socket
import os
import subprocess
import time

HOST=re.compile(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*\.pinggy(?:-free)?\.link\Z')
INITIAL_CANDIDATE_TIMEOUT=18
DISCOVERY_TIMEOUT=15


def parse_lease(obj,target,*,now=None,standby=False,allow_expired=False):
    if not isinstance(obj,dict):raise ValueError('invalid lease')
    if not {'hostname','transport_port','port'}<=obj.keys():raise ValueError('incomplete lease')
    if standby and not {'generation','expires_at'}<=obj.keys():raise ValueError('incomplete standby lease')
    host=obj['hostname'];external=obj['transport_port'];port=obj['port'];generation=obj.get('generation',1);expiry=obj.get('expires_at')
    if not isinstance(host,str) or not HOST.fullmatch(host):raise ValueError('invalid relay hostname')
    if any(type(x) is not int or not 1024<x<65536 for x in (external,port)):raise ValueError('invalid port')
    if port!=target or type(generation) is not int or not 1<=generation<=2**31-1:raise ValueError('invalid target or generation')
    if expiry is not None:
        if type(expiry) is not int:raise ValueError('invalid expiry')
        if not allow_expired and expiry <= (int(time.time()) if now is None else now):raise ValueError('expired lease')
    return Lease(host,external,port,generation,expiry)


@dataclass(frozen=True)
class Lease:
    hostname:str
    transport_port:int
    port:int
    generation:int
    expires_at:int|None


@dataclass(eq=False)
class Channel:
    lease:Lease
    port:int
    process:object
    inflight:int=0
    retiring:bool=False


def advertised(rows,target,known,*,now=None):
    """Validate every member, then discard only nominally expired leases."""
    current=int(time.time()) if now is None else now
    seen={};valid=[]
    for row,standby in rows:
        lease=parse_lease(row,target,now=current,standby=standby,allow_expired=True)
        previous=seen.get(lease.generation)
        if previous is not None and previous!=lease:raise ValueError('conflicting advertised generation')
        previous=known.get(lease.generation)
        if previous is not None and previous!=lease:raise ValueError('conflicting known generation')
        seen[lease.generation]=lease
        if lease.expires_at is None or lease.expires_at>current:valid.append(lease)
    return valid


async def probe(port):
    async def request():
        reader,writer=await asyncio.open_connection('127.0.0.1',port)
        try:
            writer.write(b'GET /probe HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n');await writer.drain()
            head=await reader.readuntil(b'\r\n\r\n')
            if len(head)>16384:raise ValueError('probe header too large')
            lines=head.split(b'\r\n');parts=lines[0].split()
            if len(parts)<2 or parts[1]!=b'200':raise ValueError('probe failed')
            headers={}
            for line in lines[1:]:
                if not line:continue
                k,v=line.split(b':',1);key=k.strip().lower()
                if key in headers:raise ValueError('duplicate header')
                headers[key]=v.strip()
            if b'transfer-encoding' in headers:raise ValueError('unsupported probe framing')
            n=int(headers[b'content-length'])
            if not 0<n<=65536:raise ValueError('invalid probe length')
            data=json.loads(await reader.readexactly(n))
            if not isinstance(data,dict) or data.get('ready') is not True:raise ValueError('probe not ready')
            return data
        finally:
            writer.close()
            with contextlib.suppress(OSError):await writer.wait_closed()
    return await asyncio.wait_for(request(),10)


class Proxy:
    def __init__(self,key,known,alias,target,*,interval=15,discovery=None):
        self.key=key;self.known_hosts=known;self.alias=alias;self.target=target;self.interval=interval
        self.current=None;self.fallback=None;self.channels=set();self.connections=set();self.discovery=discovery
        self.highest_generation=0;self.known_leases={}

    async def connect(self,lease):
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));local=sock.getsockname()[1]
        proc=await asyncio.create_subprocess_exec('ssh','-C','-N','-F','/dev/null','-i',str(self.key),
            '-o','IdentityAgent=none','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
            '-o',f'UserKnownHostsFile={self.known_hosts}','-o','GlobalKnownHostsFile=/dev/null',
            '-o',f'HostKeyAlias={self.alias}','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes',
            '-o','ConnectTimeout=15','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=4',
            '-L',f'127.0.0.1:{local}:127.0.0.1:{lease.port}','-p',str(lease.transport_port),
            f'benchmark@{lease.hostname}',stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
        channel=Channel(lease,local,proc)
        try:
            deadline=asyncio.get_running_loop().time()+20
            while True:
                if proc.returncode is not None:raise OSError('ssh exited before probe')
                try:await probe(local);break
                except (OSError,ValueError,TimeoutError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):
                    if asyncio.get_running_loop().time()>=deadline:raise
                    await asyncio.sleep(.25)
            self.channels.add(channel);return channel
        except BaseException:
            if proc.returncode is None:proc.terminate();await proc.wait()
            raise

    async def retire(self,ch):
        if ch.retiring and ch.inflight==0:
            self.channels.discard(ch)
            if ch.process.returncode is None:ch.process.terminate();await ch.process.wait()

    async def switch(self,lease):
        if self.current and lease.generation<=self.current.lease.generation:return False
        prior=self.known_leases.get(lease.generation)
        if prior is not None and prior!=lease:raise ValueError('conflicting lease generation')
        if lease.generation<self.highest_generation and prior is None:raise ValueError('unknown older generation')
        if prior is None and len(self.known_leases)>=256:raise ValueError('lease history full')
        if len(self.channels)>=4:raise ValueError('too many active lease channels')
        candidate=await self.connect(lease)
        previous_fallback=self.fallback;old=self.current;self.current=candidate;self.fallback=old
        self.known_leases[lease.generation]=lease;self.highest_generation=max(self.highest_generation,lease.generation)
        if previous_fallback and previous_fallback is not old:
            previous_fallback.retiring=True;await self.retire(previous_fallback)
        if old:
            print(json.dumps({'lease_generation': lease.generation}), flush=True)
        return True

    async def warm_backup(self,lease):
        if self.current is None or lease.generation>=self.current.lease.generation:return False
        prior=self.known_leases.get(lease.generation)
        if prior is not None and prior!=lease:raise ValueError('conflicting lease generation')
        if prior is None and len(self.known_leases)>=256:raise ValueError('lease history full')
        if len(self.channels)>=4:raise ValueError('too many active lease channels')
        candidate=await self.connect(lease)
        old=self.fallback;self.fallback=candidate;self.known_leases[lease.generation]=lease
        if old and old is not self.current:old.retiring=True;await self.retire(old)
        return True

    async def promote_fallback(self):
        old=self.current;backup=self.fallback
        if backup is None or backup.process.returncode is not None:return False
        if backup.lease.expires_at is not None and backup.lease.expires_at<=int(time.time()):return False
        await probe(backup.port)
        self.current=backup;self.fallback=None
        if old and old is not backup:old.retiring=True;await self.retire(old)
        print(json.dumps({'lease_generation':backup.lease.generation,'fallback':True}),flush=True)
        return True

    async def client(self,reader,writer):
        task=asyncio.current_task();self.connections.add(task)
        ch=self.current
        if ch is None:
            writer.close();await writer.wait_closed();self.connections.discard(task);return
        ch.inflight+=1;upwriter=None
        try:
            upstream,upwriter=await asyncio.open_connection('127.0.0.1',ch.port)
            async def pipe(src,dst):
                while data:=await src.read(65536):dst.write(data);await dst.drain()
                if dst.can_write_eof():dst.write_eof()
            tasks={asyncio.create_task(pipe(reader,upwriter)),asyncio.create_task(pipe(upstream,writer))}
            try:
                await asyncio.gather(*tasks)
            finally:
                for t in tasks:t.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
        except (OSError,ConnectionError):pass
        finally:
            if upwriter:
                upwriter.close()
                with contextlib.suppress(OSError):await upwriter.wait_closed()
            writer.close()
            with contextlib.suppress(OSError):await writer.wait_closed()
            ch.inflight-=1;await self.retire(ch);self.connections.discard(task)

    async def monitor(self):
        while True:
            await asyncio.sleep(self.interval)
            ch=self.current
            if ch is None:continue
            try:
                data=await probe(ch.port);rows=[]
                standby=data.get('standby')
                if standby is not None:rows.append((standby,True))
                leases=data.get('leases',[])
                if not isinstance(leases,list) or len(leases)>4:raise ValueError('invalid lease list')
                rows.extend((x,True) for x in leases)
                candidates=advertised(rows,self.target,self.known_leases)
                for lease in sorted(candidates,key=lambda x:x.generation,reverse=True):
                    if lease.generation>ch.lease.generation:
                        await self.switch(lease);break
                if self.fallback is None:
                    for lease in sorted(candidates,key=lambda x:x.generation,reverse=True):
                        if lease.generation<self.current.lease.generation:
                            await self.warm_backup(lease);break
            except (OSError,ValueError,TimeoutError,KeyError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):
                try:
                    if await self.promote_fallback():continue
                except (OSError,ValueError,TimeoutError,KeyError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):pass
                if self.discovery is not None:
                    try:
                        lease=await self.discovery(ch.lease)
                        await self.switch(lease)
                    except (OSError,ValueError,TimeoutError,KeyError,subprocess.SubprocessError):pass

    async def close(self):
        for task in tuple(self.connections):task.cancel()
        await asyncio.gather(*self.connections,return_exceptions=True)
        for ch in tuple(self.channels):ch.retiring=True;await self.retire(ch)


async def bootstrap(proxy,address,discovery=None):
    """Try every advertised initial lease before relying on signed discovery."""
    rows=address.get('leases',[])
    if not isinstance(rows,list) or len(rows)>4:raise ValueError('invalid initial lease list')
    candidates={lease.generation:lease for lease in advertised([(address,False),*((row,True) for row in rows)],proxy.target,{})}
    ordered=sorted(candidates.values(),key=lambda x:x.generation,reverse=True)
    for index,lease in enumerate(ordered):
        try:
            await asyncio.wait_for(proxy.switch(lease),timeout=INITIAL_CANDIDATE_TIMEOUT)
            for backup in ordered[index+1:]:
                try:
                    if await asyncio.wait_for(proxy.warm_backup(backup),timeout=INITIAL_CANDIDATE_TIMEOUT):break
                except (OSError,ValueError,TimeoutError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):pass
            return
        except (OSError,ValueError,TimeoutError,asyncio.IncompleteReadError,asyncio.LimitOverrunError):pass
    if discovery is not None:
        try:
            lease=await asyncio.wait_for(discovery(None),timeout=DISCOVERY_TIMEOUT)
            await asyncio.wait_for(proxy.switch(lease),timeout=INITIAL_CANDIDATE_TIMEOUT)
            return
        except (OSError,ValueError,TimeoutError,KeyError,subprocess.SubprocessError):pass
    raise RuntimeError('no initial authenticated lease available')


async def main():
    p=argparse.ArgumentParser();p.add_argument('--address',type=Path,required=True)
    p.add_argument('--key',type=Path,required=True);p.add_argument('--known-hosts',type=Path,required=True)
    p.add_argument('--host-key-alias',default='ranklab-controller');p.add_argument('--listen-port',type=int,required=True)
    p.add_argument('--discover-trial');p.add_argument('--discover-run-id',type=int);p.add_argument('--discover-attempt',type=int)
    p.add_argument('--discover-head');p.add_argument('--discover-host-key',type=Path)
    args=p.parse_args()
    if not 1024<args.listen_port<65536 or not re.fullmatch(r'[a-zA-Z0-9._-]{1,100}',args.host_key_alias):raise ValueError('invalid listener or alias')
    address=json.loads(args.address.read_text());target=address['port']
    discovery_args=(args.discover_trial,args.discover_run_id,args.discover_attempt,args.discover_head,args.discover_host_key)
    if any(x is not None for x in discovery_args) and not all(x is not None for x in discovery_args):raise ValueError('incomplete signed discovery configuration')
    discovery=None
    if all(x is not None for x in discovery_args):
        from signed_discovery import fetch,pinned_key
        public_key=pinned_key(args.known_hosts,args.host_key_alias,args.discover_host_key)
        async def discovery(current):
            return await asyncio.to_thread(fetch,public_key,trial=args.discover_trial,run_id=args.discover_run_id,
                attempt=args.discover_attempt,head=args.discover_head,target=target,last_generation=proxy.highest_generation,
                token=os.environ.get('LWM_C7_DISCOVERY_GITHUB_TOKEN'))
    proxy=Proxy(args.key,args.known_hosts,args.host_key_alias,target,discovery=discovery)
    try:
        await bootstrap(proxy,address,discovery)
        async with await asyncio.start_server(proxy.client,'127.0.0.1',args.listen_port):
            print(json.dumps({'ready':True,'generation':proxy.current.lease.generation,'local_port':args.listen_port}),flush=True)
            await proxy.monitor()
    finally:await proxy.close()

if __name__=='__main__':asyncio.run(main())
