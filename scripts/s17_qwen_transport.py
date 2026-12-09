"""Host-only transport for an admitted S17 Claude seat using a shared Qwen gate."""

from contextlib import contextmanager
from types import SimpleNamespace
from urllib.error import HTTPError

from tasks.s17 import acceptance, gateway, native


MODEL = "qwen38-flash-next-fp8"


@contextmanager
def qwen_transport(shared_upstream, gate_base_url):
    """Bind one standalone S17 worker process to its shared Chat Completions gate."""
    original_gateway = native.Gateway
    original_live_endpoints = native.ENDPOINTS
    original_gateway_endpoints = gateway.ENDPOINTS
    original_wire = gateway.wire
    endpoints = {
        **original_gateway_endpoints,
        "claude": (gate_base_url, MODEL, "LWM_QWEN_GATEWAY_TOKEN"),
    }

    def wire(value):
        # This is the frozen Handler's translated request, before its archive and hash.
        if (
            isinstance(value, dict)
            and value.get("model") == MODEL
            and "messages" in value
            and value.get("thinking") == {"type": "disabled"}
        ):
            value = dict(value)
            del value["thinking"]
            value.update(
                enable_thinking=False,
                chat_template_kwargs={"enable_thinking": False},
            )
        return original_wire(value)

    class SharedQwenGateway(original_gateway):
        @contextmanager
        def upstream(self, suffix, body):
            if self.family != "claude" or suffix != "/chat/completions":
                raise gateway.WireError("The S17 Qwen transport accepts only Claude Chat Completions.")
            try:
                response = shared_upstream(body)
            except HTTPError as exc:
                response = exc
            with response:
                yield SimpleNamespace(
                    status=response.status,
                    getheader=response.headers.get,
                    read=response.read,
                )

    native.ENDPOINTS = gateway.ENDPOINTS = endpoints
    native.Gateway = SharedQwenGateway
    gateway.wire = wire
    try:
        yield
    finally:
        gateway.wire = original_wire
        native.Gateway = original_gateway
        gateway.ENDPOINTS = original_gateway_endpoints
        native.ENDPOINTS = original_live_endpoints


def run(output, binary, vault, admission, *, shared_upstream, gate_base_url, key, resume=False):
    """Verify the existing official receipt before launching one Qwen-backed native Claude seat."""
    frozen = acceptance.verify(admission, "claude", binary, vault, None)
    with qwen_transport(shared_upstream, gate_base_url):
        return native.run(
            "claude", output, binary, vault, key=key, resume=resume, admission=frozen
        )
