// CPython structural view of an expanded sparse polynomial.
#include <vector>

static bool variable_term(const Polynomial &p) {
    if (p.terms.size() != 1) return false;
    const auto &[powers, coeff] = *p.terms.begin();
    return coeff == 1 && powers.size() == 1 && powers.begin()->second == 1;
}

static const char *tree_head(const Polynomial &p) {
    if (p.scalar()) return p.number().get_den() == 1 ? "Integer" : "Rational";
    if (p.terms.size() > 1) return "Add";
    if (variable_term(p)) return "Symbol";
    const auto &[powers, coeff] = *p.terms.begin();
    return powers.size() == 1 && coeff == 1 ? "Pow" : "Mul";
}

static PyObject *tree_args(PyObject *self, void *) {
    return guard([&] {
        const auto &p = native(self);
        std::vector<Polynomial> children;
        if (!p.scalar() && !variable_term(p)) {
            if (p.terms.size() > 1) {
                for (const auto &term : p.terms) {
                    Polynomial child;
                    child.terms.insert(term);
                    children.push_back(std::move(child));
                }
            } else {
                const auto &[powers, coeff] = *p.terms.begin();
                if (coeff != 1) children.push_back(Polynomial::constant(coeff));
                for (const auto &[key, exp] : powers) {
                    if (powers.size() == 1 && coeff == 1) {
                        children.push_back(Polynomial::symbol(key));
                        children.push_back(Polynomial::constant(exp));
                    } else {
                        Polynomial factor;
                        factor.terms[{{key,exp}}] = 1;
                        children.push_back(std::move(factor));
                    }
                }
            }
        }
        Ref result(PyTuple_New(children.size()),Py_DecRef);
        if (!result) throw PythonError();
        for (size_t i=0; i<children.size(); ++i)
            PyTuple_SET_ITEM(result.get(),i,wrap(std::move(children[i])));
        return result.release();
    });
}
static PyObject *symbol_name(PyObject *self,void *) {
    return guard([&]{
        const std::string key=native(self).variable();
        Ref mod(PyImport_ImportModule("json"),Py_DecRef);
        if (!mod) throw PythonError();
        Ref decoded(PyObject_CallMethod(mod.get(),"loads","s#",key.data(),static_cast<Py_ssize_t>(key.size())),Py_DecRef);
        if(!decoded) throw PythonError();
        return PyMapping_GetItemString(decoded.get(),"name");
    });
}
static PyObject *tree_func(PyObject *self,void *) {
    return guard([&]{
        Ref mod(PyImport_ImportModule("symcore"),Py_DecRef);
        if(!mod)throw PythonError();
        return PyObject_GetAttrString(mod.get(),tree_head(native(self)));
    });
}
static PyObject *false_flag(PyObject *,void *){Py_RETURN_FALSE;}
static PyObject *symbol_flag(PyObject *p,void *){return guard([&]{return PyBool_FromLong(variable_term(native(p)));});}
static PyObject *rational_flag(PyObject *p,void *){return guard([&]{return PyBool_FromLong(native(p).scalar());});}
