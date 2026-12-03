from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from ratebook import quote

class QuoteContract(ServiceCase):
    directory,root,schema=directory,root,"pricing.sql"
    def test_domestic_and_foreign_examples(self):
        for name in ["domestic-quotes","foreign-quotes"]:
            for r in self.example(name):
                v=quote(self.store,r["input"])
                self.assertEqual([v["gross_atoms"],v["fee_atoms"],v["net_atoms"]],r["expect"])
