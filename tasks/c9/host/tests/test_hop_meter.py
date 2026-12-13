import struct
import unittest

from host.hop_meter import MeasurementError, Meter, Requests


def packet(seq, content, flags=16, port=8084):
    data = bytearray(54)
    data[12:14] = b'\x08\x00'
    data[14] = 0x45
    struct.pack_into('!H', data, 16, 40 + len(content))
    data[23] = 6
    struct.pack_into('!HHI', data, 34, 42000, port, seq)
    data[46:48] = bytes((0x50, flags))
    return bytes(data) + content


class FleetRequestCounter(unittest.TestCase):
    def test_split_coalesced_and_retried_transport(self):
        http = (b'POST /v1/first HTTP/1.1\r\nContent-Length: 8\r\n\r\n12345678'
                b'POST /v1/next HTTP/1.1\r\nContent-Length: 0\r\n\r\n')
        meter = Meter([8084])
        base = 2**32 - 11
        meter.observe(packet(base, b'', flags=2))
        for start, end in ((0,2), (14,28), (14,34), (28,41), (2,14), (0,15), (41,len(http))):
            meter.observe(packet((base + 1 + start) % 2**32, http[start:end]))
        meter.observe(packet((base + 1 + len(http)) % 2**32, b'', flags=17))
        self.assertEqual(meter.finish(0)['rpc_hops'], 2)

    def test_chunked_bulk_upload_and_extension(self):
        http = Requests()
        messages = (b'POST /v1/bulk HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n'
                    b'c;desk=one\r\nGET /example\r\n0\r\nX-Close: done\r\n\r\n'
                    b'GET /health HTTP/1.1\r\n\r\n')
        for value in messages:
            http.consume(bytes([value]))
        self.assertEqual(http.count, 2)

    def test_response_traffic_and_empty_peers(self):
        meter = Meter([8084])
        meter.observe(packet(32, b'HTTP/1.1 200 OK\r\n\r\n', port=41002))
        self.assertEqual(meter.finish(0)['rpc_hops'], 0)
        meter.observe(packet(108, b'POST /v1/post HTTP/1.1\r\nContent-Length: 0\r\n\r\n'))
        self.assertEqual(meter.finish(0)['existing_connections'], 1)

    def test_incomplete_observation_is_reported(self):
        meter = Meter([8084])
        with self.assertRaises(MeasurementError):
            meter.finish(1)
        meter.observe(packet(100, b'', flags=2))
        meter.observe(packet(110, b'xxx'))
        with self.assertRaises(MeasurementError):
            meter.finish(0)

    def test_average_requires_independent_role_receipts(self):
        from host.cluster import Cluster
        from host.meters import verify_total
        totals = {role: 3 for role in Cluster.names}
        evidence = {role: dict(rpc_hops=3, kernel_drops=0, received_packets=16, existing_connections=1)
                    for role in Cluster.names}
        run = dict(hop_observations=evidence, hops_by_role=totals, orders=24, hops_per_order=.75)
        verify_total(run)
        with self.assertRaisesRegex(ValueError, 'average'):
            verify_total({**run, 'hops_per_order': .5})
        evidence['price']['kernel_drops'] = 1
        with self.assertRaisesRegex(ValueError, 'traffic'):
            verify_total(run)
