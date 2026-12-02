"""Bounded framing shared by the two trusted socket endpoints."""

import struct

from .protocol import ContractError, canonical, decode

LIMIT = 28*1024*1024


def read_frame(reader):
    header = reader.read(4)
    if len(header)!=4:
        raise ContractError("missing frame header")
    size, = struct.unpack("!I",header)
    if not 0<size<=LIMIT:
        raise ContractError("invalid frame length")
    data = reader.read(size)
    if len(data)!=size:
        raise ContractError("incomplete request")
    return decode(data)


def write_frame(stream, obj):
    raw = canonical(obj)
    if len(raw)>LIMIT:
        raise ValueError("unexpected response size")
    stream.write(struct.pack("!I",len(raw))+raw)
    stream.flush()
