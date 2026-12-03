import unittest

from tasks.c13.workstation import stats
from tasks.protocol import C13_MATERIAL


class C13ReleaseTests(unittest.TestCase):
    def test_each_published_desk_has_its_fixed_fingerprint(self):
        self.assertEqual(C13_MATERIAL, "sqlglot-warehouse-25.34.1/1.1")
        expected = [
            "128d576a8d11efb61d6fcb729431c97bb632c4a460465b8404dcbfc498209311",
            "18208b2d805be859239b41b1f5e576da4dfe061121ac3f0608b8bcf8596ca242",
            "805f1cc1d0c4ee3b097f36a2c73a22fee882edda93a26905f5c3506f147dd027",
            "a3df848c73cf67bcacc5b7047456d602da3d4fd7844419a302fd4fd8943f4366",
            "8d85bf3cb074c905c0d6cb4bca49d3cf030ff2cd8fe5d7979323a30360c9f24d",
        ]
        self.assertEqual([stats(stage)["sha256"] for stage in range(1, 6)], expected)
