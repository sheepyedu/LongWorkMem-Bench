"""Single-use loopback SSH byte relay authenticated by a controller Ed25519 key.

The SSH protocol remains end-to-end between the runner's local SSH client and
the controller's SSH server. This program never handles model traffic itself.
"""
import argparse
import asyncio
import base64
import json
import secrets
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_ssh_public_key
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

DOMAIN=b'cpu-dev-arm-rendezvous-v1\0'
PATH='/benchmark-ssh'


class Rendezvous:
    def __init__(self, key, session, *, deadline=15, pair_timeout=60):
        if not isinstance(key, Ed25519PublicKey):raise ValueError('controller key must be Ed25519')
        if not session or '\0' in session or len(session.encode())>256:raise ValueError('invalid session')
        self.key=key;self.session=session;self.deadline=deadline;self.pair_timeout=pair_timeout
        self.claimed=False;self.paired=asyncio.get_running_loop().create_future()
        self.done=asyncio.Event()

    async def local(self,reader,writer):
        if self.paired.done():
            writer.close();await writer.wait_closed();return
        self.paired.set_result((reader,writer))

    async def ws(self,ws):
        if ws.request.path!=PATH or self.claimed:
            await ws.close(1008,'unavailable');return
        nonce=secrets.token_bytes(32)
        await ws.send(json.dumps({'version':1,'session':self.session,'nonce':base64.b64encode(nonce).decode()}))
        try:
            raw=await asyncio.wait_for(ws.recv(),self.deadline)
            msg=json.loads(raw)
            if set(msg)!={'signature'} or not isinstance(msg['signature'],str):raise ValueError('invalid proof')
            signature=base64.b64decode(msg['signature'],validate=True)
            self.key.verify(signature,DOMAIN+self.session.encode()+b'\0'+nonce)
        except (ValueError,TypeError,InvalidSignature,TimeoutError,ConnectionClosed):
            await ws.close(1008,'authentication failed');return
        if self.claimed:
            await ws.close(1008,'unavailable');return
        self.claimed=True
        await ws.send(json.dumps({'ok':True}))
        try:
            reader,writer=await asyncio.wait_for(self.paired,self.pair_timeout)
            async def upload():
                while data:=await reader.read(65536):await ws.send(data)
            async def download():
                async for data in ws:
                    if not isinstance(data,bytes):raise ValueError('binary frames required')
                    writer.write(data);await writer.drain()
            tasks={asyncio.create_task(upload()),asyncio.create_task(download())}
            try:
                finished,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in finished:task.result()
            finally:
                for task in tasks:task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
                writer.close();await writer.wait_closed()
        finally:self.done.set()


async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--controller-public-key',required=True,type=Path)
    parser.add_argument('--session',required=True,help='unique run and job identifier')
    parser.add_argument('--timeout',type=int,default=300)
    args=parser.parse_args()
    if not 1<=args.timeout<=21000:raise ValueError('invalid timeout')
    key=load_ssh_public_key(args.controller_public_key.read_bytes())
    relay=Rendezvous(key,args.session)
    async with await asyncio.start_server(relay.local,'127.0.0.1',0) as ssh_listener:
        async with serve(relay.ws,'127.0.0.1',0,compression=None,max_size=2**20,open_timeout=10) as ws_listener:
            print(json.dumps({'ssh_port':ssh_listener.sockets[0].getsockname()[1],
                              'ws_port':ws_listener.sockets[0].getsockname()[1],
                              'ws_path':PATH}),flush=True)
            try:await asyncio.wait_for(relay.done.wait(),args.timeout)
            finally:
                if relay.paired.done() and not relay.paired.cancelled():
                    writer=relay.paired.result()[1];writer.close();await writer.wait_closed()


if __name__=='__main__':asyncio.run(main())
