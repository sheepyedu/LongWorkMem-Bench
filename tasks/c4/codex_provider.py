"""Expose only the native arcade tool to the provider."""

from tasks import codex_provider as gateway


def restrict_request(request, spec):
    return gateway.restrict_request(request, {**spec, "name": "arcade_shell"})


def restricted_endpoint(url, trace, model, *, inspect_body=None):
    from .run import TOOLS

    return gateway.restricted_endpoint(
        url, trace, model, [{**TOOLS[0], "name": "arcade_shell"}], inspect_body=inspect_body
    )
