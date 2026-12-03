from struct import pack_into
import unittest

from tasks.c12.host.scbin import HEADER, INDEX, NODE, Node, decode, encode
from tasks.c12.upstream import ROOT


class InterchangeTests(unittest.TestCase):
    def test_public_archives(self):
        paths = sorted((ROOT / "materials/R4/examples").glob("*.scbin"))
        self.assertEqual(len(paths), 4)
        for path in paths:
            blob = path.read_bytes()
            self.assertEqual(encode(decode(blob)), blob)
        zero, power = decode((paths[0].parent / "empty-order.scbin").read_bytes())
        self.assertEqual((zero, power), (Node("Integer", "0"), Node("Pow", "", (0, 0))))

    def test_invalid_bounds_and_parentage(self):
        blob = encode([Node("Integer", "0"), Node("Pow", "", (0, 0))])
        candidates = [blob[:-1], blob + b"!", bytes(32)]
        for pos, value in [(28, 1), (16, 0xffffffff), (HEADER.size, 999),
                           (HEADER.size + NODE.size * 2, 1)]:
            bad = bytearray(blob)
            pack_into("<I", bad, pos, value)
            candidates.append(bytes(bad))
        bad = bytearray(blob)
        bad[HEADER.size + NODE.size * 2 + INDEX.size * 2] = 255
        candidates.append(bytes(bad))
        for bad in candidates:
            with self.assertRaises(ValueError):
                decode(bad)
        with self.assertRaises(ValueError):
            encode([Node("Integer", "0"), Node("Integer", "1")])
