from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from tasks.c10.author.reference.settlement.book import Book
from tasks.c10.author.reference.settlement.money import split, units


def sale(ref,**kw):
    return dict(op="post",tenant="A",merchant="M",reference=ref,at=63,kind="sale",amount="193.33335",
                currency="EUR",shares={"one":1,"two":2},intake="batch",**kw)


class BookTest(unittest.TestCase):
    def test_no_tail_loss_across_refund(self):
        for n in (-89,-1,0,1,89):
            parts=split(n,{"c":3,"b":3,"a":3})
            self.assertEqual(sum(parts.values()),n)
            self.assertEqual(parts["a"],-split(-n,{"c":3,"b":3,"a":3})["a"])
        self.assertEqual(units("193.33335"),1933334)

    def test_pricing_boundary_waiver_and_historical_read(self):
        b=Book(":memory:");self.addCleanup(b.close)
        for t,rate in [(0,300),(60,150)]:
            b.dispatch(dict(op="set_tariff",tenant="A",currency="EUR",**{"from":t},bps=rate))
        r=sale("a");r["at"]=59
        before=b.dispatch(r)
        b.dispatch(dict(op="set_waiver",tenant="A",merchant="M",**{"from":60,"until":65}))
        self.assertGreater(before["commission"],0)
        self.assertEqual(b.dispatch(sale("b"))["commission"],0)
        r=sale("c");r["at"]=65
        self.assertGreater(b.dispatch(r)["commission"],0)
        self.assertEqual(b.dispatch(sale("a")),before)
        self.assertEqual(len(b.dispatch(dict(op="audit",tenant="A"))),3)
        self.assertEqual(b.dispatch(sale("zero",commission_bps=0))["commission"],0)

    def test_negative_monthly_totals_and_callback_order(self):
        b=Book(":memory:");self.addCleanup(b.close)
        b.dispatch(sale("d",extensions={"next_version":None}))
        r=sale("r");r.update(kind="refund",at=93000)
        b.dispatch(r)
        report=b.dispatch(dict(op="report",tenant="A",**{"from":0,"until":100000}))
        self.assertEqual(report,[{"currency":"EUR","gross":0,"commission":0,"entries":2}])
        cb=b.dispatch(dict(op="callback",tenant="A",merchant="M",after=0))
        self.assertEqual([x["payload"]["reference"] for x in cb],["d","r"])
        self.assertIn("next_version",cb[0]["payload"]["extensions"])

    def test_pool_concurrency_and_persistent_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"events.sqlite"
            b=Book(path);self.addCleanup(b.close)
            b.dispatch(dict(op="set_limit",tenant="A",pool="P",available=7))
            def worker(i):
                w=Book(path)
                try:return w.dispatch(dict(op="allocate",tenant="A",pool="P",operation=str(i),amount_units=1))["accepted"]
                finally:w.close()
            with ThreadPoolExecutor(12) as pool:results=list(pool.map(worker,range(64)))
            self.assertEqual(sum(results),7)
            self.assertTrue(worker(results.index(True)))
            self.assertEqual(b.dispatch(dict(op="balance",tenant="A",pool="P")),0)
