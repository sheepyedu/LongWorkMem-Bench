#include "scalar_facts.hpp"
static Truth fact(PyObject *p,const std::string &k) {
    mpq_class q;if(number(p,q))return scalar_fact(q,k);
    if(auto v=poly(p))return polynomial_fact(*v,k);
    auto v=term(p);
    if(!v)return {};
    const auto &op=v->head;
    if(op=="oo" || op=="-oo"){
        bool pos=op=="oo";
        if(k=="positive_infinite" || k=="extended_positive" || k=="extended_nonnegative")return pos;
        if(k=="negative_infinite" || k=="extended_negative" || k=="extended_nonpositive")return !pos;
        if(k=="extended_real" || k=="infinite" || k=="extended_nonzero" || k=="commutative")return true;
        if(k=="finite" || k=="real" || k=="complex" || k=="zero")return false;
    }
    if(op=="I"){
        if(k=="imaginary" || k=="complex" || k=="finite" || k=="algebraic" || k=="antihermitian" || k=="commutative")return true;
        if(k=="integer" || k=="real" || k=="extended_real" || k=="hermitian" || k=="zero")return false;
    }
    if(op=="pi"){
        if(k=="transcendental"||k=="real"||k=="positive"||k=="complex"||k=="finite"||k=="irrational")return true;
    }
    auto n=PyTuple_GET_SIZE(v->args);
    if(op=="sqrt" && n==1 && number(PyTuple_GET_ITEM(v->args,0),q)) {
        if(k=="algebraic" || k=="complex" || k=="finite")return true;
        if(k=="real")return q>=0;
        if(k=="irrational" || k=="rational"){
            bool r=q>=0 && mpz_perfect_square_p(mpq_numref(q.get_mpq_t())) && mpz_perfect_square_p(mpq_denref(q.get_mpq_t()));
            return k=="rational"?r:(q>=0 && !r);
        }
    }
    if(n==2 && (op=="Mul" || op=="Div" || op=="Add")){
        auto a=PyTuple_GET_ITEM(v->args,0),b=PyTuple_GET_ITEM(v->args,1);
        auto left=fact(a,k),right=fact(b,k);
        if((k=="complex" || k=="real" || k=="algebraic") && left==true && right==true)return true;
        if(op=="Div" && k=="rational" && number(a,q) && q!=0 && right==false)return false;
        if(op=="Div" && k=="nonzero" && fact(a,"nonzero")==true && fact(b,"nonzero")==true)return true;
        if(op=="Mul" && (number(a,q) || number(b,q)) && q!=0)
            return fact(number(a,q)?b:a,k);
    }
    return {};
}
static PyObject *truth(Truth value){
    return value.has_value()?PyBool_FromLong(*value):Py_NewRef(Py_None);
}
static PyObject *ask_scalar(PyObject *,PyObject *input) {
    const char *key;PyObject *args;
    if(!PyArg_ParseTuple(input,"sO!",&key,&PyTuple_Type,&args))return nullptr;
    return guard([&]() -> PyObject * {
        auto n=PyTuple_GET_SIZE(args);
        if(n==1)return truth(fact(PyTuple_GET_ITEM(args,0),key));
        if(n!=2)throw std::invalid_argument("invalid predicate arity");
        auto diff=polynomial(PyTuple_GET_ITEM(args,0))-polynomial(PyTuple_GET_ITEM(args,1));
        std::string k=key;
        if(k=="eq" || k=="ne"){
            auto result=polynomial_fact(diff,"zero");
            if(result && k=="ne")result=!*result;
            return truth(result);
        }
        if(k=="gt"||k=="ge"||k=="lt"||k=="le")
            return truth(polynomial_fact(diff,k=="gt"?"positive":k=="lt"?"negative":k=="ge"?"nonnegative":"nonpositive"));
        return Py_NewRef(Py_None);
    });
}
