#include "matrix.hpp"
#include <limits>

namespace algebra {
bool monomial_less(const Powers &a,const Powers &b) {
    auto i=a.begin(), j=b.begin();
    while (i!=a.end() && j!=b.end()) {
        if (i->first!=j->first) return i->first>j->first;
        if (i->second!=j->second) return i->second<j->second;
        ++i; ++j;
    }
    return i==a.end() && j!=b.end();
}

static auto leading(const Polynomial &p) {
    return std::max_element(p.terms.begin(),p.terms.end(),[](const auto &a,const auto &b) {
        return monomial_less(a.first,b.first);
    });
}

PolyPair divrem(const Polynomial &a,const Polynomial &b) {
    if (b.terms.empty()) throw std::domain_error("zero polynomial divisor");
    if (b.scalar()) return {sparse::divide(a,b),Polynomial{}};
    auto divisor=leading(b);
    Polynomial todo=a,quotient,rest;
    while (!todo.terms.empty()) {
        auto term=leading(todo);
        Powers powers=term->first;
        bool multiple=true;
        for (const auto &[name,n]:divisor->first) {
            auto slot=powers.find(name);
            if (slot==powers.end() || slot->second<n) { multiple=false; break; }
            if (slot->second==n) powers.erase(slot);
            else slot->second-=n;
        }
        if (!multiple) {
            rest.accumulate(term->first,term->second);
            todo.terms.erase(term);
            continue;
        }
        Polynomial factor;
        factor.accumulate(powers,term->second/divisor->second);
        quotient=std::move(quotient)+factor;
        todo=std::move(todo)-factor*b;
    }
    return {std::move(quotient),std::move(rest)};
}

Fraction::Fraction(Polynomial a,Polynomial b) {
    if (b.terms.empty()) throw std::domain_error("zero denominator");
    if (a.terms.empty()) { bottom=Polynomial::constant(1); return; }
    auto [q,r]=divrem(a,b);
    if (r.terms.empty()) { top=std::move(q); bottom=Polynomial::constant(1); return; }
    auto scale=Polynomial::constant(leading(b)->second);
    top=sparse::divide(std::move(a),scale);
    bottom=sparse::divide(std::move(b),scale);
}

Fraction Fraction::substitute(const std::string &name,const Polynomial &value) const {
    return Fraction(top.substitute(name,value),bottom.substitute(name,value));
}
Fraction operator+(const Fraction &a,const Fraction &b) {
    if (a.unit_den() && b.unit_den()) return Fraction(a.top+b.top);
    return Fraction(a.top*b.bottom + b.top*a.bottom,a.bottom*b.bottom);
}
Fraction operator-(const Fraction &a,const Fraction &b) {
    if (a.unit_den() && b.unit_den()) return Fraction(a.top-b.top);
    return Fraction(a.top*b.bottom - b.top*a.bottom,a.bottom*b.bottom);
}
Fraction operator*(const Fraction &a,const Fraction &b) {
    if (a.unit_den() && b.unit_den()) return Fraction(a.top*b.top);
    return Fraction(a.top*b.top,a.bottom*b.bottom);
}
Fraction operator/(const Fraction &a,const Fraction &b) {
    return Fraction(a.top*b.bottom,a.bottom*b.top);
}

Matrix::Matrix(size_t r,size_t c) : rows(r),cols(c) {
    if (c && r>data.max_size()/c) throw std::length_error("matrix too large");
    data.resize(r*c);
}
void Matrix::swap_rows(size_t a,size_t b) {
    if (a>=rows || b>=rows) throw std::out_of_range("row outside matrix");
    for (size_t j=0;j<cols;++j) std::swap(at(a,j),at(b,j));
}
Matrix Matrix::identity(size_t n) {
    Matrix m(n,n);
    for (size_t i=0;i<n;++i) m.at(i,i)=Fraction(1);
    return m;
}
Matrix Matrix::transpose() const {
    Matrix m(cols,rows);
    for (size_t i=0;i<rows;++i) for (size_t j=0;j<cols;++j) m.at(j,i)=at(i,j);
    return m;
}
Matrix Matrix::product(const Matrix &b) const {
    if (cols!=b.rows) throw std::domain_error("incompatible dimensions");
    Matrix m(rows,b.cols);
    for (size_t i=0;i<rows;++i) for (size_t k=0;k<cols;++k) {
        if (at(i,k).zero()) continue;
        for (size_t j=0;j<b.cols;++j)
            m.at(i,j)=m.at(i,j)+at(i,k)*b.at(k,j);
    }
    return m;
}

Fraction Matrix::determinant() const {
    if (rows!=cols) throw std::domain_error("square matrix required");
    if (!rows) return Fraction(1);
    Matrix m=*this;
    Fraction previous(1),sign(1);
    for (size_t i=0;i+1<rows;++i) {
        size_t p=i;
        while (p<rows && m.at(p,i).zero()) ++p;
        if (p==rows) return Fraction(0);
        if (p!=i) { m.swap_rows(p,i); sign=Fraction(0)-sign; }
        auto pivot=m.at(i,i);
        for (size_t k=i+1;k<rows;++k) {
            for (size_t j=i+1;j<cols;++j)
                m.at(k,j)=(pivot*m.at(k,j)-m.at(k,i)*m.at(i,j))/previous;
            m.at(k,i)=Fraction(0);
        }
        previous=std::move(pivot);
    }
    return sign*m.at(rows-1,cols-1);
}
std::vector<size_t> Matrix::reduce(size_t pivot_cols) {
    std::vector<size_t> positions;
    size_t r=0;
    for (size_t j=0;j<pivot_cols && r<rows;++j) {
        size_t p=r;
        while (p<rows && at(p,j).zero()) ++p;
        if (p==rows) continue;
        if (p!=r) swap_rows(p,r);
        Fraction pivot=at(r,j);
        for (size_t k=j;k<cols;++k) at(r,k)=at(r,k)/pivot;
        for (size_t i=0;i<rows;++i) {
            if (i==r || at(i,j).zero()) continue;
            Fraction scale=at(i,j);
            for (size_t k=j;k<cols;++k) at(i,k)=at(i,k)-scale*at(r,k);
        }
        positions.push_back(j);
        ++r;
    }
    return positions;
}
Matrix Matrix::inverse() const {
    if (rows!=cols || cols>std::numeric_limits<size_t>::max()/2)
        throw std::domain_error("square matrix required");
    Matrix aug(rows,2*cols);
    for (size_t i=0;i<rows;++i) {
        for (size_t j=0;j<cols;++j) aug.at(i,j)=at(i,j);
        aug.at(i,cols+i)=Fraction(1);
    }
    if (aug.reduce(cols).size()!=rows) throw std::domain_error("singular matrix");
    Matrix inv(rows,cols);
    for (size_t i=0;i<rows;++i) for (size_t j=0;j<cols;++j) inv.at(i,j)=aug.at(i,cols+j);
    return inv;
}
std::vector<Matrix> Matrix::nullspace() const {
    Matrix m=*this;
    auto pivots=m.reduce(cols);
    std::vector<Matrix> basis;
    for (size_t f=0;f<cols;++f) {
        if (std::binary_search(pivots.begin(),pivots.end(),f)) continue;
        Matrix v(cols,1);
        v.at(f,0)=Fraction(1);
        for (size_t i=0;i<pivots.size();++i) v.at(pivots[i],0)=Fraction(0)-m.at(i,f);
        basis.push_back(std::move(v));
    }
    return basis;
}
std::vector<Fraction> Matrix::characteristic() const {
    if (rows!=cols) throw std::domain_error("square matrix required");
    Matrix b=identity(rows);
    std::vector<Fraction> coeff={Fraction(1)};
    for (size_t k=1;k<=rows;++k) {
        b=product(b);
        Fraction trace;
        for (size_t i=0;i<rows;++i) trace=trace+b.at(i,i);
        Fraction c=(Fraction(0)-trace)/Fraction(static_cast<long>(k));
        coeff.push_back(c);
        for (size_t i=0;i<rows;++i) b.at(i,i)=b.at(i,i)+c;
    }
    return coeff;
}
void Matrix::lu(Matrix &lower,Matrix &upper,std::vector<std::pair<size_t,size_t>> &swaps) const {
    lower=identity(rows); upper=*this;
    size_t r=0;
    for (size_t j=0;j<cols && r<rows;++j) {
        size_t p=r;
        while (p<rows && upper.at(p,j).zero()) ++p;
        if (p==rows) continue;
        if (p!=r) {
            upper.swap_rows(p,r);
            for (size_t k=0;k<r;++k) std::swap(lower.at(r,k),lower.at(p,k));
            swaps.emplace_back(r,p);
        }
        for (size_t i=r+1;i<rows;++i) {
            Fraction f=upper.at(i,j)/upper.at(r,j);
            lower.at(i,r)=f;
            for (size_t k=j;k<cols;++k) upper.at(i,k)=upper.at(i,k)-f*upper.at(r,k);
        }
        ++r;
    }
}
}
