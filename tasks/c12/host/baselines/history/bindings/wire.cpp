#include <Python.h>
#include "scbin.hpp"
#include <memory>
#include <stdexcept>

namespace {
using wire::Writer;
using wire::View;
using sparse::Polynomial;
using Ref=std::unique_ptr<PyObject,decltype(&Py_DecRef)>;
using Values=std::map<std::string,Polynomial>;
struct Expression { PyObject_HEAD Polynomial *poly; };
struct PythonError {};
PyTypeObject *expression_type;
PyObject *encode_symbol=nullptr,*decode_symbol=nullptr;
PyObject *checked(PyObject *p) { if (!p) throw PythonError(); return p; }
template<class Fn> PyObject *guard(Fn fn) {
    try { return fn(); }
    catch (const PythonError &) { return nullptr; }
    catch (const std::bad_alloc &) { return PyErr_NoMemory(); }
    catch (const std::exception &exc) { PyErr_SetString(PyExc_ValueError,exc.what()); return nullptr; }
}
std::string convert(PyObject *callback,std::string_view value) {
    if (!callback) throw std::logic_error("missing symbol codec");
    Ref arg(checked(PyUnicode_DecodeUTF8(value.data(),value.size(),"strict")),Py_DecRef);
    Ref obj(checked(PyObject_CallOneArg(callback,arg.get())),Py_DecRef);
    Py_ssize_t len;
    const char *s=PyUnicode_AsUTF8AndSize(obj.get(),&len);
    if (!s) throw PythonError();
    return std::string(s,len);
}
Polynomial value(PyObject *obj) {
    if (PyObject_TypeCheck(obj,expression_type)) return *reinterpret_cast<Expression *>(obj)->poly;
    if (!PyLong_Check(obj)) throw std::invalid_argument("expected an exact expression");
    Ref s(checked(PyObject_Str(obj)),Py_DecRef);
    const char *digits=PyUnicode_AsUTF8(s.get());
    if (!digits) throw PythonError();
    return Polynomial::constant(mpz_class(digits));
}
PyObject *wrap(Polynomial p) {
    auto val=std::make_unique<Polynomial>(std::move(p));
    auto obj=PyObject_New(Expression,expression_type);
    if (!obj) throw PythonError();
    obj->poly=val.release();
    return reinterpret_cast<PyObject *>(obj);
}
PyObject *configure(PyObject *,PyObject *args) {
    PyObject *enc,*dec;
    if (!PyArg_UnpackTuple(args,"configure",2,2,&enc,&dec)) return nullptr;
    if (!PyCallable_Check(enc) || !PyCallable_Check(dec)) {
        PyErr_SetString(PyExc_TypeError,"expected two callable codecs"); return nullptr;
    }
    Py_XSETREF(encode_symbol,Py_NewRef(enc));
    Py_XSETREF(decode_symbol,Py_NewRef(dec));
    Py_RETURN_NONE;
}
uint32_t emit_poly(Writer &out,const Polynomial &p) {
    if (p.terms.empty()) return out.node("Integer","0");
    std::vector<uint32_t> sum;
    for (const auto &[monomial,c]:p.terms) {
        std::vector<uint32_t> product;
        if (c!=1 || monomial.empty())
            product.push_back(out.node(c.get_den()==1?"Integer":"Rational",c.get_str()));
        for (const auto &[name,n]:monomial) {
            uint32_t v=out.node("Symbol",convert(encode_symbol,name));
            if (n!=1) v=out.node("Pow","",{v,out.node("Integer",std::to_string(n))});
            product.push_back(v);
        }
        sum.push_back(product.size()==1?product.front():out.node("Mul","",std::move(product)));
    }
    return sum.size()==1?sum.front():out.node("Add","",std::move(sum));
}
PyObject *dump(PyObject *,PyObject *args) {
    PyObject *obj;
    const char *path;
    if (!PyArg_ParseTuple(args,"Os",&obj,&path)) return nullptr;
    return guard([&]() -> PyObject * {
        Writer w;
        if (PyCapsule_IsValid(obj,"symcore.Matrix")) {
            const auto *m=static_cast<algebra::Matrix *>(PyCapsule_GetPointer(obj,"symcore.Matrix"));
            std::vector<uint32_t> children;
            for (const auto &f:m->data) {
                uint32_t k=emit_poly(w,f.top);
                if (!f.unit_den()) {
                    uint32_t den=emit_poly(w,f.bottom);
                    k=w.node("Mul","",{k,w.node("Pow","",{den,w.node("Integer","-1")})});
                }
                children.push_back(k);
            }
            w.node("Matrix",std::to_string(m->rows)+","+std::to_string(m->cols),std::move(children));
        } else {
            emit_poly(w,value(obj));
        }
        w.save(path);
        Py_RETURN_NONE;
    });
}
void close_view(PyObject *p) { delete static_cast<View *>(PyCapsule_GetPointer(p,"symcore.Wire")); }
View &view(PyObject *p) {
    auto ptr=static_cast<View *>(PyCapsule_GetPointer(p,"symcore.Wire"));
    if (!ptr) throw PythonError();
    return *ptr;
}
PyObject *open_file(PyObject *,PyObject *arg) {
    const char *path=PyUnicode_AsUTF8(arg);
    if (!path) return nullptr;
    return guard([&] {
        auto ptr=std::make_unique<View>(path);
        auto obj=checked(PyCapsule_New(ptr.get(),"symcore.Wire",close_view));
        ptr.release(); return obj;
    });
}
PyObject *shape(PyObject *,PyObject *p) {
    return guard([&]() -> PyObject * {
        auto &v=view(p);
        if (v.record(v.root()).head!="Matrix") Py_RETURN_NONE;
        auto [r,c]=v.shape();
        return Py_BuildValue("(nn)",static_cast<Py_ssize_t>(r),static_cast<Py_ssize_t>(c));
    });
}
Values substitutions(PyObject *dict) {
    Values result;
    Py_ssize_t pos=0;
    PyObject *key,*val;
    while (PyDict_Next(dict,&pos,&key,&val)) result.emplace(value(key).variable(),value(val));
    return result;
}
Polynomial scalar(const View &v,const wire::Record &r,const Values &values,
                  const std::vector<Polynomial> &done) {
    if (r.head=="Integer" || r.head=="Rational") {
        mpq_class q(std::string(r.payload),10);
        if (!r.count && q.get_den()!=0) return Polynomial::constant(q);
        throw std::invalid_argument("invalid numeric atom");
    }
    if (r.head=="Symbol" && !r.count) {
        auto name=convert(decode_symbol,r.payload);
        auto pos=values.find(name);
        return pos==values.end()?Polynomial::symbol(name):pos->second;
    }
    if ((r.head=="Add" || r.head=="Mul") && r.count) {
        Polynomial p=done[v.child(r,0)];
        for (uint32_t i=1;i<r.count;++i) {
            auto &next=done[v.child(r,i)];
            p=r.head=="Mul"?p*next:std::move(p)+next;
        }
        return p;
    }
    if (r.head=="Pow" && r.count==2) {
        auto n=done[v.child(r,1)].number();
        if (n.get_den()!=1 || !n.get_num().fits_slong_p()) throw std::domain_error("unsupported exponent");
        return sparse::power(done[v.child(r,0)],n.get_num().get_si());
    }
    throw std::domain_error("unsupported scalar record");
}
PyObject *evaluate(PyObject *,PyObject *args) {
    PyObject *p,*dict;
    Py_ssize_t index;
    if (!PyArg_ParseTuple(args,"OnO!",&p,&index,&PyDict_Type,&dict)) return nullptr;
    return guard([&] {
        auto &v=view(p);
        auto root=v.record(v.root());
        auto last=v.root();
        bool matrix=root.head=="Matrix";
        if (matrix && index>=0) {
            if (static_cast<size_t>(index)>=root.count) throw std::out_of_range("matrix entry index");
            last=v.child(root,static_cast<uint32_t>(index));
        }
        auto values=substitutions(dict);
        std::vector<Polynomial> done;
        done.reserve(size_t(last)+1);
        for (uint64_t i=0;i<=last;++i) {
            if (matrix && i==v.root()) break;
            done.push_back(scalar(v,v.record(i),values,done));
        }
        if (!matrix || index>=0) return wrap(std::move(done[last]));
        auto [r,c]=v.shape();
        auto m=std::make_unique<algebra::Matrix>(r,c);
        for (uint32_t j=0;j<root.count;++j) m->data[j]=algebra::Fraction(done[v.child(root,j)]);
        auto result=checked(PyCapsule_New(m.get(),"symcore.Matrix",[](PyObject *obj){
            delete static_cast<algebra::Matrix *>(PyCapsule_GetPointer(obj,"symcore.Matrix"));
        }));
        m.release();
        return result;
    });
}
PyObject *restore(PyObject *,PyObject *args) {
    PyObject *p,*receiver;
    if (!PyArg_ParseTuple(args,"OO",&p,&receiver)) return nullptr;
    return guard([&] {
        auto &v=view(p);
        Ref records(checked(PyList_New(0)),Py_DecRef);
        for (uint64_t i=0;i<=v.root();++i) {
            auto r=v.record(i);
            Ref children(checked(PyTuple_New(r.count)),Py_DecRef);
            for (uint32_t j=0;j<r.count;++j)
                PyTuple_SET_ITEM(children.get(),j,Py_NewRef(PyList_GET_ITEM(records.get(),v.child(r,j))));
            Ref head(checked(PyUnicode_DecodeUTF8(r.head.data(),r.head.size(),"strict")),Py_DecRef);
            Ref payload(checked(PyUnicode_DecodeUTF8(r.payload.data(),r.payload.size(),"strict")),Py_DecRef);
            Ref val(checked(PyObject_CallFunctionObjArgs(receiver,head.get(),payload.get(),children.get(),nullptr)),Py_DecRef);
            if (PyList_Append(records.get(),val.get())) throw PythonError();
        }
        return Py_NewRef(PyList_GET_ITEM(records.get(),v.root()));
    });
}
PyMethodDef methods[]={{"configure",configure,METH_VARARGS,nullptr},{"dump",dump,METH_VARARGS,nullptr},
                       {"open",open_file,METH_O,nullptr},{"shape",shape,METH_O,nullptr},
                       {"evaluate",evaluate,METH_VARARGS,nullptr},{"restore",restore,METH_VARARGS,nullptr},{nullptr}};
PyModuleDef spec={PyModuleDef_HEAD_INIT,"_wire",nullptr,-1,methods};
}
PyMODINIT_FUNC PyInit__wire() {
    Ref core(PyImport_ImportModule("_symcore"),Py_DecRef);
    if (!core) return nullptr;
    Ref cls(PyObject_GetAttrString(core.get(),"Expr"),Py_DecRef);
    if (!cls || !PyType_Check(cls.get())) return nullptr;
    expression_type=reinterpret_cast<PyTypeObject *>(cls.get());
    return PyModule_Create(&spec);
}
