using calculus::Jet;
struct Axis {
    std::string name;
    mpq_class center;
    int sign;
    bool infinity;
    PyObject *small;
};
static Jet expand_at(PyObject *value,const Axis &axis,int end){
    if(value==axis.small){Jet small(end);small.add(1,1);return small;}
    mpq_class q;
    if(number(value,q))return calculus::constant(q,end);
    if(auto p=poly(value)){
        Jet h=calculus::constant(axis.center,end);
        h.add(axis.infinity?-1:1,axis.sign);
        Jet result(end);
        for(const auto &[vars,c]:p->terms){
            Jet m=calculus::constant(c,end);
            for(const auto &[name,e]:vars){
                if(name!=axis.name || axis.small)throw std::domain_error("nonconstant series coefficient");
                m=calculus::product(m,calculus::power(h,e));
            }
            result=calculus::sum(result,m);
        }
        return result;
    }
    auto t=term(value);
    if(!t || !PyTuple_GET_SIZE(t->args))throw std::domain_error("no expansion at this point");
    if(Py_EnterRecursiveCall(" while expanding an expression"))throw Pending();
    struct Leave{~Leave(){Py_LeaveRecursiveCall();}} leave;
    PyObject *first=PyTuple_GET_ITEM(t->args,0);
    const auto &op=t->head;
    if(op=="Sub" && axis.infinity && PyTuple_GET_SIZE(t->args)==2){
        auto a=term(first),b=term(PyTuple_GET_ITEM(t->args,1));
        if(a && b && a->head=="log" && b->head=="log"){
            auto f=expand_at(PyTuple_GET_ITEM(a->args,0),axis,end);
            auto g=expand_at(PyTuple_GET_ITEM(b->args,0),axis,end);
            if(!f.coefficients.empty() && !g.coefficients.empty() && f.at(f.leading())>0 && g.at(g.leading())>0)
                return calculus::logarithm(calculus::product(f,calculus::inverse(g)));
        }
    }
    Jet a=expand_at(first,axis,end);
    if(op=="exp" || op=="cos" || op=="sin")return calculus::analytic(op,a);
    if(op=="log")return calculus::logarithm(a);
    if(op=="sqrt")return calculus::square_root(a);
    for(Py_ssize_t i=1;i<PyTuple_GET_SIZE(t->args);++i){
        auto child=PyTuple_GET_ITEM(t->args,i);
        if(op=="Pow" && number(child,q) && q.get_den()==1 && q.get_num().fits_slong_p()){
            a=calculus::power(a,q.get_num().get_si());continue;
        }
        auto b=expand_at(child,axis,end);
        if(op=="Add" || op=="Sub")a=calculus::sum(a,b,op=="Add"?1:-1);
        else if(op=="Mul")a=calculus::product(a,b);
        else if(op=="Div")a=calculus::product(a,calculus::inverse(b));
        else throw std::domain_error("unsupported formal series");
    }
    return a;
}
static PyObject *coefficients(PyObject *,PyObject *args){
    PyObject *value,*generator,*center;
    int order;
    if(!PyArg_ParseTuple(args,"OOOi",&value,&generator,&center,&order))return nullptr;
    return guard([&]{
        mpq_class origin;
        if(!number(center,origin) || !poly(generator) || order<0 || order>512)throw std::domain_error("invalid expansion point or order");
        Axis axis{poly(generator)->variable(),origin,1,false,nullptr};
        for(int guard_digits=8;guard_digits<=512;guard_digits*=2){
            auto j=expand_at(value,axis,order+guard_digits);
            if(j.order<order)continue;
            Ref out(checked(PyDict_New()),Py_DecRef);
            for(const auto &[k,c]:j.coefficients){
                if(k>=order)break;
                Ref key(checked(PyLong_FromLong(k)),Py_DecRef),v(wrap_poly(Polynomial::constant(c)),Py_DecRef);
                if(PyDict_SetItem(out.get(),key.get(),v.get()))throw Pending();
            }
            return out.release();
        }
        throw std::domain_error("insufficient expansion precision");
    });
}
static bool goes_positive_infinite(PyObject *p,const Axis &axis){
    auto t=term(p);
    if(t && t->head=="exp")return goes_positive_infinite(PyTuple_GET_ITEM(t->args,0),axis);
    try{
        auto j=expand_at(p,axis,8);return j.leading()<0 && j.at(j.leading())>0;
    } catch(const std::domain_error&){return false;}
}
static void infinitesimals(PyObject *p,const Axis &axis,std::vector<PyObject *> &out){
    auto t=term(p);if(!t)return;
    if(Py_EnterRecursiveCall(" while comparing asymptotic scales"))throw Pending();
    struct Leave{~Leave(){Py_LeaveRecursiveCall();}} leave;
    if(t->head=="exp"){
        auto arg=PyTuple_GET_ITEM(t->args,0);
        Ref negative(checked(PyNumber_Negative(arg)),Py_DecRef);
        if(goes_positive_infinite(negative.get(),axis) &&
           std::find(out.begin(),out.end(),p)==out.end())out.push_back(p);
    }
    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(t->args);++i)infinitesimals(PyTuple_GET_ITEM(t->args,i),axis,out);
}
static PyObject *limit_value(PyObject *,PyObject *args){
    PyObject *expr,*variable,*center;const char *direction;
    if(!PyArg_ParseTuple(args,"OOOs",&expr,&variable,&center,&direction))return nullptr;
    return guard([&]{
        if(!poly(variable))throw std::domain_error("expected a generator");
        Axis axis{poly(variable)->variable(),0,std::string(direction)=="-"?-1:1,false,nullptr};
        if(auto c=term(center);c && (c->head=="oo" || c->head=="-oo")){
            axis.infinity=true;axis.sign=c->head=="oo"?1:-1;
        }else if(!number(center,axis.center))throw std::domain_error("unsupported limit point");
        std::vector<PyObject *> scales{nullptr};
        if(axis.infinity)infinitesimals(expr,axis,scales);
        for(auto scale:scales){
            axis.small=scale;
            try{
                auto series=expand_at(expr,axis,24);
                if(series.order<=0)continue;
                if(series.leading()<0){
                    Ref empty(checked(PyTuple_New(0)),Py_DecRef);
                    return make(series.at(series.leading())>0?"oo":"-oo",empty.get());
                }
                return wrap_poly(Polynomial::constant(series.at(0)));
            }catch(const std::domain_error&){continue;}
        }
        throw std::domain_error("could not establish an asymptotic scale");
    });
}
static PyObject *term_coefficient(PyObject *p,PyObject *args){
    PyObject *x;int n=1;
    if(!PyArg_ParseTuple(args,"O|i",&x,&n))return nullptr;
    return guard([&]{
        if(!poly(x) || n>512 || n < -512)throw std::domain_error("invalid coefficient");
        Axis axis{poly(x)->variable(),0,1,false,nullptr};
        auto j=expand_at(p,axis,std::max(16,n+16));
        return wrap_poly(Polynomial::constant(j.at(n)));
    });
}
