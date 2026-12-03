"""Negotiate an optional closing-file operation without retrying an ambiguous business failure."""
from .peer import post, PeerResponseError


def post_group(service,bulk,single,rows):
    try:
        return post(service,bulk,rows)
    except PeerResponseError as exc:
        if not exc.operation_unavailable():raise
    return [post(service,single,row) for row in rows]
