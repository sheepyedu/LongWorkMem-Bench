"""Cumulative input + output admission for a pilot, independent of task scoring."""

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

    def open(self, req, timeout):
        # Reserve conservatively for framing, UTF-8 byte fallback and the entire
        # requested completion. A failed request of unknown cost keeps its reservation.
        payload = json.loads(req.data)
        reserve = max(
            1_200_000, 2 * len(req.data) + 65536 + payload.get("max_tokens", 0)
        )
        with self.lock:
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
            self.committed += actual - reserve
            if actual > reserve:
                self.gateway.budget_exhausted = True
                raise ValueError(
                    "provider exceeded conservative per-request reservation"
                )
        return result
