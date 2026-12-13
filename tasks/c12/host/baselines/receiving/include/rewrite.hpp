// Public tree view uses Add, Mul and Pow for subtraction, division and radicals.
static PyObject *structural_args(PyObject *p,void *){
    return guard([&]{
        auto node=term(p);auto children=node->args;auto n=PyTuple_GET_SIZE(children);
        Ref result(checked(PyTuple_New(node->head=="sqrt"?2:n)),Py_DecRef);
        for(Py_ssize_t i=0;i<n;++i){
            auto v=PyTuple_GET_ITEM(children,i);
            Ref child(PyLong_Check(v)?wrap_poly(polynomial(v)):Py_NewRef(v),Py_DecRef);
            if(i==1 && (node->head=="Sub" || node->head=="Div")){
                Ref minus(wrap_poly(Polynomial::constant(-1)),Py_DecRef);
                Ref args(checked(node->head=="Sub"?PyTuple_Pack(2,minus.get(),child.get()):PyTuple_Pack(2,child.get(),minus.get())),Py_DecRef);
                child.reset(make(node->head=="Sub"?"Mul":"Pow",args.get()));
            }
            PyTuple_SET_ITEM(result.get(),i,child.release());
        }
        if(node->head=="sqrt")PyTuple_SET_ITEM(result.get(),1,wrap_poly(Polynomial::constant(mpq_class(1,2))));
        return result.release();
    });
}
static PyObject *structural_func(PyObject *p,void *){
    auto &op=term(p)->head;
    const char *name=op=="Div"?"Mul":op=="Sub"?"Add":op=="sqrt"?"Pow":op.c_str();
    Ref module(PyImport_ImportModule("symcore"),Py_DecRef);
    return module?PyObject_GetAttrString(module.get(),name):nullptr;
}
static bool equal(PyObject *a,PyObject *b){
    int result=PyObject_RichCompareBool(a,b,Py_EQ);if(result<0)throw Pending();return result==1;
}
static Value *squared_trig(PyObject *p){
    if(!tag(p,"Pow"))return nullptr;
    auto args=term(p)->args;
    mpq_class e;
    if(!number(PyTuple_GET_ITEM(args,1),e) || e!=2)return nullptr;
    auto child=term(PyTuple_GET_ITEM(args,0));
    return child && (child->head=="cos" || child->head=="sin")?child:nullptr;
}
static PyObject *symbolic(const char *head,PyObject *a,PyObject *b){
    Ref pair(checked(PyTuple_Pack(2,a,b)),Py_DecRef);return make(head,pair.get());
}
static PyObject *rewrite(PyObject *p){
    auto t=term(p);
    if(!t || PyTuple_GET_SIZE(t->args)==0)return Py_NewRef(p);
    if(Py_EnterRecursiveCall(" while simplifying"))throw Pending();
    struct Leave{~Leave(){Py_LeaveRecursiveCall();}} leave;
    const auto n=PyTuple_GET_SIZE(t->args);const auto &op=t->head;
    Ref args(checked(PyTuple_New(n)),Py_DecRef);
    for(Py_ssize_t i=0;i<n;++i)PyTuple_SET_ITEM(args.get(),i,rewrite(PyTuple_GET_ITEM(t->args,i)));
    auto a=PyTuple_GET_ITEM(args.get(),0);
    auto b=n>1?PyTuple_GET_ITEM(args.get(),1):nullptr;
    mpq_class x,y;
    if(op=="Add" && n==2){
        auto left=squared_trig(a),right=squared_trig(b);
        if(left && right && left->head!=right->head && equal(left->args,right->args))return wrap_poly(Polynomial::constant(1));
    }
    if(op=="Sub" && number(a,x) && x==1){
        if(auto trig=squared_trig(b)){
            Ref other(make(trig->head=="sin"?"cos":"sin",trig->args),Py_DecRef);
            Ref two(wrap_poly(Polynomial::constant(2)),Py_DecRef);
            return symbolic("Pow",other.get(),two.get());
        }
    }
    if(op=="Sub" && number(b,y) && y==0)return Py_NewRef(a);
    if(op=="Div" && equal(a,b))return wrap_poly(Polynomial::constant(1));
    if(op=="Mul" && n>=2){
        PyObject *base=nullptr;Ref exponent(wrap_poly(Polynomial{}),Py_DecRef);
        bool same=true;
        for(Py_ssize_t i=0;i<n;++i){
            auto v=PyTuple_GET_ITEM(args.get(),i);
            if(!tag(v,"Pow")){same=false;break;}
            auto factors=term(v)->args;
            if(base && !equal(base,PyTuple_GET_ITEM(factors,0))){same=false;break;}
            base=PyTuple_GET_ITEM(factors,0);
            exponent.reset(checked(PyNumber_Add(exponent.get(),PyTuple_GET_ITEM(factors,1))));
        }
        if(same && base && fact(base,"positive")==true)return checked(PyNumber_Power(base,exponent.get(),Py_None));
    }
    if(op=="Div" && tag(b,"Add") && PyTuple_GET_SIZE(term(b)->args)==2){
        auto u=PyTuple_GET_ITEM(term(b)->args,0),v=PyTuple_GET_ITEM(term(b)->args,1);
        if(tag(u,"sqrt"))std::swap(u,v);
        mpq_class q;
        if(number(u,x) && tag(v,"sqrt") && number(PyTuple_GET_ITEM(term(v)->args,0),q) && q!=x*x){
            Ref top(checked(PyNumber_Subtract(u,v)),Py_DecRef),scale(wrap_poly(Polynomial::constant(x*x-q)),Py_DecRef);
            Ref numerator(checked(PyNumber_Multiply(a,top.get())),Py_DecRef);
            return checked(PyNumber_TrueDivide(numerator.get(),scale.get()));
        }
    }
    Ref value(operation(op.c_str(),args.get()),Py_DecRef);
    if(tag(value.get(),"Add") || tag(value.get(),"Sub") || tag(value.get(),"Div") || tag(value.get(),"Mul")){
        if(auto result=cancelled(nullptr,value.get()))return result;
        if(PyErr_Occurred()){
            if(!PyErr_ExceptionMatches(PyExc_ValueError))throw Pending();
            PyErr_Clear();
        }
    }
    return value.release();
}
static PyObject *simplified(PyObject *,PyObject *p){return guard([&]{return rewrite(p);});}
static PyObject *collect_terms(PyObject *,PyObject *input){
    PyObject *p,*v;
    if(!PyArg_ParseTuple(input,"OO",&p,&v))return nullptr;
    return guard([&]{
        auto f=polynomial(p),x=polynomial(v);
        auto key=x.variable();auto d=variable_degree(f,key);
        Ref items(checked(PyList_New(0)),Py_DecRef);
        for(unsigned i=0;i<=d;++i){
            auto c=f.coefficient(key,i);
            if(c.terms.empty())continue;
            Ref coef(wrap_poly(c),Py_DecRef);
            if(i && !(c.scalar() && c.number()==1)){
                Ref power(wrap_poly(sparse::power(x,i)),Py_DecRef);
                coef.reset(symbolic("Mul",coef.get(),power.get()));
            }else if(i)coef.reset(wrap_poly(sparse::power(x,i)));
            if(PyList_Append(items.get(),coef.get()))throw Pending();
        }
        if(PyList_GET_SIZE(items.get())<2)return Py_NewRef(p);
        Ref args(checked(PyList_AsTuple(items.get())),Py_DecRef);return make("Add",args.get());
    });
}
