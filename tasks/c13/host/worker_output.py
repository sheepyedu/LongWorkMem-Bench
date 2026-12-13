"""Keep candidate diagnostics off the host worker's result stream."""
import os


def protocol_stdout():
    stream = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    return stream
