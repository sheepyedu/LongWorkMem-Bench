#pragma once
#include "matrix.hpp"
namespace algebra {
Polynomial gcd(Polynomial a,Polynomial b);
Polynomial monic(Polynomial p);
Polynomial quotient(const Polynomial &p,const Polynomial &q);
mpq_class content(const Polynomial &p);
}
