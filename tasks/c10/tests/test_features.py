import unittest
from collections import Counter
from tasks.c10.author.team.features import catalogue, compile_endpoint, expected, samples


class ProductTrain(unittest.TestCase):
    def test_all_endpoints_have_independent_executable_examples(self):
        specs=catalogue()
        self.assertEqual(Counter(s['stage'] for s in specs),{'2':22,'3':28,'4':31,'5':19})
        self.assertEqual(len({s['key'] for s in specs}),100)
        for spec in specs:
            code=compile(compile_endpoint(spec),spec['key'],'exec')
            ns={};exec(code,ns)
            for batch in ([],samples(17),samples(3300),samples(47000)):
                with self.subTest(key=spec['key']):
                    self.assertEqual(ns['project'](batch),expected(spec,batch))
