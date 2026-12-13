#pragma once
#include <gmpxx.h>
#include <map>
#include <stdexcept>
#include <algorithm>
#include <limits>

namespace calculus {
// Coefficients at indices below 'order' are known exactly.
struct Jet {
    int order;
    std::map<int,mpq_class> coefficients;
    explicit Jet(int end):order(end){}
    int leading() const { return coefficients.empty()?order:coefficients.begin()->first; }
    mpq_class at(int k) const {
        if(k>=order)throw std::domain_error("insufficient expansion precision");
        auto p=coefficients.find(k);
        return p==coefficients.end()?mpq_class(0):p->second;
    }
    void add(int k,mpq_class value){
        if(k>=order || value==0)return;
        auto [p,fresh]=coefficients.try_emplace(k,std::move(value));
        if(!fresh){p->second+=value;if(p->second==0)coefficients.erase(p);}
    }
};
inline Jet constant(const mpq_class &value,int end){Jet j(end);j.add(0,value);return j;}
inline Jet sum(const Jet &a,const Jet &b,int sign=1){
    Jet r(std::min(a.order,b.order));
    for(const auto &[k,c]:a.coefficients)r.add(k,c);
    for(const auto &[k,c]:b.coefficients)r.add(k,sign*c);
    return r;
}
inline Jet product(const Jet &a,const Jet &b){
    int end=std::min({2048,a.order+b.leading(),b.order+a.leading()});
    Jet r(end);
    for(const auto &[i,p]:a.coefficients)
        for(const auto &[j,q]:b.coefficients){if(i+j>=end)break;r.add(i+j,p*q);}
    return r;
}
inline Jet inverse(const Jet &a){
    if(a.coefficients.empty())throw std::domain_error("series denominator vanished");
    int v=a.leading();
    auto c=a.at(v);
    Jet r(std::min(2048,a.order-2*v));
    r.add(-v,1/c);
    for(int k=1-v;k<r.order;++k){
        mpq_class coefficient=0;
        for(auto it=std::next(a.coefficients.begin());it!=a.coefficients.end() && it->first<=k+2*v;++it)
            coefficient+=it->second*r.at(k+v-it->first);
        r.add(k,-coefficient/c);
    }
    return r;
}
inline Jet power(Jet a,long n){
    if(n==std::numeric_limits<long>::min())throw std::overflow_error("excessive exponent");
    if(n<0){a=inverse(a);n=-n;}
    Jet r=constant(1,a.order);
    while(n){if(n%2)r=product(r,a);n/=2;if(n)a=product(a,a);}
    return r;
}
inline Jet derivative(const Jet &a){
    Jet r(a.order-1);for(const auto &[k,c]:a.coefficients)r.add(k-1,k*c);return r;
}
inline Jet logarithm(const Jet &x){
    if(x.leading()!=0 || x.at(0)!=1)throw std::domain_error("nonrational logarithmic constant");
    auto d=product(derivative(x),inverse(x));
    Jet r(d.order+1);for(const auto &[k,c]:d.coefficients)if(k!=-1)r.add(k+1,c/(k+1));
    return r;
}
inline Jet analytic(const std::string &op,const Jet &x){
    if(x.leading()<0 || x.order<=0 || x.at(0)!=0)throw std::domain_error("nonrational analytic constant");
    Jet result=constant(op=="sin"?0:1,x.order);
    Jet companion=constant(op=="cos"?0:1,x.order);
    for(int k=1;k<x.order;++k){
        mpq_class a=0,b=0;
        for(const auto &[i,c]:x.coefficients){
            if(i>k)break;
            if(op=="exp")a+=i*c*result.at(k-i);
            else{
                a+=i*c*companion.at(k-i);
                b+=i*c*result.at(k-i);
            }
        }
        result.add(k,(op=="cos"?-a:a)/k);
        if(op!="exp")companion.add(k,(op=="sin"?-b:b)/k);
    }
    return result;
}
inline Jet square_root(const Jet &x){
    if(x.coefficients.empty())return Jet(x.order/2);
    int v=x.leading();
    if(v%2)throw std::domain_error("fractional-order expansion");
    auto c=x.at(v);
    if(c<0 || !mpz_perfect_square_p(mpq_numref(c.get_mpq_t())) ||
       !mpz_perfect_square_p(mpq_denref(c.get_mpq_t())))throw std::domain_error("nonrational square root");
    mpz_class n,d;
    mpz_sqrt(n.get_mpz_t(),mpq_numref(c.get_mpq_t()));mpz_sqrt(d.get_mpz_t(),mpq_denref(c.get_mpq_t()));
    mpq_class root(n,d);
    Jet r(x.order-v/2);r.add(v/2,root);
    for(int j=1;j+v/2<r.order;++j){
        mpq_class cross=0;
        for(int h=1;h<j;++h)cross+=r.at(v/2+h)*r.at(v/2+j-h);
        r.add(v/2+j,(x.at(v+j)-cross)/(2*root));
    }
    return r;
}
}
