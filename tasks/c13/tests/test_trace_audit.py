import gzip
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tasks.c13.host import native_rollout
from tasks.c13.host.provider_relay import MODEL, ROUTES, Relay
from tasks.c13.host.terminal_trace import messages
from tasks.c13.host.trace_audit import responses


class StreamAuditTests(unittest.TestCase):
    def test_relay_checks_the_configured_reasoning_effort(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with Relay(root/"provider.sock",root/"requests",fixture=lambda *args: None,effort="xhigh") as relay:
                request={"model":MODEL,"reasoning":{"effort":"xhigh"}}
                relay.check(request,ROUTES[0])
                with self.assertRaisesRegex(ValueError,"Unexpected reasoning effort"):
                    relay.check({**request,"reasoning":{"effort":"high"}},ROUTES[0])
                with self.assertRaisesRegex(ValueError,"Unexpected reasoning effort"):
                    relay.check({**request,"reasoning":None},ROUTES[0])

    def test_websocket_payload_lengths_and_offsets(self):
        header=b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
        wire=bytearray(header)
        records=[]
        for size in (125,126,127,128,65535,65536):
            value="x"*(size-2)
            payload=json.dumps(value).encode()
            if size<=125:
                length=bytes([size])
            elif size<=65535:
                length=b"\x7e"+struct.pack(">H",size)
            else:
                length=b"\x7f"+struct.pack(">Q",size)
            wire.extend(b"\x81"+length+payload)
            records.append((len(wire),value))
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"wire.gz"
            path.write_bytes(gzip.compress(wire))
            self.assertEqual(list(messages(path,offsets=True)),records)

    def test_private_role_seals_survive_an_audit_failure(self):
        with TemporaryDirectory() as tmp:
            role=Path(tmp)/"role"
            role.mkdir()
            (role/"fixture").write_bytes(b"sealed")
            out=Path(tmp)/"run"
            args=SimpleNamespace(output=out,agent=role,hybrid=role,sidecar=role,verifier=role)
            with patch.object(native_rollout,"_run_session",side_effect=ValueError("audit failure")):
                with self.assertRaisesRegex(ValueError,"audit failure"):
                    native_rollout.run(args)
            before=json.loads((out/"role-seals-before.json").read_bytes())
            seals=json.loads((out/"role-seals.json").read_bytes())
            self.assertEqual(set(before),{"agent","hybrid","sidecar","verifier"})
            self.assertEqual(seals,{"before":before,"after":before})

    def test_complete_and_interrupted_sse(self):
        complete=b'data: {"type":\r\ndata: "response.created"}\r\n\r\n'
        fragment=b'data: {"type":"respo'
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"response.raw.gz"
            path.write_bytes(gzip.compress(complete+fragment))
            with self.assertRaises(json.JSONDecodeError):
                responses(path)
            blob,events=responses(path,interrupted=True)
            self.assertEqual(blob,complete+fragment)
            self.assertEqual([x["type"] for x in events],["response.created","wire.incomplete_event"])
            self.assertEqual(events[1]["captured_bytes"],len(fragment))
            path.write_bytes(gzip.compress(fragment+b"\n\n"+complete))
            with self.assertRaises(json.JSONDecodeError):
                responses(path,interrupted=True)
