import unittest
import sympy
from tasks.c12.host.efficiency_worker import workload, witness


class DenseDag(unittest.TestCase):
    def test_partial_last_tile_and_boundary_cells(self):
        c={"group":"C3","side":19,"indices":[[0,0],[15,18],[16,2],[18,18]]}
        axes,tiles=workload(sympy,c,"python",None)
        self.assertEqual([tile.shape for tile in tiles],[(16,19),(3,19)])
        self.assertEqual(witness(sympy,c,(axes,tiles)),[19,19,True,True,True,True])
