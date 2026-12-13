from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.reference_source import HERE


class NativeAlgebra(unittest.TestCase):
    def test_exact_division_and_immutable_matrix(self):
        code = r"""
#include "matrix.hpp"
int main() {
    using namespace algebra;
    auto x=Polynomial::symbol("x"), y=Polynomial::symbol("y");
    auto factor=x+y, quotient=x-y;
    auto [q,r]=divrem(factor*quotient+x,factor);
    if ((q*factor+r).terms!=(factor*quotient+x).terms) return 1;
    Matrix m(2,2); m.at(0,0)=Fraction(x); m.at(1,1)=Fraction(x);
    m.at(0,1)=Fraction(1); m.at(1,0)=Fraction(2);
    auto product=m.product(m.inverse());
    if (!product.at(1,0).zero() || product.at(0,0).top.number()!=1) return 2;
    if (m.determinant().top.terms!=(x*x-Polynomial::constant(2)).terms) return 3;
    Matrix singular(1,1);
    try { singular.inverse(); } catch (const std::domain_error &) {return 0;}
    return 4;
}
"""
        with TemporaryDirectory() as tmp:
            exe=Path(tmp)/"check"
            subprocess.run(["c++","-std=c++20","-I",HERE/"sparse/include","-I",HERE/"reference/include",
                            HERE/"sparse/src/algebra.cpp",HERE/"reference/src/matrix.cpp",
                            "-x","c++","-","-lgmp","-o",exe],input=code,text=True,check=True)
            subprocess.run([exe],check=True)
