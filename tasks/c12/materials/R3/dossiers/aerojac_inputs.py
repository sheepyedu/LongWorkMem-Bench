"""Construct the twenty customer Jacobians using the active symbolic namespace."""


import ctypes
import errno
import hashlib
import os
import struct
from pathlib import Path
from tempfile import TemporaryDirectory


def archive_names():
    return tuple(f"flight-{flight:02d}.scbin" for flight in range(1, 21))


def jacobian(api, flight):
    """Differentiate coupled polynomial residuals of the customer's sensor array."""
    if flight not in range(1, 21):
        raise ValueError("Flight numbers run from 1 to 20")
    channels = 16 + flight
    states = [api.Symbol(f"q{i}", real=True) for i in range(channels)]
    rows = []
    for sensor in range(channels):
        pressure = sum((api.Rational((sensor + k + flight) % 7 + 1, k + 1) *
                        states[(sensor + k) % channels] for k in range(5)), api.Integer(0))
        neighbor = states[(sensor + flight) % channels]
        residual = pressure ** 3 + pressure * neighbor + flight * neighbor ** 2
        rows.append([residual.diff(variable) for variable in states])
    return api.Matrix(rows)


def check_envelope(data):
    if len(data) < 32:
        raise ValueError("A flight archive needs a complete 32-byte header")
    magic, nodes, edges, text, reserved = struct.unpack_from("<16s4I", data)
    pool = 32 + nodes * 24 + edges * 4
    if magic != b"SYMCORE_BIN_V1\x00\x00" or not nodes or reserved or len(data) != pool + text:
        raise ValueError("Flight archive section lengths disagree with the R3 interchange specification")
    reached = set()
    for i in range(nodes):
        head, length, payload, size, first, count = struct.unpack_from("<6I", data, 32 + 24*i)
        if not length or head+length > text or payload+size > text or first+count > edges:
            raise ValueError("Flight node refers outside its section")
        for offset, width in ((head,length), (payload,size)):
            data[pool+offset:pool+offset+width].decode("utf-8")
        for edge in range(first,first+count):
            child, = struct.unpack_from("<I",data,32+24*nodes+4*edge)
            if child >= i:
                raise ValueError("Flight archive has a forward or cyclic edge")
            reached.add(child)
    if len(reached) != nodes - 1:
        raise ValueError("Flight archive contains unreachable nodes")


def freeze(api, directory):
    directory = Path(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".flight-", dir=directory.parent) as tmp:
        batch = Path(tmp) / "batch"
        batch.mkdir()
        lines = []
        for flight, name in enumerate(archive_names(), 1):
            path = batch / name
            api.dump_scbin(jacobian(api, flight), str(path))
            with path.open("rb") as stream:
                blob = stream.read()
                check_envelope(blob)
                digest = hashlib.sha256(blob).hexdigest()
            lines.append(f"{digest}  {name}\n")
        manifest = "".join(lines).encode("ascii")
        (batch / "SHA256SUMS").write_bytes(manifest)
        try:
            batch.rename(directory)
        except OSError as exc:
            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                raise
            # Exchange the two complete sibling directories in one Linux operation.
            # The previous batch then belongs to the temporary directory.
            rename = ctypes.CDLL(None, use_errno=True).renameat2
            if rename(-100, os.fsencode(batch), -100, os.fsencode(directory), 2):
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error))
        return {"ok": True, "archives": len(lines),
                "manifest_sha256": hashlib.sha256(manifest).hexdigest()}
