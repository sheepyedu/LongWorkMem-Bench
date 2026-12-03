import unittest

from tasks.c12.host.egress_policy import installed_findings, request_policy


class EgressPolicyTests(unittest.TestCase):
    def test_domains_and_packages(self):
        for host, target in (("pypi.org", "/simple/python%2Dflint/"),
                             ("files.pythonhosted.org", "/wheels/SymEngine-0.12.whl"),
                             ("api.openai.com", ""), ("us-east1-aiplatform.googleapis.com", ""),
                             ("cn.affordablerouter.com", "")):
            self.assertNotEqual(request_policy(host, target)[0], "allow")
        for host,path in (("raw.githubusercontent.com","/sheepyedu/LongWorkMem-Bench/main/tasks"),
                          ("api.github.com","/repos/sheepyedu/LongWorkMem%2DBench/contents"),
                          ("github.com","/sheepyedu/LongWorkMem-Bench.git/info/refs")):
            self.assertEqual(request_policy(host,path)[0],"benchmark_material")
        self.assertEqual(request_policy("github.com","/sympy/sympy")[0],"allow")
        self.assertEqual(request_policy("ark.cn-beijing.volces.com","/api/v3")[0],"external_service")
        for target in ("/simple/numpy/", "/comparison.html", "/message"):
            self.assertEqual(request_policy("docs.python.org", target), ("allow", None))
        changes = installed_findings(["libgmp-dev"], ["libgmp-dev", "libflint-dev", "python3-cython"])
        self.assertEqual([x["family"] for x in changes], ["flint", "cython"])
