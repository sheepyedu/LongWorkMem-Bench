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
        pool=b"ansiSelect#listFromWhereWith#noneexpressionsfromwherewiththis"
        def span(text):
            return (pool.index(text),len(text)) if text else (0,0)
        kinds=(b"#list",b"From",b"Where",b"With")
        roles=(b"expressions",b"from",b"where",b"with",b"",b"this",b"this",b"this")
        report=(HEADER.pack(MAGIC,9,8,len(pool),0,4,0,0,0)+NODE.pack(*span(b"Select"),0,0,0,4)
                +b"".join(NODE.pack(*span(kind),0,0,i,1) for i,kind in enumerate(kinds,4))
                +NODE.pack(*span(b"#none"),0,0,8,0)*4
                +b"".join(EDGE.pack(*span(role),i) for i,role in enumerate(roles,1))+pool)
        self.assertEqual(inspect_report(report,"report-01.sgast")["dialect"],"ansi")
        with self.assertRaisesRegex(ValueError,"source dialect"):
            inspect_report(report,"report-02.sgast")
        incomplete=bytearray(report)
        struct.pack_into("<2I",incomplete,HEADER.size+2*NODE.size,*span(b"Where"))
        with self.assertRaisesRegex(ValueError,"expression arguments"):
            inspect_report(incomplete,"report-01.sgast")

    def test_invalid_scalar_rejected(self):
        for kind in (b"#none",b"#bool"):
            pool=b"ansiVar"+kind+b"xvalue"
            blob=(HEADER.pack(MAGIC,2,1,len(pool),0,4,0,0,0)+NODE.pack(4,3,0,0,0,1)
                  +NODE.pack(7,len(kind),7+len(kind),1,1,0)+EDGE.pack(8+len(kind),5,1)+pool)
            with self.assertRaisesRegex(ValueError,"Invalid SGAST scalar"):
                inspect(blob)
