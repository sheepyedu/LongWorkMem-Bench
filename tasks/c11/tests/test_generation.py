import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from tasks.c11.author.fleet import effective, issue, registry
from tasks.c11.author.instances import generate, relaxation, revised_shift


class Generation(unittest.TestCase):
    def test_reproducibility_and_revision(self):
        m=generate(11,"B",60,1500)
        self.assertEqual(m,generate(11,"B",60,1500))
        ids=[i for i,w in enumerate(m.windows) if w[3]<300]
        rev=revised_shift(m,13,ids[:2],300,20)
        self.assertEqual(len(rev.jobs),1520)
        self.assertEqual(rev.windows[:len(m.windows)],m.windows)
        self.assertEqual(set(rev.locked),set(ids[:2]))
        self.assertTrue(set(ids[2:]).issubset(rev.cancelled))
        self.assertLessEqual(relaxation(rev),sum(j[0] for j in rev.jobs))

    def test_notices_follow_mapping(self):
        m=generate(8,"C",60,100)
        fleet=list(m.fleet)
        for k in [4,5,8,26]:
            sat=list(fleet[k]);sat[2]=1000;sat[10]=12;fleet[k]=tuple(sat)
        m=replace(m,fleet=tuple(fleet));reg=list(registry())
        self.assertEqual(effective(m,1).fleet[4][2],3600)
        self.assertEqual(effective(m,2).fleet[8][10],12)
        self.assertEqual(effective(m,3).fleet[8][10],95)
        self.assertEqual(effective(m,3).fleet[26][10],110)
        reg[4],reg[5]=reg[5],reg[4]
        self.assertEqual(effective(m,3,reg).fleet[5][2],3600)
        self.assertEqual(effective(m,3,reg).fleet[4][2],1000)
        with tempfile.TemporaryDirectory() as tmp:
            for stage in range(1,6):issue(tmp,stage)
            self.assertEqual(len(list((Path(tmp)/"archive").iterdir())),92)
            self.assertEqual(len([p for p in Path(tmp).rglob("*") if p.is_file()]),216)
