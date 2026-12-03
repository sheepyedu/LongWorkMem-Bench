// Symbolic nodes keep operations unevaluated until their operands are known.
// Evaluation uses one MPFR context throughout the tree.
static PyObject *atom(const char *head){
    Ref empty(checked(PyTuple_New(0)),Py_DecRef);
    return make(head,empty.get());
}
static bool tag(PyObject *p,const char *s){auto node=term(p);return node && node->head==s;}
static PyObject *special(const std::string &op,PyObject *a,PyObject *b){
    if(tag(a,"nan") || tag(b,"nan"))return atom("nan");
    mpq_class x,y;
    bool na=number(a,x),nb=number(b,y);
    auto infinity=[](PyObject *p){return tag(p,"oo")?1:tag(p,"-oo")?-1:0;};
    int i=infinity(a),j=infinity(b);
    if(op=="Sub" && i && i==j)return atom("nan");
    if(op=="Add" && (i || j)){
        if(i && j && i!=j)return atom("nan");
        return Py_NewRef(i?a:b);
    }
    if(op=="Sub" && i && nb)return Py_NewRef(a);
    if(op=="Mul" && ((i && nb) || (j && na))){
        mpq_class c=i?y:x;int sign=i?i:j;
        return c==0?atom("nan"):atom((sign<0)==(c<0)?"oo":"-oo");
    }
    if(op=="Div" && na && (j || tag(b,"zoo")))return wrap_poly(Polynomial{});
    if(op=="Div" && na && nb && y==0)return atom(x==0?"nan":"zoo");
    if(op=="Add" && tag(a,"zoo") && tag(b,"zoo"))return atom("nan");
    if(op=="Mul" && (tag(a,"zoo") || tag(b,"zoo")) && (na || nb))
        return atom((na?x:y)==0?"nan":"zoo");
    if(op=="Pow" && tag(a,"I") && nb && y.get_den()==1){
        unsigned exponent=mpz_fdiv_ui(mpq_numref(y.get_mpq_t()),4);
        if(exponent==0 || exponent==2)return wrap_poly(Polynomial::constant(exponent==0?1:-1));
        if(exponent==1)return atom("I");
    }
    if(op=="Div" && tag(b,"I") && tag(a,"I"))return wrap_poly(Polynomial::constant(1));
    if(op=="Div" && tag(b,"I") && tag(a,"Mul")){
        auto factors=term(a)->args;
        if(PyTuple_GET_SIZE(factors)==2 && tag(PyTuple_GET_ITEM(factors,1),"I"))
            return Py_NewRef(PyTuple_GET_ITEM(factors,0));
    }
    if((op=="Mul" || op=="Div") && a==b && tag(a,"I"))
        return wrap_poly(Polynomial::constant(op=="Mul"?-1:1));
    return nullptr;
}
static PyObject *operation(const char *op,PyObject *args) {
    auto n=PyTuple_GET_SIZE(args);
    if(n==2){
        auto a=PyTuple_GET_ITEM(args,0),b=PyTuple_GET_ITEM(args,1);
        if(auto result=special(op,a,b))return result;
        mpq_class x,y;
        if(std::string(op)!="Add" && (tag(a,"Float") || tag(b,"Float")) && number(a,x) && number(b,y)){
            long bits=std::max(tag(a,"Float")?term(a)->precision:0L,tag(b,"Float")?term(b)->precision:0L);
            if(std::string(op)=="Sub")return rounded(x-y,bits);
            if(std::string(op)=="Mul")return rounded(x*y,bits);
            if(std::string(op)=="Div" && y!=0)return rounded(x/y,bits);
        }
    }
    if (std::string(op)=="Add") return add(args);
    if(n==2) {
        PyObject *a=PyTuple_GET_ITEM(args,0),*b=PyTuple_GET_ITEM(args,1);
        mpq_class x,y;
        bool scalar_a=number(a,x), scalar_b=number(b,y);
        if(std::string(op)=="Mul" && scalar_a && x==1) return Py_NewRef(b);
        if(std::string(op)=="Mul" && scalar_b && y==1) return Py_NewRef(a);
        if(std::string(op)=="Pow" && scalar_b && y==1) return Py_NewRef(a);
        if(std::string(op)=="Pow" && scalar_b && y==0 && !(scalar_a && x==0))
            return wrap_poly(Polynomial::constant(1));
        if(scalar_a && scalar_b && !term(a) && !term(b)) {
            if(std::string(op)=="Mul") return wrap_poly(Polynomial::constant(x*y));
            if(std::string(op)=="Div" && y!=0) return wrap_poly(Polynomial::constant(x/y));
            if(std::string(op)=="Sub") return wrap_poly(Polynomial::constant(x-y));
            if(std::string(op)=="Pow" && y.get_den()==1 && y.get_num().fits_slong_p() && !(x==0 && y<0))
                return wrap_poly(sparse::power(Polynomial::constant(x),y.get_num().get_si()));
        }
        if(std::string(op)=="Div" && poly(a) && poly(b) && !poly(b)->terms.empty()){
            auto [q,r]=algebra::divrem(*poly(a),*poly(b));
            if(r.terms.empty())return wrap_poly(std::move(q));
        }
    }
    return make(op,args);
}
static PyObject *binary(const char *op,PyObject *a,PyObject *b) {
    return guard([&] {
        Ref args(checked(PyTuple_Pack(2,a,b)),Py_DecRef);
        return operation(op,args.get());
    });
}
static PyObject *sum_nodes(PyObject *a,PyObject *b){return binary("Add",a,b);}
static PyObject *sub_nodes(PyObject *a,PyObject *b){return binary("Sub",a,b);}
static PyObject *mul_nodes(PyObject *a,PyObject *b){return binary("Mul",a,b);}
static PyObject *div_nodes(PyObject *a,PyObject *b){return binary("Div",a,b);}
static PyObject *pow_nodes(PyObject *a,PyObject *b,PyObject *mod) {
    if(mod!=Py_None)Py_RETURN_NOTIMPLEMENTED;
    return binary("Pow",a,b);
}
static PyObject *negative_node(PyObject *a){
    return guard([&] {
        auto v=term(a);
        if(v && (v->head=="oo" || v->head=="-oo"))return make(v->head=="oo"?"-oo":"oo",v->args);
        if(v && v->head=="Mul" && PyTuple_GET_SIZE(v->args)==2){
            mpq_class c;
            if(number(PyTuple_GET_ITEM(v->args,0),c) && c==-1)return Py_NewRef(PyTuple_GET_ITEM(v->args,1));
        }
        Ref minus(checked(PyLong_FromLong(-1)),Py_DecRef);
        return binary("Mul",minus.get(),a);
    });
}
static PyObject *fallback(PyObject *,PyObject *args) {
    const char *op; PyObject *a,*b;
    if(!PyArg_ParseTuple(args,"sOO",&op,&a,&b))return nullptr;
    return binary(op,a,b);
}
static void evaluate_real(mpfr_t dest,PyObject *p,long bits) {
    mpq_class q;
    if(number(p,q)){mpfr_set_q(dest,q.get_mpq_t(),MPFR_RNDN);return;}
    auto t=term(p);
    if(!t)throw std::domain_error("a closed real expression is required");
    if(Py_EnterRecursiveCall(" while evaluating a real expression"))throw Pending();
    struct Leave {~Leave(){Py_LeaveRecursiveCall();}} leave;
    const auto n=PyTuple_GET_SIZE(t->args);
    const auto &op=t->head;
    if(op=="pi"){mpfr_const_pi(dest,MPFR_RNDN);return;}
    if(n<1)throw std::domain_error("not a real finite value");
    evaluate_real(dest,PyTuple_GET_ITEM(t->args,0),bits);
    if(n==1){
        if(op=="log")mpfr_log(dest,dest,MPFR_RNDN);
        else if(op=="sin")mpfr_sin(dest,dest,MPFR_RNDN);
        else if(op=="cos")mpfr_cos(dest,dest,MPFR_RNDN);
        else if(op=="exp")mpfr_exp(dest,dest,MPFR_RNDN);
        else if(op=="sqrt")mpfr_sqrt(dest,dest,MPFR_RNDN);
        else throw std::domain_error("unknown unary function");
    } else {
        Real other(bits);
        for(Py_ssize_t i=1;i<n;++i){
            evaluate_real(other.v,PyTuple_GET_ITEM(t->args,i),bits);
            if(op=="Add")mpfr_add(dest,dest,other.v,MPFR_RNDN);
            else if(op=="Sub")mpfr_sub(dest,dest,other.v,MPFR_RNDN);
            else if(op=="Mul")mpfr_mul(dest,dest,other.v,MPFR_RNDN);
            else if(op=="Div")mpfr_div(dest,dest,other.v,MPFR_RNDN);
            else if(op=="Pow")mpfr_pow(dest,dest,other.v,MPFR_RNDN);
            else throw std::domain_error("unknown binary function");
        }
    }
}
static PyObject *to_decimal(PyObject *p,long digits) {
    if(digits<1 || digits>250000)throw std::domain_error("invalid decimal precision");
    long bits=static_cast<long>(digits*3.321928094887363)+32;
    Real value(bits);
    evaluate_real(value.v,p,bits);
    std::vector<char> text(digits+64);
    int count=mpfr_snprintf(text.data(),text.size(),"%.*Rg",static_cast<int>(digits),value.v);
    if(count<0 || static_cast<size_t>(count)>=text.size())throw std::runtime_error("decimal conversion failed");
    Ref mod(checked(PyImport_ImportModule("decimal")),Py_DecRef);
    return checked(PyObject_CallMethod(mod.get(),"Decimal","s",text.data()));
}
static PyObject *decimal_method(PyObject *p,PyObject *args) {
    long digits=15;
    if(!PyArg_ParseTuple(args,"|l",&digits))return nullptr;
    return guard([&]{return to_decimal(p,digits);});
}
static PyObject *eval_native(PyObject *,PyObject *args){
    PyObject *p;long digits;
    if(!PyArg_ParseTuple(args,"Ol",&p,&digits))return nullptr;
    return guard([&]{return to_decimal(p,digits);});
}
static PyObject *sub_args(PyObject *items,PyObject *substitution) {
    auto n=PyTuple_GET_SIZE(items);
    Ref out(checked(PyTuple_New(n)),Py_DecRef);
    for(Py_ssize_t i=0;i<n;++i) {
        auto p=PyTuple_GET_ITEM(items,i);
        Ref method(PyObject_GetAttrString(p,"subs"),Py_DecRef);
        if(!method && !PyErr_ExceptionMatches(PyExc_AttributeError))throw Pending();
        if(!method)PyErr_Clear();
        PyObject *child=method?checked(PyObject_CallObject(method.get(),substitution)):Py_NewRef(p);
        PyTuple_SET_ITEM(out.get(),i,child);
    }
    return out.release();
}
static PyObject *sub_node(PyObject *p,PyObject *args) {
    return guard([&] {
        auto value=term(p);
        if(PyTuple_GET_SIZE(value->args)==0)return Py_NewRef(p);
        Ref children(sub_args(value->args,args),Py_DecRef);
        return operation(value->head.c_str(),children.get());
    });
}
#include "plugins.hpp"
