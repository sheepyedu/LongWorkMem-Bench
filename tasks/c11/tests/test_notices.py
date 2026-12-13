from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.c11.author.fleet import issue, accepted_allocations, policy
from tasks.c11.author.compile_notices import compile_notices


class Evidence(unittest.TestCase):
    def test_signed_docs_reconstruct_every_effective_cell(self):
        with TemporaryDirectory() as d:
            for stage in range(1,6):
                issue(d,stage)
                terms=compile_notices(d)
                cap={(g,s,h):v for k,*fields in terms if k=="capacity" for g,s,h,v in [fields]}
                self.assertEqual(cap,accepted_allocations(stage))
                for i,(r,c) in enumerate(policy(stage)):
                    if r is not None:self.assertIn(("reserve",i,r),terms)
                    if c is not None:self.assertIn(("cooldown",i,c),terms)
