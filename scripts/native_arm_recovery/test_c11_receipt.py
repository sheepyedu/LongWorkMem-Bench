import unittest

from arm64_http import valid_result


class C11ReceiptTests(unittest.TestCase):
    def test_c11_receipt_preserves_its_author_limits_and_seals(self):
        receipt = {
            "trial": "trial-03",
            "status": "complete",
            "stage_code": "complete",
            "total": 22.6372,
            "sealed_stages": 5,
            "certificate_sha256": "0" * 64,
            "score_sha256": "a" * 64,
            "context_assertion": {"window": 272000, "percent": 90, "output": 8192, "verified_invocations": 5},
        }

        self.assertTrue(valid_result(receipt, "trial-03", "C11"))
        self.assertFalse(valid_result(receipt, "trial-02", "C11"))
        self.assertFalse(valid_result({**receipt, "sealed_stages": 4}, "trial-03", "C11"))
        self.assertFalse(valid_result({**receipt, "score_sha256": "n/a"}, "trial-03", "C11"))
        self.assertFalse(valid_result(receipt, "trial-03", "C9"))
        context = {**receipt["context_assertion"], "output": 16384}
        self.assertFalse(valid_result({**receipt, "context_assertion": context}, "trial-03", "C11"))


if __name__ == "__main__":
    unittest.main()
