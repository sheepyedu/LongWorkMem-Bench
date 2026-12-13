#include "algebra.hpp"
#include <limits>
#include <stdexcept>

namespace sparse {
Polynomial Polynomial::constant(mpq_class value) {
    Polynomial result;
    value.canonicalize();
    if (value != 0) result.terms.emplace(Powers{}, std::move(value));
    return result;
}

Polynomial Polynomial::symbol(const std::string &name) {
    Polynomial result;
    result.terms[{{name,1}}] = 1;
    return result;
}

bool Polynomial::scalar() const {
    return terms.empty() || (terms.size()==1 && terms.begin()->first.empty());
}

mpq_class Polynomial::number() const {
    if (!scalar()) throw std::domain_error("a scalar was required");
    return terms.empty() ? mpq_class(0) : terms.begin()->second;
}

std::string Polynomial::variable() const {
    if (terms.size()==1 && terms.begin()->second==1) {
        const auto &indices = terms.begin()->first;
        if (indices.size()==1 && indices.begin()->second==1) return indices.begin()->first;
    }
    throw std::domain_error("a single generator was required");
}

std::string Polynomial::display() const {
    if (terms.empty()) return "0";
    std::string out;
    for (const auto &[indices, coeff] : terms) {
        if (!out.empty()) out += " + ";
        out += coeff.get_str();
        for (const auto &[name, exponent] : indices) {
            out += "*" + name;
            if (exponent!=1) out += "^" + std::to_string(exponent);
        }
    }
    return out;
}

void Polynomial::accumulate(const Powers &powers, const mpq_class &value) {
    auto [pos, fresh] = terms.try_emplace(powers, value);
    if (!fresh) pos->second += value;
    if (pos->second==0) terms.erase(pos);
}

Polynomial operator+(Polynomial a, const Polynomial &b) {
    for (const auto &[powers, coeff] : b.terms) a.accumulate(powers, coeff);
    return a;
}

Polynomial operator-(Polynomial a, const Polynomial &b) {
    for (const auto &[powers, coeff] : b.terms) a.accumulate(powers, -coeff);
    return a;
}

Polynomial operator*(const Polynomial &a, const Polynomial &b) {
    Polynomial result;
    for (const auto &[left, u] : a.terms) {
        for (const auto &[right, v] : b.terms) {
            Powers indices = left;
            for (const auto &[name, exponent] : right) {
                auto &n = indices[name];
                if (n>std::numeric_limits<unsigned>::max()-exponent)
                    throw std::overflow_error("polynomial degree exceeds representation");
                n += exponent;
            }
            result.accumulate(indices, u*v);
        }
    }
    return result;
}

Polynomial divide(Polynomial a, const Polynomial &b) {
    const auto divisor = b.number();
    if (divisor==0) throw std::domain_error("division by zero");
    for (auto &[powers, coeff] : a.terms) coeff /= divisor;
    return a;
}

Polynomial power(Polynomial base, long exponent) {
    if (exponent==std::numeric_limits<long>::min())
        throw std::overflow_error("polynomial exponent exceeds representation");
    if (exponent<0) {
        base = divide(Polynomial::constant(1),base);
        exponent = -exponent;
    }
    Polynomial result = Polynomial::constant(1);
    while (exponent) {
        if (exponent%2) result = result*base;
        exponent /= 2;
        if (exponent) base = base*base;
    }
    return result;
}

Polynomial Polynomial::coefficient(const std::string &name, unsigned exponent) const {
    Polynomial result;
    for (const auto &[key, coeff] : terms) {
        auto pos = key.find(name);
        unsigned degree = pos==key.end() ? 0 : pos->second;
        if (degree!=exponent) continue;
        Powers remainder = key;
        remainder.erase(name);
        result.accumulate(remainder,coeff);
    }
    return result;
}

Polynomial Polynomial::derivative(const std::string &name, unsigned order) const {
    if (order==0) return *this;
    Polynomial result;
    for (const auto &[key,coeff] : terms) {
        auto pos = key.find(name);
        if (pos==key.end() || pos->second<order) continue;
        unsigned degree = pos->second;
        mpq_class c = coeff;
        for (unsigned i=0; i<order; ++i) c *= degree-i;
        Powers reduced = key;
        if (degree==order) reduced.erase(name);
        else reduced[name] = degree-order;
        result.accumulate(reduced,c);
    }
    return result;
}

Polynomial Polynomial::substitute(const std::string &name, const Polynomial &value) const {
    Polynomial result;
    std::map<unsigned,Polynomial> cache;
    for (const auto &[key,coeff] : terms) {
        auto pos = key.find(name);
        if (pos==key.end()) {
            result.accumulate(key,coeff);
            continue;
        }
        auto [entry, fresh] = cache.try_emplace(pos->second);
        if (fresh) entry->second = power(value,pos->second);
        Powers reduced = key;
        reduced.erase(name);
        Polynomial other;
        other.accumulate(reduced,coeff);
        result = std::move(result) + other*entry->second;
    }
    return result;
}
}

extern "C" unsigned int symcore_abi_version() { return 1; }
