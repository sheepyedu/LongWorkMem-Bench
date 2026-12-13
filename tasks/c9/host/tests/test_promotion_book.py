import importlib
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

from host import oracle, protocol, promotion_book


class PromotionPopulation(TestCase):
    def population(self,n,live,batch):
        aliases={"protocol":protocol,"oracle":oracle,"promotion_book":promotion_book}
        with patch.dict(sys.modules,aliases):
            driver=importlib.import_module("host.load_worker").Driver(batch,17217)
            driver.book=promotion_book.PromotionBook(n,live,driver.seed)
            rows={}
            for start,stop in [(0,live),(live,n)]:
                for left,right,now in driver.book.windows(start,stop,batch):
                    for i in range(left,right):
                        row=driver.order(i,driver.book.clock(i))
                        self.assertLessEqual(row["ingress_ts"],now)
                        rows[row["x_req_dedup_id"]]=row
        self.assertEqual(len(rows),n)
        return rows

    def test_returns_reference_actual_last_month_cash_under_same_terms(self):
        for n,live in [(2,1),(31,1),(105,61),(2048,1024)]:
            with self.subTest(n=n,live=live):
                a=self.population(n,live,24)
                b=self.population(n,live,11)
                summary=promotion_book.reconcile(a)
                self.assertEqual(summary,promotion_book.reconcile(b))
                promotion_book.verify_composition({"orders":n,"promotion_book":summary})
                if n>=20:
                    self.assertTrue(any(row["ingress_ts"]<172800 for row in a.values()))
                if n>=5:
                    credit=next(row for row in a.values() if row["action"]=="reverse")
                    credit["gross_minor"]=10**8
                    with self.assertRaisesRegex(ValueError,"partial return"):
                        promotion_book.reconcile(a)

    def test_unrelated_aggregate_or_previous_workload_cannot_certify(self):
        with self.assertRaisesRegex(ValueError,"promotion"):
            promotion_book.verify_composition({"orders":100000})
