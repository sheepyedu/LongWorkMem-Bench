// Three-valued inference. Only facts proved by a numeric value, a declaration
// or an algebraic closure rule become true/false.
using Truth=std::optional<bool>;
using Facts=std::map<std::string,bool>;
static Facts declared(const std::string &key) {
    Ref text(checked(PyUnicode_FromStringAndSize(key.data(),key.size())),Py_DecRef);
    Ref map(checked(PyObject_CallOneArg(get_facts,text.get())),Py_DecRef);
    if(!PyDict_Check(map.get()))throw std::invalid_argument("expected declared facts");
    Facts facts;
    PyObject *name,*flag;Py_ssize_t pos=0;
    while(PyDict_Next(map.get(),&pos,&name,&flag)){
        const char *s=PyUnicode_AsUTF8(name);if(!s)throw Pending();
        if(PyBool_Check(flag))facts.emplace(s,flag==Py_True);
    }
    return facts;
}
static Truth variable_fact(const Facts &facts,const std::string &k){
    auto f=facts.find(k);
    if(f!=facts.end())return f->second;
    auto yes=[&](const char *name){auto i=facts.find(name);return i!=facts.end()&&i->second;};
    bool integer=yes("integer")||yes("prime")||yes("even")||yes("odd")||yes("composite")||yes("zero");
    bool rational=integer||yes("rational");
    bool positive=yes("positive")||yes("prime")||yes("composite");
    bool real=rational||positive||yes("real")||yes("negative")||yes("nonnegative")||yes("nonpositive")||yes("irrational")||yes("nonzero");
    if(k=="commutative")return true;
    if(k=="integer" && integer)return true;
    if(k=="rational" && (rational||yes("irrational")))return rational;
    if(k=="algebraic" && rational)return true;
    if((k=="real" || k=="extended_real" || k=="hermitian") && real)return true;
    if((k=="complex" || k=="finite") && (real||yes("imaginary")))return true;
    if((k=="nonzero" || k=="extended_nonzero") && (positive||yes("negative")||yes("odd")))return true;
    if((k=="positive" || k=="nonnegative" || k=="extended_positive") && positive)return true;
    if(k=="real" && yes("imaginary"))return false;
    if(k=="zero" && (positive||yes("nonzero")||yes("negative")))return false;
    return {};
}
static Truth scalar_fact(const mpq_class &x,const std::string &k){
    bool integer=x.get_den()==1;
    if(k=="positive" || k=="extended_positive")return x>0;
    if(k=="negative" || k=="extended_negative")return x<0;
    if(k=="nonpositive" || k=="extended_nonpositive")return x<=0;
    if(k=="nonnegative" || k=="extended_nonnegative")return x>=0;
    if(k=="nonzero" || k=="extended_nonzero")return x!=0;
    if(k=="zero" || k=="antihermitian")return x==0;
    if(k=="integer" || k=="noninteger")return k=="integer"?integer:!integer;
    if(k=="even" || k=="odd")return integer && ((mpz_odd_p(mpq_numref(x.get_mpq_t()))!=0)==(k=="odd"));
    if(k=="prime" || k=="composite"){
        if(!integer || x<2)return false;
        bool prime=mpz_probab_prime_p(mpq_numref(x.get_mpq_t()),20)>0;
        return k=="prime"?prime:!prime;
    }
    for(const char *s:{"real","extended_real","complex","rational","finite","algebraic","hermitian","commutative"})
        if(k==s)return true;
    for(const char *s:{"imaginary","infinite","irrational","transcendental","positive_infinite","negative_infinite","polar"})
        if(k==s)return false;
    return {};
}
static Truth polynomial_fact(const Polynomial &p,const std::string &k) {
    if(p.scalar())return scalar_fact(p.number(),k);
    if(p.terms.size()==1 && p.terms.begin()->first.size()==1 && p.terms.begin()->second==1 &&
       p.terms.begin()->first.begin()->second==1)return variable_fact(declared(p.variable()),k);
    bool positive=false,negative=false,nonneg=true,nonpos=true,allreal=true,
         allrational=true,allinteger=true,allcomplex=true,algn=true,nonzero=true,knownparity=true;
    unsigned parity=0;int irrational_terms=0;
    for(const auto &[powers,c]:p.terms){
        bool integral=c.get_den()==1,zero_mod2=integral && mpz_even_p(mpq_numref(c.get_mpq_t()));
        bool odd=integral && !zero_mod2;
        bool real=true, rational=true, complex=true, algebraic=true, nonzero_term=true, termirr=false;
        int sign=c<0?-1:1;bool strict=true,sign_known=true;
        for(const auto &[name,exp]:powers){
            auto facts=declared(name);
            auto has=[&](const std::string &v){return variable_fact(facts,v)==true;};
            integral &= has("integer");
            rational &= has("rational");
            real &= has("real") || (has("imaginary") && exp%2==0);
            complex &= has("complex");
            algebraic &= has("algebraic");
            termirr |= (exp==1 && has("irrational") && powers.size()==1);
            odd &= has("odd");
            zero_mod2 |= has("even");
            nonzero_term &= has("nonzero");
            if(exp%2==0 && has("real"))strict &= has("nonzero");
            else if(has("positive")){}
            else if(has("negative"))sign=-sign;
            else sign_known=false;
        }
        if(!integral || (!zero_mod2 && !odd))knownparity=false;
        if(odd)parity^=1;
        allinteger &= integral;allrational &= rational;allreal &= real;allcomplex &= complex;algn &= algebraic;
        if(termirr)++irrational_terms;else if(!rational)irrational_terms+=2;
        nonneg &= sign_known && sign>=0;nonpos &= sign_known && sign<=0;
        positive |= sign_known && strict && sign>0;negative |= sign_known && strict && sign<0;
        nonzero &= nonzero_term;
    }
    if(k=="commutative")return true;
    if(k=="integer" && allinteger)return true;
    if(k=="rational" && allrational)return true;
    if(k=="irrational" && irrational_terms==1)return true;
    if(k=="algebraic" && algn)return true;
    if((k=="complex" || k=="finite") && allcomplex)return true;
    if((k=="real" || k=="extended_real" || k=="hermitian") && allreal)return true;
    if((k=="even" || k=="odd") && knownparity)return (parity==1)==(k=="odd");
    if(k=="positive" && nonneg && positive)return true;
    if(k=="negative" && nonpos && negative)return true;
    if(k=="nonpositive" && nonpos)return true;
    if(k=="nonnegative" && nonneg)return true;
    if((k=="nonzero" || k=="extended_nonzero") && ((p.terms.size()==1 && nonzero)||(nonneg&&positive)||(nonpos&&negative)))return true;
    return {};
}
