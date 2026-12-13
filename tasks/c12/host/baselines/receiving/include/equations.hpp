// Exact polynomial equations, squarefree multiplicities and symbolic elimination.
static unsigned variable_degree(const Polynomial &p,const std::string &x){
    unsigned d=0;
    for(const auto &[powers,c]:p.terms){
        auto i=powers.find(x);if(i!=powers.end())d=std::max(d,i->second);
    }
    return d;
}
static std::vector<std::pair<Polynomial,unsigned>> squarefree(const Polynomial &f,const std::string &x){
    auto g=algebra::gcd(f,f.derivative(x,1));
    auto w=algebra::quotient(f,g);
    std::vector<std::pair<Polynomial,unsigned>> factors;
    for(unsigned k=1;variable_degree(w,x)>0;++k){
        auto y=algebra::gcd(w,g);
        auto z=algebra::quotient(w,y);
        if(variable_degree(z,x))factors.emplace_back(std::move(z),k);
        w=y;g=algebra::quotient(g,y);
    }
    return factors;
}
static std::optional<Polynomial> square_polynomial(const Polynomial &f){
    if(f.terms.empty())return Polynomial{};
    auto leading=[](const Polynomial &p){
        return *std::max_element(p.terms.begin(),p.terms.end(),[](const auto &a,const auto &b){
            return algebra::monomial_less(a.first,b.first);
        });
    };
    auto [powers,c]=leading(f);
    if(c<0 || !mpz_perfect_square_p(mpq_numref(c.get_mpq_t())) || !mpz_perfect_square_p(mpq_denref(c.get_mpq_t())))return {};
    sparse::Powers half;
    for(auto &[key,e]:powers){if(e%2)return {};half[key]=e/2;}
    mpz_class top,den;
    mpz_sqrt(top.get_mpz_t(),mpq_numref(c.get_mpq_t()));mpz_sqrt(den.get_mpz_t(),mpq_denref(c.get_mpq_t()));
    Polynomial first;first.terms[half]=mpq_class(top,den);
    Polynomial r=first;
    while(true){
        auto remainder=f-r*r;
        if(remainder.terms.empty())return r;
        auto [key,coeff]=leading(remainder);
        Polynomial lead;lead.terms[key]=coeff;
        auto [next,rem]=algebra::divrem(lead,first*Polynomial::constant(2));
        if(!rem.terms.empty() || next.terms.empty())return {};
        if(!algebra::monomial_less(next.terms.begin()->first,r.terms.begin()->first)){
            auto previous=std::min_element(r.terms.begin(),r.terms.end(),[](const auto &a,const auto &b){
                return algebra::monomial_less(a.first,b.first);
            });
            if(!algebra::monomial_less(next.terms.begin()->first,previous->first))return {};
        }
        r=r+next;
    }
}
static PyObject *fraction_expr(const algebra::Fraction &f){
    Ref a(wrap_poly(f.top),Py_DecRef);
    if(f.unit_den())return a.release();
    Ref b(wrap_poly(f.bottom),Py_DecRef);
    return checked(binary("Div",a.get(),b.get()));
}
static PyObject *radical(const Polynomial &p){
    if(auto root=square_polynomial(p))return wrap_poly(std::move(*root));
    Ref x(wrap_poly(p),Py_DecRef),half(wrap_poly(Polynomial::constant(mpq_class(1,2))),Py_DecRef);
    return checked(binary("Pow",x.get(),half.get()));
}
using Solutions=std::vector<std::pair<Ref,unsigned>>;
static Solutions polynomial_solutions(const Polynomial &f,const std::string &x){
    Solutions result;
    if(!variable_degree(f,x)){
        if(f.terms.empty())throw std::domain_error("indeterminate equation");
        return result;
    }
    for(auto &[p,m]:squarefree(f,x)){
        auto d=variable_degree(p,x);
        auto c=p.coefficient(x,0),b=p.coefficient(x,1);
        if(d==1){
            result.emplace_back(Ref(fraction_expr(algebra::Fraction(Polynomial{}-c,b)),Py_DecRef),m);
        }else if(d==2){
            auto a=p.coefficient(x,2);
            Ref disc(radical(b*b-Polynomial::constant(4)*a*c),Py_DecRef);
            Ref negb(wrap_poly(Polynomial{}-b),Py_DecRef),two(wrap_poly(Polynomial::constant(2)*a),Py_DecRef);
            for(int sign:{-1,1}){
                Ref top(checked(sign>0?PyNumber_Add(negb.get(),disc.get()):PyNumber_Subtract(negb.get(),disc.get())),Py_DecRef);
                result.emplace_back(Ref(checked(PyNumber_TrueDivide(top.get(),two.get())),Py_DecRef),m);
            }
        }else throw std::domain_error("polynomial factor exceeds quadratic degree");
    }
    return result;
}
static PyObject *solve_one(PyObject *,PyObject *input){
    PyObject *expr,*variable;int with_counts;
    if(!PyArg_ParseTuple(input,"OOp",&expr,&variable,&with_counts))return nullptr;
    return guard([&] {
        std::string x=polynomial(variable).variable();
        Solutions solutions;
        bool solved=false;
        if(auto f=term(expr);f && f->head=="Sub" && PyTuple_GET_SIZE(f->args)==2){
            auto a=term(PyTuple_GET_ITEM(f->args,0));auto b=PyTuple_GET_ITEM(f->args,1);
            if(a && a->head=="log" && tag(b,"log")){
                solutions=polynomial_solutions(polynomial(PyTuple_GET_ITEM(a->args,0))-polynomial(PyTuple_GET_ITEM(term(b)->args,0)),x);
                solved=true;
            }else if(a && a->head=="exp"){
                auto exponent=polynomial(PyTuple_GET_ITEM(a->args,0));
                if(variable_degree(exponent,x)==1 && fact(b,"positive")==true){
                    Ref arg(checked(PyTuple_Pack(1,b)),Py_DecRef),log(make("log",arg.get()),Py_DecRef);
                    Ref base(wrap_poly(exponent.coefficient(x,0)),Py_DecRef),slope(wrap_poly(exponent.coefficient(x,1)),Py_DecRef);
                    Ref numerator(checked(PyNumber_Subtract(log.get(),base.get())),Py_DecRef);
                    solutions.emplace_back(Ref(checked(PyNumber_TrueDivide(numerator.get(),slope.get())),Py_DecRef),1);
                    solved=true;
                }
            }else if(a && a->head=="sqrt" && poly(b)){
                auto rhs=polynomial(b);
                solutions=polynomial_solutions(polynomial(PyTuple_GET_ITEM(a->args,0))-rhs*rhs,x);
                // Squaring admits extraneous negative values on the principal branch.
                solutions.erase(std::remove_if(solutions.begin(),solutions.end(),[&](const auto &root){
                    auto value=root.first.get();
                    Ref evaluated(checked(PyObject_CallMethod(b,"subs","OO",variable,value)),Py_DecRef);
                    Real numeric(200);evaluate_real(numeric.v,evaluated.get(),200);
                    return mpfr_sgn(numeric.v)<0;
                }),solutions.end());
                solved=true;
            }
        }
        if(!solved)solutions=polynomial_solutions(rational_form(expr).top,x);
        Ref out(checked(with_counts?PyDict_New():PyList_New(0)),Py_DecRef);
        for(auto &[value,m]:solutions){
            if(with_counts){
                Ref count(checked(PyLong_FromUnsignedLong(m)),Py_DecRef);
                if(PyDict_SetItem(out.get(),value.get(),count.get()))throw Pending();
            }else if(PyList_Append(out.get(),value.get()))throw Pending();
        }
        return out.release();
    });
}
static PyObject *linear_system(PyObject *,PyObject *input){
    PyObject *equations,*vars;
    if(!PyArg_ParseTuple(input,"O!O!",&PyTuple_Type,&equations,&PyTuple_Type,&vars))return nullptr;
    return guard([&]{
        auto r=PyTuple_GET_SIZE(equations),n=PyTuple_GET_SIZE(vars);
        algebra::Matrix a(r,n+1);
        for(Py_ssize_t i=0;i<r;++i){
            auto residual=polynomial(PyTuple_GET_ITEM(equations,i));
            for(Py_ssize_t k=0;k<n;++k){
                auto v=polynomial(PyTuple_GET_ITEM(vars,k));auto x=v.variable();
                if(variable_degree(residual,x)>1)throw std::domain_error("nonlinear equation");
                auto coeff=residual.coefficient(x,1);
                for(Py_ssize_t j=0;j<n;++j)
                    if(variable_degree(coeff,polynomial(PyTuple_GET_ITEM(vars,j)).variable()))throw std::domain_error("nonlinear equation");
                a.at(i,k)=algebra::Fraction(coeff);
                residual=residual-coeff*v;
            }
            a.at(i,n)=algebra::Fraction(Polynomial{}-residual);
        }
        auto pivots=a.reduce(n);
        Ref out(checked(PyList_New(0)),Py_DecRef);
        for(size_t i=pivots.size();i<a.rows;++i)if(!a.at(i,n).zero())return out.release();
        Ref row(checked(PyTuple_New(n)),Py_DecRef);
        for(Py_ssize_t j=0;j<n;++j){
            auto it=std::find(pivots.begin(),pivots.end(),j);
            if(it==pivots.end()){
                PyTuple_SET_ITEM(row.get(),j,Py_NewRef(PyTuple_GET_ITEM(vars,j)));continue;
            }
            auto i=std::distance(pivots.begin(),it);auto v=a.at(i,n);
            for(Py_ssize_t k=0;k<n;++k)if(std::find(pivots.begin(),pivots.end(),k)==pivots.end())
                v=v-a.at(i,k)*algebra::Fraction(polynomial(PyTuple_GET_ITEM(vars,k)));
            PyTuple_SET_ITEM(row.get(),j,fraction_expr(v));
        }
        if(PyList_Append(out.get(),row.get()))throw Pending();
        return out.release();
    });
}
static PyObject *nonlinear_system(PyObject *,PyObject *input){
    PyObject *rows,*vars;
    if(!PyArg_ParseTuple(input,"O!O!",&PyTuple_Type,&rows,&PyTuple_Type,&vars))return nullptr;
    return guard([&]{
        if(PyTuple_GET_SIZE(rows)!=2 || PyTuple_GET_SIZE(vars)!=2)throw std::domain_error("unsupported system dimension");
        auto a=polynomial(PyTuple_GET_ITEM(rows,0)),b=polynomial(PyTuple_GET_ITEM(rows,1));
        auto x=polynomial(PyTuple_GET_ITEM(vars,0)).variable(),y=polynomial(PyTuple_GET_ITEM(vars,1)).variable();
        if(variable_degree(a,x)!=1)std::swap(a,b);
        auto c=a.coefficient(x,1);
        if(variable_degree(a,x)!=1 || !c.scalar())throw std::domain_error("no linear elimination pivot");
        auto sub=sparse::divide(Polynomial{}-a.coefficient(x,0),c);
        auto ys=polynomial_solutions(b.substitute(x,sub),y);
        Ref result(checked(PyList_New(0)),Py_DecRef);
        for(const auto &[v,m]:ys){
            Ref u(wrap_poly(sub.substitute(y,polynomial(v.get()))),Py_DecRef);
            Ref row(checked(PyTuple_Pack(2,u.get(),v.get())),Py_DecRef);
            if(PyList_Append(result.get(),row.get()))throw Pending();
        }
        return result.release();
    });
}
