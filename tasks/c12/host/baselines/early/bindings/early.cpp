#include <Python.h>
#include "poly_gcd.hpp"
#include <optional>
#include <memory>
#include <string>
#include <stdexcept>
namespace {
using sparse::Polynomial;
using Ref=std::unique_ptr<PyObject,decltype(&Py_DecRef)>;
struct Expression {PyObject_HEAD Polynomial *poly;};
struct Pending {};
static PyTypeObject *type;
static PyObject *get_facts;
static PyObject *checked(PyObject *p){if(!p)throw Pending();return p;}
template<class F> PyObject *guard(F f){
    try{return f();}catch(const Pending&){return nullptr;}catch(const std::bad_alloc&){return PyErr_NoMemory();}
    catch(const std::exception &e){PyErr_SetString(PyExc_ValueError,e.what());return nullptr;}
}
static Polynomial polynomial(PyObject *p){
    if(PyObject_TypeCheck(p,type))return *reinterpret_cast<Expression *>(p)->poly;
    if(!PyLong_Check(p))throw std::domain_error("expected an exact polynomial");
    Ref s(checked(PyObject_Str(p)),Py_DecRef);const char *value=PyUnicode_AsUTF8(s.get());if(!value)throw Pending();
    return Polynomial::constant(mpz_class(value));
}
static PyObject *wrap_poly(Polynomial value){
    auto v=std::make_unique<Polynomial>(std::move(value));
    auto p=PyObject_New(Expression,type);
    if(!p)throw Pending();p->poly=v.release();return reinterpret_cast<PyObject *>(p);
}
static bool number(PyObject *p,mpq_class &q){
    if(!PyLong_Check(p) && !PyObject_TypeCheck(p,type))return false;
    auto v=polynomial(p);if(!v.scalar())return false;q=v.number();return true;
}
#include "scalar_facts.hpp"
static PyObject *ask(PyObject *,PyObject *input){
    const char *key;PyObject *p;
    if(!PyArg_ParseTuple(input,"sO",&key,&p))return nullptr;
    return guard([&]{auto value=polynomial_fact(polynomial(p),key);return value?PyBool_FromLong(*value):Py_NewRef(Py_None);});
}
static PyObject *gcd(PyObject *,PyObject *input){
    PyObject *a,*b;
    if(!PyArg_ParseTuple(input,"OO",&a,&b))return nullptr;
    return guard([&]{return wrap_poly(algebra::gcd(polynomial(a),polynomial(b)));});
}
static PyObject *configure(PyObject *,PyObject *fn){
    if(!PyCallable_Check(fn)){PyErr_SetString(PyExc_TypeError,"expected codec");return nullptr;}
    Py_XSETREF(get_facts,Py_NewRef(fn));Py_RETURN_NONE;
}
static PyObject *sub_args(PyObject *items,PyObject *args){
    Ref out(checked(PyTuple_New(PyTuple_GET_SIZE(items))),Py_DecRef);
    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(items);++i){
        auto p=PyTuple_GET_ITEM(items,i);
        Ref method(checked(PyObject_GetAttrString(p,"subs")),Py_DecRef);
        PyTuple_SET_ITEM(out.get(),i,checked(PyObject_CallObject(method.get(),args)));
    }
    return out.release();
}
#include "plugins.hpp"
PyMethodDef funcs[]={{"gcd",gcd,METH_VARARGS,nullptr},{"ask",ask,METH_VARARGS,nullptr},{"configure",configure,METH_O,nullptr},
                     {"diff",plugin_diff,METH_VARARGS,nullptr},{"subs",plugin_sub,METH_VARARGS,nullptr},{"evalf",plugin_eval,METH_VARARGS,nullptr},{nullptr}};
PyModuleDef mod={PyModuleDef_HEAD_INIT,"_early",nullptr,-1,funcs};
}
PyMODINIT_FUNC PyInit__early(){
    Ref m(PyImport_ImportModule("_symcore"),Py_DecRef);
    if(!m)return nullptr;
    Ref cls(PyObject_GetAttrString(m.get(),"Expr"),Py_DecRef);if(!cls || !PyType_Check(cls.get()))return nullptr;
    type=reinterpret_cast<PyTypeObject *>(cls.get());
    return PyModule_Create(&mod);
}
