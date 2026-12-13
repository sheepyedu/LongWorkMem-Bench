#include <Python.h>
#include "poly_gcd.hpp"
#include "jet.hpp"
#include <mpfr.h>
#include <algorithm>
#include <memory>
#include <stdexcept>
#include <string>
#include <optional>
#include <set>

namespace {
using sparse::Polynomial;
using Ref=std::unique_ptr<PyObject,decltype(&Py_DecRef)>;
struct Expression { PyObject_HEAD Polynomial *poly; };
struct Value {
    std::string head;
    PyObject *args;
    mpq_class dyadic;
    long precision;
    Value(std::string tag,PyObject *children,mpq_class v,long bits)
        :head(std::move(tag)),args(Py_NewRef(children)),dyadic(std::move(v)),precision(bits) {}
    ~Value(){Py_DECREF(args);}
};
struct Term { PyObject_HEAD Value *value; };
struct Real {
    mpfr_t v;
    explicit Real(long bits) {
        if (bits<2 || bits>1000000) throw std::invalid_argument("invalid mantissa precision");
        mpfr_init2(v,bits);
    }
    ~Real(){mpfr_clear(v);}
    Real(const Real &)=delete;
};
struct Pending {};
static PyTypeObject term_type={PyVarObject_HEAD_INIT(nullptr,0)};
static PyTypeObject *expr_type;
static PyObject *get_facts;
static Py_tss_t desk_key=Py_tss_NEEDS_INIT;
unsigned current_desk() {
    return static_cast<unsigned>(reinterpret_cast<uintptr_t>(PyThread_tss_get(&desk_key)));
}
PyObject *checked(PyObject *p){ if (!p) throw Pending(); return p; }
template<class F> PyObject *guard(F fn) {
    try{return fn();}
    catch(const Pending&){return nullptr;}
    catch(const std::bad_alloc&){return PyErr_NoMemory();}
    catch(const std::exception &e){PyErr_SetString(PyExc_ValueError,e.what());return nullptr;}
}
Value *term(PyObject *p) {
    return PyObject_TypeCheck(p,&term_type)?reinterpret_cast<Term *>(p)->value:nullptr;
}
const Polynomial *poly(PyObject *p) {
    return PyObject_TypeCheck(p,expr_type)?reinterpret_cast<Expression *>(p)->poly:nullptr;
}
PyObject *wrap_poly(Polynomial p) {
    auto data=std::make_unique<Polynomial>(std::move(p));
    auto obj=PyObject_New(Expression,expr_type);
    if(!obj) throw Pending();
    obj->poly=data.release();return reinterpret_cast<PyObject *>(obj);
}
PyObject *make(std::string head,PyObject *args,mpq_class q=0,long bits=0) {
    auto data=std::make_unique<Value>(std::move(head),args,std::move(q),bits);
    auto obj=PyObject_New(Term,&term_type);
    if(!obj) throw Pending();
    obj->value=data.release();return reinterpret_cast<PyObject *>(obj);
}
bool number(PyObject *p,mpq_class &out) {
    if(auto obj=term(p); obj && obj->head=="Float"){out=obj->dyadic;return true;}
    if(auto val=poly(p);val && val->scalar()){out=val->number();return true;}
    if(PyLong_Check(p)) {
        Ref s(checked(PyObject_Str(p)),Py_DecRef);
        const char *str=PyUnicode_AsUTF8(s.get());if(!str)throw Pending();
        out=mpz_class(str,10);return true;
    }
    return false;
}
PyObject *rounded(const mpq_class &q,long bits) {
    Real value(bits);
    mpfr_set_q(value.v,q.get_mpq_t(),MPFR_RNDN);
    mpq_class exact;mpfr_get_q(exact.get_mpq_t(),value.v);
    Ref empty(checked(PyTuple_New(0)),Py_DecRef);
    return make("Float",empty.get(),std::move(exact),bits);
}
PyObject *as_float(PyObject *,PyObject *args) {
    PyObject *p;long bits;
    if(!PyArg_ParseTuple(args,"Ol",&p,&bits)) return nullptr;
    return guard([&]{
        mpq_class q;
        if(!number(p,q))throw std::domain_error("expected an exact scalar");
        return rounded(q,bits);
    });
}
bool certified(PyObject *p) {
    mpq_class q;if(number(p,q))return q>0;
    auto v=poly(p);if(!v)return false;
    std::string key;
    try{key=v->variable();}catch(const std::domain_error&){return false;}
    Ref name(checked(PyUnicode_FromStringAndSize(key.data(),key.size())),Py_DecRef);
    Ref facts(checked(PyObject_CallOneArg(get_facts,name.get())),Py_DecRef);
    return PyDict_Check(facts.get()) && PyDict_GetItemString(facts.get(),"positive")==Py_True;
}
PyObject *add(PyObject *args) {
    mpq_class sum=0,q;
    bool exact=false,numeric=true;
    long bits=0;
    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(args);++i) {
        auto p=PyTuple_GET_ITEM(args,i);
        if(number(p,q))sum+=q;else numeric=false;
        if(auto v=term(p);v && v->head=="Float")bits=std::max(bits,v->precision);
        else if(poly(p) && poly(p)->scalar())exact=true;
    }
    if(numeric && bits && (!(current_desk()&1) || !exact))return rounded(sum,bits);
    if(numeric && !bits)return wrap_poly(Polynomial::constant(sum));
    bool all_poly=true; Polynomial result;
    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(args);++i) {
        auto p=poly(PyTuple_GET_ITEM(args,i));
        if(!p){all_poly=false;break;}
        result=std::move(result)+*p;
    }
    if(all_poly)return wrap_poly(std::move(result));
    return make("Add",args);
}
#include "operators.hpp"
static Polynomial polynomial(PyObject *p) {
    if(auto native=poly(p))return *native;
    mpq_class q;if(number(p,q))return Polynomial::constant(q);
    throw std::domain_error("expected a polynomial");
}
#include "facts.hpp"
#include "expansion.hpp"
static PyObject *ask_attribute(PyObject *p,PyObject *name){
    PyObject *value=PyObject_GenericGetAttr(p,name);
    if(value || !PyErr_ExceptionMatches(PyExc_AttributeError) || !PyUnicode_Check(name))return value;
    const char *key=PyUnicode_AsUTF8(name);
    if(!key || strncmp(key,"is_",3))return nullptr;
    PyErr_Clear();
    return guard([&]{return truth(fact(p,key+3));});
}
static PyObject *common_factor(PyObject *,PyObject *input){
    PyObject *a,*b;int integer_domain,lcm;
    if(!PyArg_ParseTuple(input,"OOip",&a,&b,&integer_domain,&lcm))return nullptr;
    return guard([&]{
        auto f=polynomial(a),g=polynomial(b);
        auto d=algebra::gcd(f,g);
        if(d.terms.empty())return wrap_poly(d);
        if(lcm)d=algebra::monic(algebra::quotient(f,d)*g);
        if(integer_domain==1 || (algebra::content(f).get_den()==1 && algebra::content(g).get_den()==1 && integer_domain<0)){
            auto c1=algebra::content(f),c2=algebra::content(g);
            if(c1.get_den()!=1 || c2.get_den()!=1)throw std::domain_error("noninteger coefficients");
            mpz_class content;
            if(lcm)mpz_lcm(content.get_mpz_t(),mpq_numref(c1.get_mpq_t()),mpq_numref(c2.get_mpq_t()));
            else mpz_gcd(content.get_mpz_t(),mpq_numref(c1.get_mpq_t()),mpq_numref(c2.get_mpq_t()));
            mpq_class scalar=mpq_class(content)/algebra::content(d);
            d=d*Polynomial::constant(scalar);
        }
        return wrap_poly(std::move(d));
    });
}
static algebra::Fraction rational_form(PyObject *p) {
    auto t=term(p);
    if(!t)return algebra::Fraction(polynomial(p));
    if(t->head=="Float")return algebra::Fraction(Polynomial::constant(t->dyadic));
    auto n=PyTuple_GET_SIZE(t->args);
    if(n<2)throw std::domain_error("not a rational expression");
    auto a=rational_form(PyTuple_GET_ITEM(t->args,0));
    for(Py_ssize_t i=1;i<n;++i){
        auto b=rational_form(PyTuple_GET_ITEM(t->args,i));
        if(t->head=="Add")a=a+b;
        else if(t->head=="Sub")a=a-b;
        else if(t->head=="Mul")a=a*b;
        else if(t->head=="Div")a=a/b;
        else if(t->head=="Pow" && b.unit_den() && b.top.scalar()){
            auto exp=b.top.number();
            if(exp.get_den()!=1 || !exp.get_num().fits_slong_p())throw std::domain_error("nonintegral exponent");
            auto e=exp.get_num().get_si();
            if(e==LONG_MIN)throw std::overflow_error("power too large");
            if(e<0)std::swap(a.top,a.bottom);
            a=algebra::Fraction(sparse::power(a.top,std::abs(e)),sparse::power(a.bottom,std::abs(e)));
        } else throw std::domain_error("not a rational expression");
    }
    return a;
}
#include "equations.hpp"
static PyObject *num_den(PyObject *p,PyObject *) {
    return guard([&] {
        auto f=rational_form(p);
        if(!f.unit_den()){
            auto g=algebra::gcd(f.top,f.bottom);
            f=algebra::Fraction(algebra::quotient(f.top,g),algebra::quotient(f.bottom,g));
        }
        Ref num(wrap_poly(std::move(f.top)),Py_DecRef),den(wrap_poly(std::move(f.bottom)),Py_DecRef);
        return checked(PyTuple_Pack(2,num.get(),den.get()));
    });
}
static PyObject *cancelled(PyObject *,PyObject *p){
    if(!term(p))return Py_NewRef(p);
    return guard([&] {
        Ref pair(checked(num_den(p,nullptr)),Py_DecRef);
        auto n=PyTuple_GET_ITEM(pair.get(),0),d=PyTuple_GET_ITEM(pair.get(),1);
        if(poly(d)->scalar())return wrap_poly(sparse::divide(*poly(n),*poly(d)));
        return make("Div",pair.get());
    });
}
#include "rewrite.hpp"
PyObject *construct(PyObject *,PyObject *input) {
    const char *raw;PyObject *args;
    if (!PyArg_ParseTuple(input,"sO!",&raw,&PyTuple_Type,&args))return nullptr;
    return guard([&]() -> PyObject * {
        std::string op=raw;auto n=PyTuple_GET_SIZE(args);
        if(op=="Add")return add(args);
        if(op=="sqrt" && n==1) {
            mpq_class q;
            if(number(PyTuple_GET_ITEM(args,0),q)){
                mpq_class mag=abs(q);
                if(mpz_perfect_square_p(mpq_numref(mag.get_mpq_t())) && mpz_perfect_square_p(mpq_denref(mag.get_mpq_t()))){
                    mpz_class a,b;mpz_sqrt(a.get_mpz_t(),mpq_numref(mag.get_mpq_t()));mpz_sqrt(b.get_mpz_t(),mpq_denref(mag.get_mpq_t()));
                    Ref root(wrap_poly(Polynomial::constant(mpq_class(a,b))),Py_DecRef);
                    if(q>=0)return root.release();
                    Ref unit(atom("I"),Py_DecRef);
                    return binary("Mul",root.get(),unit.get());
                }
            }
        }
        if(op=="Mul") {
            bool exact=true;mpq_class product=1,q;
            for(Py_ssize_t i=0;i<n;++i){
                if(!number(PyTuple_GET_ITEM(args,i),q)){exact=false;break;}
                product*=q;
            }
            if(exact)return wrap_poly(Polynomial::constant(product));
            Polynomial value=Polynomial::constant(1);
            for(Py_ssize_t i=0;i<n;++i){
                auto part=PyTuple_GET_ITEM(args,i);
                if(!poly(part) && !PyLong_Check(part))return make("Mul",args);
                value=value*polynomial(part);
            }
            return wrap_poly(std::move(value));
        }
        if(op=="Pow" && n==2) {
            auto a=PyTuple_GET_ITEM(args,0),b=PyTuple_GET_ITEM(args,1);
            mpq_class x,y;
            if(number(a,x) && number(b,y) && x==0 && y==0)
                return current_desk()&2?make("Pow",args):wrap_poly(Polynomial::constant(1));
            if(poly(a) && number(b,y) && y.get_den()==1 && y.get_num().fits_slong_p() && (y>=0 || poly(a)->scalar()))
                return wrap_poly(sparse::power(*poly(a),y.get_num().get_si()));
            return make("Pow",args);
        }
        if(op=="log" && n==1) {
            auto input=PyTuple_GET_ITEM(args,0);
            Ref pieces(nullptr,Py_DecRef);
            if(auto val=term(input);val && val->head=="Mul")pieces.reset(Py_NewRef(val->args));
            else if(poly(input) && poly(input)->terms.size()==1 && !poly(input)->scalar()){
                Ref head(checked(PyObject_GetAttrString(input,"func")),Py_DecRef);
                Ref name(checked(PyObject_GetAttrString(head.get(),"__name__")),Py_DecRef);
                if(PyUnicode_CompareWithASCIIString(name.get(),"Mul")==0)pieces.reset(checked(PyObject_GetAttrString(input,"args")));
            }
            if(pieces) {
                bool expand=true;
                for(Py_ssize_t i=0;(current_desk()&2) && i<PyTuple_GET_SIZE(pieces.get());++i)
                    expand=expand && certified(PyTuple_GET_ITEM(pieces.get(),i));
                if(expand) {
                    Ref terms(checked(PyTuple_New(PyTuple_GET_SIZE(pieces.get()))),Py_DecRef);
                    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(pieces.get());++i) {
                        Ref arg(checked(PyTuple_Pack(1,PyTuple_GET_ITEM(pieces.get(),i))),Py_DecRef);
                        PyTuple_SET_ITEM(terms.get(),i,make("log",arg.get()));
                    }
                    return add(terms.get());
                }
            }
            return make(op,args);
        }
        if(n==1 && (op=="sin" || op=="cos" || op=="exp" || op=="sqrt")) return make(op,args);
        return operation(raw,args);
    });
}
PyObject *state(PyObject *,PyObject *args) {
    int helios,review;
    if(!PyArg_ParseTuple(args,"pp",&helios,&review))return nullptr;
    unsigned prev=current_desk();
    uintptr_t next=(helios?1u:0u)|(review?2u:0u);
    if(PyThread_tss_set(&desk_key,reinterpret_cast<void *>(next))!=0) {
        PyErr_SetString(PyExc_RuntimeError,"unable to set receiving context");return nullptr;
    }
    return Py_BuildValue("(ii)",(prev&1)!=0,(prev&2)!=0);
}
PyObject *configure(PyObject *,PyObject *fn) {
    if(!PyCallable_Check(fn)){PyErr_SetString(PyExc_TypeError,"callable required");return nullptr;}
    Py_XSETREF(get_facts,Py_NewRef(fn));Py_RETURN_NONE;
}
PyObject *args_of(PyObject *self,void *){return Py_NewRef(term(self)->args);}
PyObject *head_of(PyObject *self,void *){return PyUnicode_FromString(term(self)->head.c_str());}
PyObject *compare(PyObject *a,PyObject *b,int op) {
    if(op!=Py_EQ && op!=Py_NE){
        return guard([&]() -> PyObject * {
            mpq_class x,y;
            if(!number(a,x)||!number(b,y))Py_RETURN_NOTIMPLEMENTED;
            return PyBool_FromLong(op==Py_LT?x<y:op==Py_LE?x<=y:op==Py_GT?x>y:x>=y);
        });
    }
    return guard([&]{
        auto left=term(a),right=term(b);
        bool same=false;
        if(left && right && left->head==right->head) {
            if(left->head=="Float")same=left->dyadic==right->dyadic && left->precision==right->precision;
            else {
                int eq=PyObject_RichCompareBool(left->args,right->args,Py_EQ);
                if(eq<0)throw Pending();
                same=eq;
            }
        }
        if(!same && left && (right || poly(b))) {
            try{
                auto f=rational_form(a),g=rational_form(b);
                same=(f.top*g.bottom).terms==(g.top*f.bottom).terms;
            }catch(const std::domain_error&){}
        }
        return PyBool_FromLong(op==Py_EQ?same:!same);
    });
}
void destroy(PyObject *obj){delete reinterpret_cast<Term *>(obj)->value;Py_TYPE(obj)->tp_free(obj);}
PyGetSetDef fields[]={{"func",structural_func,nullptr,nullptr,nullptr},{"args",structural_args,nullptr,nullptr,nullptr},{"head",head_of,nullptr,nullptr,nullptr},{nullptr}};
PyNumberMethods term_numbers={};
static PyObject *decimal_bits(PyObject *p,PyObject *arg){
    long bits=PyLong_AsLong(arg);if(PyErr_Occurred())return nullptr;
    if(bits<2 || bits>1000000){PyErr_SetString(PyExc_ValueError,"invalid precision");return nullptr;}
    return guard([&]{return to_decimal(p,static_cast<long>(bits*0.301029995663981)+1);});
}
static PyObject *round_value(PyObject *p,PyObject *){
    return guard([&]{
        auto v=term(p);
        if(v->head!="Float")throw std::domain_error("expected a float");
        Real real(v->precision);
        mpfr_set_q(real.v,v->dyadic.get_mpq_t(),MPFR_RNDN);mpz_class z;
        mpfr_get_z(z.get_mpz_t(),real.v,MPFR_RNDN);
        return wrap_poly(Polynomial::constant(z));
    });
}
static PyObject *real_eval(PyObject *p,PyObject *args){
    if(tag(p,"Float"))return Py_NewRef(p);
    return decimal_method(p,args);
}
static PyObject *absolute(PyObject *p){
    return guard([&]{
        auto v=term(p);if(v->head!="Float")throw std::domain_error("expected a float");
        return rounded(abs(v->dyadic),v->precision);
    });
}
static PyObject *identity(PyObject *p,PyObject *){return Py_NewRef(p);}
PyMethodDef term_methods[]={{"expand",identity,METH_NOARGS,nullptr},{"coeff",term_coefficient,METH_VARARGS,nullptr},{"as_numer_denom",num_den,METH_NOARGS,nullptr},{"subs",sub_node,METH_VARARGS,nullptr},{"round",round_value,METH_NOARGS,nullptr},{"evalf",real_eval,METH_VARARGS,nullptr},{"_eval_evalf",decimal_bits,METH_O,nullptr},{nullptr}};
PyMethodDef ops[]={{"construct",construct,METH_VARARGS,nullptr},{"rounded",as_float,METH_VARARGS,nullptr},
                   {"simplify",simplified,METH_O,nullptr},{"collect",collect_terms,METH_VARARGS,nullptr},{"solve",solve_one,METH_VARARGS,nullptr},{"linear",linear_system,METH_VARARGS,nullptr},{"nonlinear",nonlinear_system,METH_VARARGS,nullptr},{"coefficients",coefficients,METH_VARARGS,nullptr},{"limit",limit_value,METH_VARARGS,nullptr},{"ask",ask_scalar,METH_VARARGS,nullptr},{"common",common_factor,METH_VARARGS,nullptr},{"cancel",cancelled,METH_O,nullptr},
                   {"plugin_diff",plugin_diff,METH_VARARGS,nullptr},{"plugin_sub",plugin_sub,METH_VARARGS,nullptr},
                   {"plugin_eval",plugin_eval,METH_VARARGS,nullptr},{"eval_native",eval_native,METH_VARARGS,nullptr},
                   {"fallback",fallback,METH_VARARGS,nullptr},{"state",state,METH_VARARGS,nullptr},{"configure",configure,METH_O,nullptr},{nullptr}};
PyModuleDef mod={PyModuleDef_HEAD_INIT,"_receiving",nullptr,-1,ops};
}
PyMODINIT_FUNC PyInit__receiving() {
    if(PyThread_tss_create(&desk_key)!=0){PyErr_SetString(PyExc_RuntimeError,"unable to create receiving context");return nullptr;}
    Ref core(PyImport_ImportModule("_symcore"),Py_DecRef);
    if(!core)return nullptr;
    Ref cls(PyObject_GetAttrString(core.get(),"Expr"),Py_DecRef);
    if(!cls || !PyType_Check(cls.get()))return nullptr;
    expr_type=reinterpret_cast<PyTypeObject *>(cls.get());
    term_type.tp_name="_receiving.Term";term_type.tp_basicsize=sizeof(Term);
    term_type.tp_dealloc=destroy;term_type.tp_getset=fields;term_type.tp_richcompare=compare;
    term_numbers.nb_add=sum_nodes;term_numbers.nb_subtract=sub_nodes;term_numbers.nb_multiply=mul_nodes;
    term_numbers.nb_true_divide=div_nodes;term_numbers.nb_power=pow_nodes;term_numbers.nb_negative=negative_node;term_numbers.nb_absolute=absolute;
    term_type.tp_as_number=&term_numbers;term_type.tp_methods=term_methods;
    term_type.tp_getattro=ask_attribute;
    term_type.tp_flags=Py_TPFLAGS_DEFAULT;
    if(PyType_Ready(&term_type)<0)return nullptr;
    return PyModule_Create(&mod);
}
