"""Cumulative input + output admission for a pilot, independent of task scoring."""

import hashlib
import io
import json
from threading import Lock


class BufferedReply(io.BytesIO):
    def __init__(self, source, body):
        super().__init__(body)
        self.headers = source.headers
        self.status = source.status


class CappedTransport:
    def __init__(self, transport, gateway, maximum):
        if type(maximum) is not int or maximum <= 0:
            raise ValueError("positive pilot token budget required")
        self.transport = transport
        self.gateway = gateway
        self.maximum = maximum
        self.committed = 0
        self.unknown = 0
        self.lock = Lock()
        self.last = None

    @staticmethod
    def layout(payload):
        def encoded(x):
            return json.dumps(x, sort_keys=True, ensure_ascii=False).encode()

        framing = encoded(
            {k: v for k, v in payload.items() if k not in ("messages", "max_tokens")}
        )
        parts = [encoded(v) for v in payload.get("messages", [])]
        return framing, [(hashlib.sha256(v).digest(), len(v)) for v in parts]

    def remember(self, payload, input_count):
        framing, parts = self.layout(payload)
        self.last = (framing, parts, input_count)

    def reserve(self, payload, wire_bytes):
        # Reuse only an exact prefix of structured messages under identical model,
        # tool schemas and other framing. Charge the entire previous input again,
        # twice the UTF-8 suffix bytes, a framing allowance, and all requested output.
        allowance = 65536 + payload.get("max_tokens", 0)
        bound = 2 * wire_bytes + allowance
        if self.last is not None:
            framing, parts = self.layout(payload)
            old, prior, count = self.last
            if framing == old:
                same = 0
                for a, b in zip(parts, prior):
                    if a[0] != b[0]:
                        break
                    same += 1
                if same:
                    bound = min(
                        bound,
                        count + 2 * sum(n + 32 for _, n in parts[same:]) + allowance,
                    )
        return bound

    def open(self, req, timeout):
        # Reserve conservatively for framing, UTF-8 byte fallback and the entire
        # requested completion. A failed request of unknown cost keeps its reservation.
        payload = json.loads(req.data)
        with self.lock:
            reserve = self.reserve(payload, len(req.data))
            if self.gateway.budget_exhausted or self.committed + reserve > self.maximum:
                self.gateway.budget_exhausted = True
                raise ValueError(
                    "pilot cumulative token budget reached before forwarding"
                )
            self.committed += reserve
        try:
            with self.transport.open(req, timeout=timeout) as response:
                body = response.read()
                usage = json.loads(body)["usage"]
                input_count = usage["prompt_tokens"]
                output_count = usage["completion_tokens"]
                if any(
                    type(n) is not int or n < 0 for n in (input_count, output_count)
                ):
                    raise ValueError("missing upstream billing counts")
                actual = input_count + output_count
                result = BufferedReply(response, body)
        except Exception:
            with self.lock:
                self.unknown += 1
            raise
        with self.lock:
            self.remember(payload, input_count)
            self.committed += actual - reserve
            if actual > reserve:
                self.gateway.budget_exhausted = True
                raise ValueError(
                    "provider exceeded conservative per-request reservation"
                )
        return result
