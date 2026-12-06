"""Read individually checksummed members from the large public ZIP archives."""

import io
import re
from time import sleep
from urllib.request import Request, ProxyHandler, build_opener


class RemoteZipBytes(io.RawIOBase):
    def __init__(self, url, size, *, block=512 * 1024):
        self.url = url
        self.size = size
        self.block = block
        self.offset = 0
        self.cache = {}
        self.client = build_opener(ProxyHandler({}))

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, offset, whence=0):
        starts = {0: 0, 1: self.offset, 2: self.size}
        position = starts[whence] + offset
        if position < 0:
            raise OSError("Invalid archive offset")
        self.offset = position
        return position

    def download(self, start, end):
        request = Request(self.url, headers={"Range": f"bytes={start}-{end - 1}",
                                             "User-Agent": "ThermalTwin research capture"})
        for attempt in range(4):
            try:
                with self.client.open(request, timeout=30) as response:
                    content_range = response.headers.get("Content-Range", "")
                    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                    if response.status != 206 or not match or tuple(map(int, match.groups())) != (start, end - 1, self.size):
                        raise OSError("Public repository returned a different range")
                    raw = response.read(end - start + 1)
                    if len(raw) != end - start:
                        raise OSError("Truncated public archive block")
                    return raw
            except OSError:
                if attempt == 3:
                    raise
                sleep(attempt + 1)
        raise AssertionError("Unreachable")

    def read(self, length=-1):
        stop = self.size if length < 0 else min(self.size, self.offset + length)
        result = bytearray()
        while self.offset < stop:
            head = (self.offset // self.block) * self.block
            stop_block = min(head + self.block, self.size)
            if head not in self.cache:
                self.cache[head] = self.download(head, stop_block)
                if len(self.cache) > 24:
                    del self.cache[next(iter(self.cache))]
            raw = self.cache[head]
            boundary = min(stop, stop_block)
            result.extend(raw[self.offset - head:boundary - head])
            self.offset = boundary
        return bytes(result)
