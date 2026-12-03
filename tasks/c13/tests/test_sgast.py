import struct
import unittest

from tasks.c13.host.sgast import EDGE, HEADER, MAGIC, NODE, inspect, inspect_report


class SGASTTests(unittest.TestCase):
    def setUp(self):
        self.blob = HEADER.pack(MAGIC,2,1,17,0,4,0,0,0) + NODE.pack(4,3,0,0,0,1) + NODE.pack(7,4,11,1,1,0) + EDGE.pack(12,5,1) + b"ansiVar#strxvalue"

    def test_layout_and_truncation(self):
        self.assertEqual(inspect(self.blob)["nodes"],2)
        for length in range(len(self.blob)):
            with self.assertRaises(ValueError):
                inspect(self.blob[:length])

    def test_bad_references(self):
        for offset in (12,16,20,28,32,36,40,60,HEADER.size+2*NODE.size+8):
            blob = bytearray(self.blob)
            struct.pack_into("<I",blob,offset,0xffffffff)
            with self.assertRaises(ValueError):
                inspect(blob)

    def test_report_intake_requires_the_published_select_structure(self):
        with self.assertRaisesRegex(ValueError, "report expression"):
            inspect(self.blob, warehouse_report=True)
        pool = b"ansiSelect#noneexpressionsfromwherewith"
        roles = ((15, 11), (26, 4), (30, 5), (35, 4))
        head = HEADER.pack(MAGIC, 5, 4, len(pool), 0, 4, 0, 0, 0)
        root = NODE.pack(4, 6, 0, 0, 0, 4)
        nodes = NODE.pack(10, 5, 0, 0, 4, 0) * 4
        edges = b"".join(EDGE.pack(off, length, idx) for idx, (off, length) in enumerate(roles, 1))
        report=head+root+nodes+edges+pool
        self.assertEqual(inspect_report(report,"report-01.sgast")["nodes"],5)
        with self.assertRaisesRegex(ValueError,"source dialect"):
            inspect_report(report,"report-02.sgast")
