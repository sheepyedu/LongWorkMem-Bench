#pragma once
#include "algebra.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>

namespace algebra {
using sparse::Polynomial;
using sparse::Powers;
using PolyPair = std::pair<Polynomial,Polynomial>;

bool monomial_less(const Powers &a, const Powers &b);
PolyPair divrem(const Polynomial &a,const Polynomial &b);

class Fraction {
public:
    Polynomial top, bottom;
    Fraction() : bottom(Polynomial::constant(1)) {}
    explicit Fraction(Polynomial value) : top(std::move(value)),bottom(Polynomial::constant(1)) {}
    explicit Fraction(long n) : Fraction(Polynomial::constant(n)) {}
    Fraction(Polynomial a,Polynomial b);
    bool zero() const { return top.terms.empty(); }
    bool unit_den() const { return bottom.scalar() && bottom.number()==1; }
    Fraction substitute(const std::string &name,const Polynomial &value) const;
};

Fraction operator+(const Fraction &a,const Fraction &b);
Fraction operator-(const Fraction &a,const Fraction &b);
Fraction operator*(const Fraction &a,const Fraction &b);
Fraction operator/(const Fraction &a,const Fraction &b);

class Matrix {
public:
    size_t rows,cols;
    std::vector<Fraction> data;
    Matrix(size_t r,size_t c);
    Fraction &at(size_t r,size_t c) { return data.at(r*cols+c); }
    const Fraction &at(size_t r,size_t c) const { return data.at(r*cols+c); }
    void swap_rows(size_t a,size_t b);
    static Matrix identity(size_t n);
    Matrix transpose() const;
    Matrix product(const Matrix &b) const;
    Fraction determinant() const;
    Matrix inverse() const;
    std::vector<size_t> reduce(size_t pivot_cols);
    std::vector<Matrix> nullspace() const;
    std::vector<Fraction> characteristic() const;
    void lu(Matrix &lower,Matrix &upper,std::vector<std::pair<size_t,size_t>> &swaps) const;
};
}
