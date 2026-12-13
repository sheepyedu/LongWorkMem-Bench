#pragma once

#include <gmpxx.h>
#include <map>
#include <string>
#include <vector>

namespace sparse {
using Powers = std::map<std::string, unsigned>;
using Terms = std::map<Powers, mpq_class>;

class Polynomial {
public:
    Terms terms;
    static Polynomial constant(mpq_class value);
    static Polynomial symbol(const std::string &name);
    bool scalar() const;
    mpq_class number() const;
    std::string variable() const;
    std::string display() const;
    void accumulate(const Powers &powers, const mpq_class &value);
    Polynomial coefficient(const std::string &name, unsigned exponent) const;
    Polynomial derivative(const std::string &name, unsigned order) const;
    Polynomial substitute(const std::string &name, const Polynomial &value) const;
};

Polynomial operator+(Polynomial a, const Polynomial &b);
Polynomial operator-(Polynomial a, const Polynomial &b);
Polynomial operator*(const Polynomial &a, const Polynomial &b);
Polynomial divide(Polynomial a, const Polynomial &b);
Polynomial power(Polynomial base, long exponent);
}

extern "C" unsigned int symcore_abi_version();
