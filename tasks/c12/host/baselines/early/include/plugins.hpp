// The owner is a Python subclass. Partial derivative, numeric evaluation
// and substitution stay reentrant, including the original exception object.
static PyObject *plugin_diff(PyObject *,PyObject *input) {
    PyObject *owner,*generator;
    if(!PyArg_ParseTuple(input,"OO",&owner,&generator))return nullptr;
    return guard([&] {
        Ref args(checked(PyObject_GetAttrString(owner,"args")),Py_DecRef);
        if(!PyTuple_Check(args.get()))throw std::domain_error("invalid plugin arguments");
        Ref total(wrap_poly({}),Py_DecRef);
        for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(args.get());++i){
            auto arg=PyTuple_GET_ITEM(args.get(),i);
            if(PyLong_Check(arg))continue;
            Ref derivative(checked(PyObject_CallMethod(arg,"diff","O",generator)),Py_DecRef);
            mpq_class k;
            if(number(derivative.get(),k) && k==0)continue;
            Ref partial(checked(PyObject_CallMethod(owner,"fdiff","n",i+1)),Py_DecRef);
            Ref summand(k==1?Py_NewRef(partial.get()):checked(PyNumber_Multiply(partial.get(),derivative.get())),Py_DecRef);
            if(number(total.get(),k) && k==0)total=std::move(summand);
            else total.reset(checked(PyNumber_Add(total.get(),summand.get())));
        }
        return total.release();
    });
}
static PyObject *plugin_sub(PyObject *,PyObject *input) {
    PyObject *owner,*sub;
    if(!PyArg_ParseTuple(input,"OO!",&owner,&PyTuple_Type,&sub))return nullptr;
    return guard([&]{
        Ref args(checked(PyObject_GetAttrString(owner,"args")),Py_DecRef);
        if(!PyTuple_Check(args.get()))throw std::domain_error("invalid plugin arguments");
        Ref vals(sub_args(args.get(),sub),Py_DecRef);
        return checked(PyObject_CallObject(reinterpret_cast<PyObject *>(Py_TYPE(owner)),vals.get()));
    });
}
static PyObject *plugin_eval(PyObject *,PyObject *input) {
    PyObject *owner;long digits;
    if(!PyArg_ParseTuple(input,"Ol",&owner,&digits))return nullptr;
    if(digits<1 || digits>250000){PyErr_SetString(PyExc_ValueError,"invalid decimal precision");return nullptr;}
    return PyObject_CallMethod(owner,"_eval_evalf","l",static_cast<long>(digits*3.321928094887363)+5);
}
