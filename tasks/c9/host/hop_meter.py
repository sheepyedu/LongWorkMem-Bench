"""Count complete HTTP request headers on the local clearing service links."""
import json
import signal
import socket
import struct


class MeasurementError(ValueError):
    pass


class Requests:
    """Follow HTTP/1 message lengths. Discard body bytes as they arrive."""
    def __init__(self):
        self.buffer = bytearray()
        self.mode = 'headers'
        self.left = 0
        self.count = 0

    def line(self, marker, limit=65536):
        end = self.buffer.find(marker)
        if end < 0:
            if len(self.buffer) > limit:
                raise MeasurementError('HTTP framing exceeds observer header limit')
            return None
        if end > limit:
            raise MeasurementError('HTTP framing exceeds observer header limit')
        raw = bytes(self.buffer[:end])
        del self.buffer[:end + len(marker)]
        return raw

    def headers(self, data):
        lines = data.split(b'\r\n')
        request = lines.pop(0).split(b' ')
        if len(request) != 3 or not request[0].isalpha() or request[2] not in (b'HTTP/1.0', b'HTTP/1.1'):
            raise MeasurementError('unrecognized service request framing')
        lengths = set()
        encodings = []
        for row in lines:
            name, sep, value = row.partition(b':')
            if not sep:
                raise MeasurementError('malformed service request header')
            if name.lower() == b'content-length':
                for size in value.split(b','):
                    size = size.strip()
                    if not size.isdigit():
                        raise MeasurementError('unrecognized HTTP message length')
                    lengths.add(int(size))
            elif name.lower() == b'transfer-encoding':
                encodings.extend(item.strip().lower() for item in value.split(b','))
        if len(lengths) > 1 or (lengths and encodings):
            raise MeasurementError('ambiguous service request framing')
        if encodings:
            if encodings[-1] != b'chunked':
                raise MeasurementError('unknown service transfer encoding')
            self.mode = 'chunk-size'
        else:
            self.left = next(iter(lengths), 0)
            self.mode = 'body' if self.left else 'headers'
        self.count += 1

    def consume(self, data):
        self.buffer.extend(data)
        while self.buffer:
            if self.mode == 'headers':
                header = self.line(b'\r\n\r\n')
                if header is None:
                    return
                self.headers(header)
            elif self.mode in ('body', 'chunk-body'):
                take = min(len(self.buffer), self.left)
                del self.buffer[:take]
                self.left -= take
                if self.left == 0:
                    self.mode = 'chunk-end' if self.mode == 'chunk-body' else 'headers'
            elif self.mode == 'chunk-size':
                line = self.line(b'\r\n', 8192)
                if line is None:
                    return
                size = line.partition(b';')[0].strip()
                if not size or any(c not in b'0123456789abcdefABCDEF' for c in size):
                    raise MeasurementError('invalid chunk size')
                self.left = int(size, 16)
                self.mode = 'chunk-body' if self.left else 'trailers'
            else:
                line = self.line(b'\r\n')
                if line is None:
                    return
                if self.mode == 'chunk-end':
                    if line:
                        raise MeasurementError('missing end of chunk')
                    self.mode = 'chunk-size'
                elif not line:
                    self.mode = 'headers'
                elif b':' not in line:
                    raise MeasurementError('invalid HTTP trailer')


class Connection:
    def __init__(self, start):
        self.start = start
        self.next = start
        self.pending = {}
        self.buffered = 0
        self.http = Requests()

    def accept(self, seq, body):
        delta = ((seq - self.next + 2**31) % 2**32) - 2**31
        at = self.next + delta
        if at + len(body) <= self.next:
            return
        if at > self.next:
            previous = self.pending.get(at, b'')
            if len(previous) < len(body):
                self.pending[at] = body
                self.buffered += len(body) - len(previous)
            if self.buffered > 2**20:
                raise MeasurementError('service capture is missing a TCP range')
            return
        self.http.consume(body[self.next - at:])
        self.next = at + len(body)
        while self.pending:
            pos = min(self.pending)
            if pos > self.next:
                break
            saved = self.pending.pop(pos)
            self.buffered -= len(saved)
            if pos + len(saved) > self.next:
                self.http.consume(saved[self.next-pos:])
                self.next = pos + len(saved)


class Meter:
    def __init__(self, ports):
        self.ports = set(ports)
        self.flows = {}
        self.count = 0
        self.started_midstream = 0

    def observe(self, frame):
        if len(frame) < 54 or frame[12:14] != b'\x08\x00' or frame[23] != 6:
            return
        offset = 14 + (frame[14] & 15) * 4
        if len(frame) < offset + 20:
            return
        sport, dport, seq = struct.unpack_from('!HHI', frame, offset)
        if dport not in self.ports:
            return
        ip_len = int.from_bytes(frame[16:18], 'big')
        data_start = offset + (frame[offset + 12] >> 4) * 4
        end = 14 + ip_len if ip_len else len(frame)
        if data_start > end or end > len(frame):
            raise MeasurementError('truncated service packet')
        body = frame[data_start:end]
        flags = frame[offset + 13]
        key = (frame[26:34], sport, dport)
        stream = self.flows.get(key)
        if flags & 2:
            seq = (seq + 1) % 2**32
            if stream is None or stream.start != seq:
                if stream is not None and stream.pending:
                    raise MeasurementError('service connection reused before a missing range arrived')
                stream = self.flows[key] = Connection(seq)
        if body:
            if stream is None:
                # An idle keep-alive socket may predate the observation window.
                stream = self.flows[key] = Connection(seq)
                self.started_midstream += 1
            previous = stream.http.count
            stream.accept(seq, body)
            self.count += stream.http.count - previous
        if flags & 5 and stream is not None:
            if stream.pending:
                raise MeasurementError('service connection closed with a capture gap')
            self.flows.pop(key, None)

    def finish(self, drops):
        if drops or any(stream.pending for stream in self.flows.values()):
            raise MeasurementError('incomplete service packet capture')
        return {'rpc_hops': self.count, 'kernel_drops': drops,
                'existing_connections': self.started_midstream}


def capture(ports):
    running = True
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    meter = Meter(ports)
    with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        sock.settimeout(.2)
        print('ready', flush=True)
        while running:
            try:
                data, address = sock.recvfrom(262144)
            except TimeoutError:
                continue
            if address[2] == socket.PACKET_OUTGOING:
                meter.observe(data)
        # Linux packet(7) PACKET_STATISTICS: received frames and dropped frames.
        packets, drops = struct.unpack('=II', sock.getsockopt(263, 6, 8))
    result = meter.finish(drops)
    print(json.dumps({**result, 'received_packets': packets}), flush=True)


if __name__ == '__main__':
    import sys
    capture([int(value) for value in sys.argv[1:]])
