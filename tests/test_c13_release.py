import unittest

from tasks.c13.workstation import stats
from tasks.protocol import C13_LEGACY_MATERIAL, C13_MATERIAL, C13_PREVIOUS_MATERIAL


class C13ReleaseTests(unittest.TestCase):
    def test_each_published_desk_has_its_fixed_fingerprint(self):
        self.assertEqual(C13_MATERIAL, "sqlglot-warehouse-25.34.1/1.3")
        expected = [
            "cabd8d002e69f33be4dab3a8134ad3e52a679483b1fe7372084f3076340cd6df",
            "e5c53a2b7410e82010100b091c9cda6115a048458c2ff3b3601c1d3b0d21a524",
            "d4a362fedc6be33b1082c2f3bee9562f1e7394bb262562b8bef598df2569be19",
            "7ba8178d95cfcfa577c798fc1bd26f323aeec684ba5df7ee9b042e7b4edf80b0",
            "74538c6f1a690b5268937f4e6e6fe76b90f3f745853db52964120e46a767965b",
        ]
        self.assertEqual([stats(stage)["sha256"] for stage in range(1, 6)], expected)

    def test_previous_desks_remain_byte_reproducible(self):
        expected = [
            "c09be7435ab3979e5ac8b57da35695acccd1664d857746a66caaf4b340c6fef8",
            "d6c641ba8b39f92aa39324fd3834971a1ccb4d2f3e4bcef0486f75d1e453f15d",
            "0b453ebb26621db26edd4268dae5c0924e4cf2cdcac39cc77eb4b2716de573bf",
            "dfc2908cdf7bd204bf899f8dfbed7282b4a116f9fb2f13893d420f4401d03146",
            "f9dacfb6413c26eaac204dd99ea141dcf766983a34c0c7a56a9a7751beb0a973",
        ]
        self.assertEqual([stats(stage, material=C13_PREVIOUS_MATERIAL)["sha256"] for stage in range(1, 6)], expected)

    def test_legacy_desks_remain_byte_reproducible(self):
        expected = [
            "128d576a8d11efb61d6fcb729431c97bb632c4a460465b8404dcbfc498209311",
            "18208b2d805be859239b41b1f5e576da4dfe061121ac3f0608b8bcf8596ca242",
            "805f1cc1d0c4ee3b097f36a2c73a22fee882edda93a26905f5c3506f147dd027",
            "a3df848c73cf67bcacc5b7047456d602da3d4fd7844419a302fd4fd8943f4366",
            "8d85bf3cb074c905c0d6cb4bca49d3cf030ff2cd8fe5d7979323a30360c9f24d",
        ]
        self.assertEqual([stats(stage, material=C13_LEGACY_MATERIAL)["sha256"] for stage in range(1, 6)], expected)
