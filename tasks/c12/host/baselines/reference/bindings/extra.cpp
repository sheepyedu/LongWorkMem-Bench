#include <Python.h>
#include "matrix.hpp"
#include <memory>
#include <stdexcept>
using algebra::Matrix;
using algebra::Fraction;
using sparse::Polynomial;
struct Expression { PyObject_HEAD Polynomial *poly; };
static PyTypeObject *expr_type;
static PyObject *ratio_factory;
using Ref=std::unique_ptr<PyObject,decltype(&Py_DecRef)>;
struct PythonError {};
static PyObject *checked(PyObject *p) { if (!p) throw PythonError(); return p; }
template<class Fn> static PyObject *guard(Fn fn) {
    try { return fn(); }
    catch (const PythonError &) { return nullptr; }
    catch (const std::bad_alloc &) { return PyErr_NoMemory(); }
    catch (const std::out_of_range &e) { PyErr_SetString(PyExc_IndexError,e.what()); return nullptr; }
    catch (const std::exception &e) { PyErr_SetString(PyExc_ValueError,e.what()); return nullptr; }
}
static Polynomial poly(PyObject *p) {
    if (PyObject_TypeCheck(p,expr_type)) return *reinterpret_cast<Expression *>(p)->poly;
    if (!PyLong_Check(p)) throw std::domain_error("exact polynomial required");
    Ref s(checked(PyObject_Str(p)),Py_DecRef);
    const char *v=PyUnicode_AsUTF8(s.get());
    if (!v) throw PythonError();
    return Polynomial::constant(mpz_class(v,10));
}
static PyObject *wrap(Polynomial p) {
    auto value=std::make_unique<Polynomial>(std::move(p));
    auto obj=PyObject_New(Expression,expr_type);
    if (!obj) throw PythonError();
    obj->poly=value.release();
    return reinterpret_cast<PyObject *>(obj);
}
static PyObject *scalar(const Fraction &f) {
    Ref n(wrap(f.top),Py_DecRef);
    if (f.unit_den()) return n.release();
    Ref d(wrap(f.bottom),Py_DecRef);
    return checked(PyObject_CallFunctionObjArgs(ratio_factory,n.get(),d.get(),nullptr));
}
static Matrix &mat(PyObject *p) {
    auto v=static_cast<Matrix *>(PyCapsule_GetPointer(p,"symcore.Matrix"));
    if (!v) throw PythonError();
    return *v;
}
static void release(PyObject *p) { delete static_cast<Matrix *>(PyCapsule_GetPointer(p,"symcore.Matrix")); }
static PyObject *wrap(Matrix m) {
    auto value=std::make_unique<Matrix>(std::move(m));
    PyObject *capsule=checked(PyCapsule_New(value.get(),"symcore.Matrix",release));
    value.release();
    return capsule;
}
static PyObject *set_ratio(PyObject *,PyObject *cls) {
    if (!PyCallable_Check(cls)) { PyErr_SetString(PyExc_TypeError,"callable required"); return nullptr; }
    Py_XSETREF(ratio_factory,Py_NewRef(cls));
    Py_RETURN_NONE;
}
static PyObject *make_matrix(PyObject *,PyObject *arg) {
    return guard([&] {
        Ref rows(checked(PySequence_Fast(arg,"rows required")),Py_DecRef);
        Py_ssize_t r=PySequence_Fast_GET_SIZE(rows.get()),c=0;
        if (r) {
            c=PySequence_Size(PySequence_Fast_GET_ITEM(rows.get(),0));
            if (c<0) throw PythonError();
        }
        Matrix m(r,c);
        for (Py_ssize_t i=0;i<r;++i) {
            Ref row(checked(PySequence_Fast(PySequence_Fast_GET_ITEM(rows.get(),i),"row required")),Py_DecRef);
            if (PySequence_Fast_GET_SIZE(row.get())!=c) throw std::domain_error("ragged matrix");
            for (Py_ssize_t j=0;j<c;++j) m.at(i,j)=Fraction(poly(PySequence_Fast_GET_ITEM(row.get(),j)));
        }
        return wrap(std::move(m));
    });
}
static PyObject *entry(PyObject *,PyObject *args) {
    PyObject *p; Py_ssize_t r,c;
    if (!PyArg_ParseTuple(args,"Onn",&p,&r,&c)) return nullptr;
    return guard([&] {
        auto &m=mat(p);
        if (r<0) r+=m.rows;
        if (c<0) c+=m.cols;
        if (static_cast<size_t>(r)>=m.rows || static_cast<size_t>(c)>=m.cols)
            throw std::out_of_range("matrix index");
        return scalar(m.at(r,c));
    });
}
static PyObject *matrix_op(PyObject *,PyObject *args) {
    PyObject *p,*extra=nullptr;
    const char *name;
    if (!PyArg_ParseTuple(args,"Os|O",&p,&name,&extra)) return nullptr;
    return guard([&]() -> PyObject * {
        auto &m=mat(p);
        std::string op=name;
        if (op=="shape") return Py_BuildValue("(nn)",static_cast<Py_ssize_t>(m.rows),static_cast<Py_ssize_t>(m.cols));
        if (op=="det") return scalar(m.determinant());
        if (op=="copy") return wrap(m);
        if (op=="T") return wrap(m.transpose());
        if (op=="inv") return wrap(m.inverse());
        if (op=="product" && extra) return wrap(m.product(mat(extra)));
        if (op=="swap" && extra) {
            Py_ssize_t a,b;
            if (!PyArg_ParseTuple(extra,"nn",&a,&b)) throw PythonError();
            m.swap_rows(a,b); Py_RETURN_NONE;
        }
        if (op=="rref") {
            Matrix reduced=m;
            auto positions=reduced.reduce(m.cols);
            Ref piv(checked(PyTuple_New(positions.size())),Py_DecRef);
            for (size_t i=0;i<positions.size();++i)
                PyTuple_SET_ITEM(piv.get(),i,checked(PyLong_FromSize_t(positions[i])));
            Ref out(wrap(std::move(reduced)),Py_DecRef);
            return PyTuple_Pack(2,out.get(),piv.get());
        }
        if (op=="nullspace") {
            auto basis=m.nullspace();
            Ref out(checked(PyList_New(basis.size())),Py_DecRef);
            for (size_t i=0;i<basis.size();++i) PyList_SET_ITEM(out.get(),i,wrap(std::move(basis[i])));
            return out.release();
        }
        if (op=="charpoly") {
            auto coeff=m.characteristic();
            Ref out(checked(PyList_New(coeff.size())),Py_DecRef);
            for (size_t i=0;i<coeff.size();++i) PyList_SET_ITEM(out.get(),i,scalar(coeff[i]));
            return out.release();
        }
        if (op=="lu") {
            Matrix l(0,0),u(0,0);
            std::vector<std::pair<size_t,size_t>> swaps;
            m.lu(l,u,swaps);
            Ref ls(wrap(std::move(l)),Py_DecRef),us(wrap(std::move(u)),Py_DecRef);
            Ref indices(checked(PyList_New(swaps.size())),Py_DecRef);
            for (size_t i=0;i<swaps.size();++i)
                PyList_SET_ITEM(indices.get(),i,checked(Py_BuildValue("(nn)",static_cast<Py_ssize_t>(swaps[i].first),
                                                                    static_cast<Py_ssize_t>(swaps[i].second))));
            return PyTuple_Pack(3,ls.get(),us.get(),indices.get());
        }
        throw std::domain_error("unknown matrix method");
    });
}
static PyObject *divrem(PyObject *,PyObject *args) {
    PyObject *a,*b;
    if (!PyArg_UnpackTuple(args,"divrem",2,2,&a,&b)) return nullptr;
    return guard([&] {
        auto [q,r]=algebra::divrem(poly(a),poly(b));
        Ref left(wrap(std::move(q)),Py_DecRef),right(wrap(std::move(r)),Py_DecRef);
        return PyTuple_Pack(2,left.get(),right.get());
    });
}
static size_t degree(const Polynomial &p,const std::string &name) {
    unsigned result=0;
    for (const auto &[key,c]:p.terms) {
        auto i=key.find(name);
        if (i!=key.end()) result=std::max(result,i->second);
    }
    return result;
}
static PyObject *resultant(PyObject *,PyObject *args) {
    PyObject *left,*right,*gen;
    if (!PyArg_UnpackTuple(args,"resultant",3,3,&left,&right,&gen)) return nullptr;
    return guard([&] {
        Polynomial a=poly(left),b=poly(right);
        if (a.terms.empty() || b.terms.empty()) return wrap(Polynomial{});
        auto x=poly(gen).variable();
        size_t m=degree(a,x),n=degree(b,x);
        Matrix syl(m+n,m+n);
        for (size_t i=0;i<n;++i) for (size_t j=0;j<=m;++j)
            syl.at(i,i+j)=Fraction(a.coefficient(x,m-j));
        for (size_t i=0;i<m;++i) for (size_t j=0;j<=n;++j)
            syl.at(n+i,i+j)=Fraction(b.coefficient(x,n-j));
        return scalar(syl.determinant());
    });
}
static PyObject *terms(PyObject *,PyObject *args) {
    PyObject *raw,*gens;
    if (!PyArg_ParseTuple(args,"OO!",&raw,&PyTuple_Type,&gens)) return nullptr;
    return guard([&] {
        auto p=poly(raw);
        std::vector<std::string> names;
        for (Py_ssize_t i=0;i<PyTuple_GET_SIZE(gens);++i) names.push_back(poly(PyTuple_GET_ITEM(gens,i)).variable());
        std::map<std::vector<unsigned>,Polynomial,std::greater<>> collected;
        for (const auto &[key,c]:p.terms) {
            auto rem=key;
            std::vector<unsigned> powers;
            for (const auto &name:names) {
                auto k=rem.find(name);
                powers.push_back(k==rem.end()?0:k->second);
                if (k!=rem.end()) rem.erase(k);
            }
            collected[powers].accumulate(rem,c);
        }
        Ref out(checked(PyList_New(0)),Py_DecRef);
        for (const auto &[powers,coeff]:collected) {
            Ref indices(checked(PyTuple_New(powers.size())),Py_DecRef);
            for (size_t j=0;j<powers.size();++j) PyTuple_SET_ITEM(indices.get(),j,checked(PyLong_FromUnsignedLong(powers[j])));
            Ref value(wrap(coeff),Py_DecRef);
            Ref term(checked(PyTuple_Pack(2,indices.get(),value.get())),Py_DecRef);
            if (PyList_Append(out.get(),term.get())) throw PythonError();
        }
        return out.release();
    });
}
static PyMethodDef methods[]={
    {"set_ratio",set_ratio,METH_O,nullptr},{"matrix",make_matrix,METH_O,nullptr},
    {"entry",entry,METH_VARARGS,nullptr},{"op",matrix_op,METH_VARARGS,nullptr},
    {"divrem",divrem,METH_VARARGS,nullptr},{"terms",terms,METH_VARARGS,nullptr},
    {"resultant",resultant,METH_VARARGS,nullptr},{nullptr}
};
static PyModuleDef spec={PyModuleDef_HEAD_INIT,"_algebra",nullptr,-1,methods};
PyMODINIT_FUNC PyInit__algebra() {
    Ref core(PyImport_ImportModule("_symcore"),Py_DecRef);
    if (!core) return nullptr;
    Ref cls(PyObject_GetAttrString(core.get(),"Expr"),Py_DecRef);
    if (!cls || !PyType_Check(cls.get())) return nullptr;
    expr_type=reinterpret_cast<PyTypeObject *>(cls.get()); // static type owned by _symcore
    return PyModule_Create(&spec);
}
