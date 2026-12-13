#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "algebra.hpp"
#include <memory>
#include <stdexcept>
#include <limits>
#include <utility>

using sparse::Polynomial;
struct Expression {
    PyObject_HEAD
    Polynomial *poly;
};
static PyTypeObject expr_type = {PyVarObject_HEAD_INIT(nullptr, 0)};
using Ref = std::unique_ptr<PyObject, decltype(&Py_DecRef)>;

struct PythonError {};

// Preserve exceptions raised by the C API when unwinding C++ temporaries.
template<class F> static PyObject *guard(F fn) {
    try { return fn(); }
    catch (const PythonError &) { return nullptr; }
    catch (const std::bad_alloc &) { return PyErr_NoMemory(); }
    catch (const std::exception &e) { PyErr_SetString(PyExc_ValueError,e.what()); return nullptr; }
}

static const Polynomial &native(PyObject *x) {
    if (!PyObject_TypeCheck(x,&expr_type)) throw std::domain_error("expected a polynomial");
    return *reinterpret_cast<Expression *>(x)->poly;
}

static mpz_class integer(PyObject *x) {
    if (!PyLong_Check(x)) throw std::domain_error("expected an integer");
    Ref text(PyObject_Str(x),Py_DecRef);
    if (!text) throw PythonError();
    const char *s = PyUnicode_AsUTF8(text.get());
    if (!s) throw PythonError();
    return mpz_class(s,10);
}

#ifdef SYMCORE_HYBRID
static PyObject *bridge(const char *name,PyObject *value) {
    Ref module(PyImport_ImportModule("symcore.bridge"),Py_DecRef);
    return module?PyObject_CallMethod(module.get(),name,"O",value):nullptr;
}
static PyObject *legacy_expr(PyObject *self,PyObject *){return bridge("to_legacy",self);}
static PyObject *record(PyObject *self,PyObject *) {
    return guard([&]{return PyUnicode_FromString(native(self).variable().c_str());});
}
#endif
static Polynomial coerce(PyObject *x) {
#ifdef SYMCORE_HYBRID
    if(!PyLong_Check(x) && !PyObject_TypeCheck(x,&expr_type)){
        Ref converted(bridge("to_native",x),Py_DecRef);
        if(!converted)throw PythonError();
        return native(converted.get());
    }
#endif
    if (PyLong_Check(x)) return Polynomial::constant(integer(x));
    return native(x);
}

static PyObject *wrap(Polynomial value) {
    auto holder=std::make_unique<Polynomial>(std::move(value));
    auto obj=PyObject_New(Expression,&expr_type);
    if (!obj) throw PythonError();
    obj->poly=holder.release();
    return reinterpret_cast<PyObject *>(obj);
}

static void destroy(PyObject *x) {
    delete reinterpret_cast<Expression *>(x)->poly;
    Py_TYPE(x)->tp_free(x);
}

static PyObject *symbol(PyObject *,PyObject *name) {
    return guard([&] {
        Py_ssize_t n;
        const char *s=PyUnicode_AsUTF8AndSize(name,&n);
        if (!s) throw PythonError();
        return wrap(Polynomial::symbol(std::string(s,n)));
    });
}
static PyObject *as_integer(PyObject *,PyObject *x) {
    return guard([&] { return wrap(Polynomial::constant(integer(x))); });
}
static PyObject *rational(PyObject *,PyObject *args) {
    PyObject *a,*b;
    if (!PyArg_UnpackTuple(args,"Rational",2,2,&a,&b)) return nullptr;
    return guard([&] { return wrap(sparse::divide(coerce(a),coerce(b))); });
}
#ifdef SYMCORE_RECEIVER
static bool native_arg(PyObject *p){return PyLong_Check(p) || PyObject_TypeCheck(p,&expr_type);}
static PyObject *general(const char *op,PyObject *a,PyObject *b) {
    Ref mod(PyImport_ImportModule("_receiving"),Py_DecRef);
    return mod?PyObject_CallMethod(mod.get(),"fallback","sOO",op,a,b):nullptr;
}
static PyObject *eval_digits(PyObject *self,PyObject *args) {
    long digits=15;
    if(!PyArg_ParseTuple(args,"|l",&digits))return nullptr;
    Ref mod(PyImport_ImportModule("_receiving"),Py_DecRef);
    return mod?PyObject_CallMethod(mod.get(),"eval_native","Ol",self,digits):nullptr;
}
static PyObject *eval_bits(PyObject *self,PyObject *arg) {
    long bits=PyLong_AsLong(arg);if(PyErr_Occurred())return nullptr;
    if(bits<2 || bits>1000000){PyErr_SetString(PyExc_ValueError,"invalid precision");return nullptr;}
    Ref mod(PyImport_ImportModule("_receiving"),Py_DecRef);
    return mod?PyObject_CallMethod(mod.get(),"eval_native","Ol",self,static_cast<long>(bits*0.301029995663981)+1):nullptr;
}
#endif
static PyObject *add(PyObject *a,PyObject *b) {
#ifdef SYMCORE_RECEIVER
    if(!native_arg(a) || !native_arg(b)) Py_RETURN_NOTIMPLEMENTED;
#endif
    return guard([&] { return wrap(coerce(a)+coerce(b)); });
}
static PyObject *sub(PyObject *a,PyObject *b) {
#ifdef SYMCORE_RECEIVER
    if(!native_arg(a) || !native_arg(b)) Py_RETURN_NOTIMPLEMENTED;
#endif
    return guard([&] { return wrap(coerce(a)-coerce(b)); });
}
static PyObject *mul(PyObject *a,PyObject *b) {
#ifdef SYMCORE_RECEIVER
    if(!native_arg(a) || !native_arg(b)) Py_RETURN_NOTIMPLEMENTED;
#endif
    return guard([&] { return wrap(coerce(a)*coerce(b)); });
}
static PyObject *divide(PyObject *a,PyObject *b) {
#ifdef SYMCORE_RECEIVER
    if(!native_arg(a) || !native_arg(b)) Py_RETURN_NOTIMPLEMENTED;
    if(PyObject_TypeCheck(b,&expr_type) && (!native(b).scalar() || native(b).terms.empty()))return general("Div",a,b);
#endif
    return guard([&] { return wrap(sparse::divide(coerce(a),coerce(b))); });
}
static PyObject *minus(PyObject *a) {
    return guard([&] { return wrap(Polynomial{}-native(a)); });
}
static PyObject *power(PyObject *a,PyObject *b,PyObject *mod) {
    if (mod!=Py_None) Py_RETURN_NOTIMPLEMENTED;
    return guard([&] {
        #ifdef SYMCORE_RECEIVER
        if(!native_arg(a) || !native_arg(b))Py_RETURN_NOTIMPLEMENTED;
        if(!coerce(b).scalar())return general("Pow",a,b);
        #endif
        mpq_class n=coerce(b).number();
        #ifdef SYMCORE_RECEIVER
        if(n.get_den()!=1 || (n<0 && !coerce(a).scalar()))return general("Pow",a,b);
        #endif
        if (n.get_den()!=1 || !n.get_num().fits_slong_p())
            throw std::domain_error("expected an integer exponent");
        return wrap(sparse::power(coerce(a),n.get_num().get_si()));
    });
}

static PyObject *fixed(PyObject *self,PyObject *) { return Py_NewRef(self); }

static PyObject *derivative(PyObject *self,PyObject *args) {
    PyObject *v;
    long n=1;
    if (!PyArg_ParseTuple(args,"O|l",&v,&n)) return nullptr;
    return guard([&] {
        if (n<0 || static_cast<unsigned long>(n)>std::numeric_limits<unsigned>::max())
            throw std::domain_error("invalid derivative order");
        return wrap(native(self).derivative(native(v).variable(),n));
    });
}
static PyObject *substitute(PyObject *self,PyObject *args) {
    PyObject *v,*x=nullptr;
    if (!PyArg_UnpackTuple(args,"subs",1,2,&v,&x)) return nullptr;
    return guard([&] {
        if (x) return wrap(native(self).substitute(native(v).variable(),coerce(x)));
        if (!PyDict_Check(v)) throw std::domain_error("expected a substitution dictionary");
        Polynomial out=native(self);
        Py_ssize_t pos=0;
        PyObject *key,*value;
        while (PyDict_Next(v,&pos,&key,&value))
            out=out.substitute(native(key).variable(),coerce(value));
        return wrap(std::move(out));
    });
}
static PyObject *coefficient(PyObject *self,PyObject *args) {
    PyObject *v;
    long n=1;
    if (!PyArg_ParseTuple(args,"O|l",&v,&n)) return nullptr;
    return guard([&] {
        if (n<0 || static_cast<unsigned long>(n)>std::numeric_limits<unsigned>::max())
            return wrap(Polynomial{});
        return wrap(native(self).coefficient(native(v).variable(),n));
    });
}
static PyObject *parts(PyObject *self,PyObject *) {
    return guard([&] {
        const auto &p=native(self);
        mpz_class den=1;
        for (const auto &[key,coeff]:p.terms)
            mpz_lcm(den.get_mpz_t(),den.get_mpz_t(),mpq_denref(coeff.get_mpq_t()));
        Polynomial d=Polynomial::constant(den);
        Ref num(wrap(p*d),Py_DecRef);
        Ref divisor(wrap(std::move(d)),Py_DecRef);
        return PyTuple_Pack(2,num.get(),divisor.get());
    });
}
static PyObject *to_long(PyObject *self) {
    return guard([&] {
        mpq_class q=native(self).number();
        const auto digits=mpz_class(q).get_str();
        return PyLong_FromString(digits.c_str(),nullptr,10);
    });
}
static PyObject *as_text(PyObject *self) {
    return guard([&] { return PyUnicode_FromString(native(self).display().c_str()); });
}
static PyObject *is_integer(PyObject *self,void *) {
    return guard([&] {
        const auto &p=native(self);
        return PyBool_FromLong(p.scalar() && p.number().get_den()==1);
    });
}
static PyObject *compare(PyObject *a,PyObject *b,int op) {
    if ((!PyLong_Check(b) && !PyObject_TypeCheck(b,&expr_type)) || (op!=Py_EQ && op!=Py_NE))
        Py_RETURN_NOTIMPLEMENTED;
    return guard([&] {
        bool equal=coerce(a).terms==coerce(b).terms;
        return PyBool_FromLong(op==Py_EQ ? equal : !equal);
    });
}
static Py_hash_t hash_expr(PyObject *self) {
    // Matching Python integers must also have matching hashes.
    Ref flag(is_integer(self,nullptr),Py_DecRef);
    if (!flag) return -1;
    Ref value(flag.get()==Py_True ? to_long(self) : as_text(self),Py_DecRef);
    return value ? PyObject_Hash(value.get()) : -1;
}
#ifdef SYMCORE_TREE_API
#include "tree.hpp"
#endif
static PyMethodDef methods[]={
#ifdef SYMCORE_HYBRID
    {"_sympy_",legacy_expr,METH_NOARGS,nullptr},{"_symbol_record",record,METH_NOARGS,nullptr},
#endif
#ifdef SYMCORE_RECEIVER
    {"evalf",eval_digits,METH_VARARGS,nullptr},{"_eval_evalf",eval_bits,METH_O,nullptr},
#endif
    {"diff",derivative,METH_VARARGS,nullptr},{"subs",substitute,METH_VARARGS,nullptr},
    {"coeff",coefficient,METH_VARARGS,nullptr},{"expand",fixed,METH_NOARGS,nullptr},
    {"as_expr",fixed,METH_NOARGS,nullptr},{"as_numer_denom",parts,METH_NOARGS,nullptr},{nullptr}
};
static PyGetSetDef fields[]={
#ifdef SYMCORE_TREE_API
    {"args",tree_args,nullptr,nullptr,nullptr},{"func",tree_func,nullptr,nullptr,nullptr},
    {"name",symbol_name,nullptr,nullptr,nullptr},{"is_Symbol",symbol_flag,nullptr,nullptr,nullptr},
    {"is_Float",false_flag,nullptr,nullptr,nullptr},{"is_Rational",rational_flag,nullptr,nullptr,nullptr},
#endif
    {"is_Integer",is_integer,nullptr,nullptr,nullptr},{nullptr}};
static PyMethodDef api[]={
    {"Symbol",symbol,METH_O,nullptr},{"Integer",as_integer,METH_O,nullptr},
    {"Rational",rational,METH_VARARGS,nullptr},{nullptr}
};
static PyNumberMethods numbers={};
static PyModuleDef module={PyModuleDef_HEAD_INIT,"_symcore",nullptr,-1,api};

PyMODINIT_FUNC PyInit__symcore() {
    numbers.nb_add=add;
    numbers.nb_subtract=sub;
    numbers.nb_multiply=mul;
    numbers.nb_power=power;
    numbers.nb_true_divide=divide;
    numbers.nb_negative=minus;
    numbers.nb_int=to_long;
    expr_type.tp_name="_symcore.Expr";
    expr_type.tp_basicsize=sizeof(Expression);
    expr_type.tp_flags=Py_TPFLAGS_DEFAULT;
    expr_type.tp_dealloc=destroy;
    expr_type.tp_methods=methods;
    expr_type.tp_getset=fields;
    expr_type.tp_as_number=&numbers;
    expr_type.tp_richcompare=compare;
    expr_type.tp_hash=hash_expr;
    expr_type.tp_repr=as_text;
    if (PyType_Ready(&expr_type)<0) return nullptr;
    Ref m(PyModule_Create(&module),Py_DecRef);
    if (!m || PyModule_AddObjectRef(m.get(),"Expr",reinterpret_cast<PyObject *>(&expr_type))<0)
        return nullptr;
    return m.release();
}
