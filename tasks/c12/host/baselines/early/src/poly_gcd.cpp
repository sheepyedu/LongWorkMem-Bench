#include "poly_gcd.hpp"
#include <algorithm>
#include <set>

namespace algebra {
Polynomial monic(Polynomial p) {
    if (p.terms.empty()) return p;
    auto leading=std::max_element(p.terms.begin(),p.terms.end(),[](const auto &a,const auto &b) {
        return monomial_less(a.first,b.first);
    });
    return sparse::divide(p,Polynomial::constant(leading->second));
}
mpq_class content(const Polynomial &p) {
    mpz_class numerator=0,denominator=1;
    for(const auto &[key,c]:p.terms){
        mpz_gcd(numerator.get_mpz_t(),numerator.get_mpz_t(),mpq_numref(c.get_mpq_t()));
        mpz_lcm(denominator.get_mpz_t(),denominator.get_mpz_t(),mpq_denref(c.get_mpq_t()));
    }
    return mpq_class(numerator,denominator);
}
Polynomial quotient(const Polynomial &p,const Polynomial &q){
    auto [value,remainder]=divrem(p,q);
    if(!remainder.terms.empty())throw std::domain_error("not an exact polynomial quotient");
    return value;
}
static unsigned degree_in(const Polynomial &p,const std::string &x){
    unsigned degree=0;
    for(const auto &[powers,c]:p.terms){
        auto t=powers.find(x);
        if(t!=powers.end())degree=std::max(degree,t->second);
    }
    return degree;
}
static Polynomial coefficient_gcd(const Polynomial &p,const std::string &x){
    std::map<unsigned,Polynomial> coefficients;
    for(const auto &[powers,c]:p.terms){
        Powers others=powers;
        auto term=others.extract(x);
        coefficients[term.empty()?0:term.mapped()].accumulate(others,c);
    }
    Polynomial common;
    for(const auto &[degree,coef]:coefficients){
        common=gcd(common,coef);
        if(common.scalar())break;
    }
    return common;
}
Polynomial gcd(Polynomial a,Polynomial b){
    if(a.terms.empty())return monic(b);
    if(b.terms.empty())return monic(a);
    if(a.scalar() || b.scalar())return Polynomial::constant(1);
    std::set<std::string> symbols;
    for(const auto *p:{&a,&b})
        for(const auto &[powers,c]:p->terms)for(const auto &[name,n]:powers)symbols.insert(name);
    const auto &x=*symbols.begin();
    auto ca=coefficient_gcd(a,x),cb=coefficient_gcd(b,x);
    a=quotient(a,ca);
    b=quotient(b,cb);
    auto common=gcd(ca,cb);
    while(!b.terms.empty()){
        auto n=degree_in(b,x);
        auto lead=b.coefficient(x,n);
        while(!a.terms.empty() && degree_in(a,x)>=n){
            unsigned m=degree_in(a,x);
            auto t=a.coefficient(x,m)*sparse::power(Polynomial::symbol(x),m-n);
            a=a*lead-b*t;
        }
        if(!a.terms.empty())a=monic(quotient(a,coefficient_gcd(a,x)));
        std::swap(a,b);
    }
    return monic(common*a);
}
}
