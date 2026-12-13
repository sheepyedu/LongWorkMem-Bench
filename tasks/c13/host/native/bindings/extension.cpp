#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "compiler.hpp"
#include "executor.hpp"
#include <fstream>
#include <memory>
#include <stdexcept>

using namespace warehouse;
namespace {
PyObject* syntax_error=nullptr;
constexpr char capsule_name[]="sqlglot_c.Tree";
struct Decref {void operator()(PyObject* p)const{Py_XDECREF(p);}};
using Owned=std::unique_ptr<PyObject,Decref>;
struct PythonError{};
class Unlocked {
    PyThreadState* state_ = PyEval_SaveThread();
public:
    ~Unlocked() { PyEval_RestoreThread(state_); }
    Unlocked() = default;
    Unlocked(const Unlocked&) = delete;
};

PyObject* checked(PyObject* obj){if(!obj)throw PythonError{};return obj;}
std::string_view string_view(PyObject* value){
    Py_ssize_t len=0;
    auto* p=PyUnicode_AsUTF8AndSize(value,&len);
    if(!p)throw PythonError{};
    return {p,static_cast<size_t>(len)};
}
std::string text(PyObject* obj){return std::string(string_view(obj));}
PyObject* string(std::string_view value){return checked(PyUnicode_FromStringAndSize(value.data(),value.size()));}
Tree& tree(PyObject* obj){
    auto* p=static_cast<Tree*>(PyCapsule_GetPointer(obj,capsule_name));if(!p)throw PythonError{};return *p;
}
PyObject* wrap(Tree value){
    auto p=std::make_unique<Tree>(std::move(value));
    auto obj=checked(PyCapsule_New(p.get(),capsule_name,[](PyObject* cap){delete static_cast<Tree*>(PyCapsule_GetPointer(cap,capsule_name));}));
    p.release();return obj;
}
template<class Fn> PyObject* protect(Fn fn){
    try{return fn();}
    catch(const PythonError&){}
    catch(const SyntaxError& e){Owned args(Py_BuildValue("(sI)",e.what(),e.offset));if(args)PyErr_SetObject(syntax_error,args.get());}
    catch(const std::bad_alloc&){PyErr_NoMemory();}
    catch(const std::exception& e){PyErr_SetString(PyExc_ValueError,e.what());}
    return nullptr;
}
template<class F> void each(PyObject* seq,F fn){
    Owned fast(checked(PySequence_Fast(seq,"Expected a sequence")));
    for(Py_ssize_t i=0;i<PySequence_Fast_GET_SIZE(fast.get());++i)fn(PySequence_Fast_GET_ITEM(fast.get(),i));
}
template<class F> void entries(PyObject* dict,F fn){
    if(!PyDict_Check(dict)){PyErr_SetString(PyExc_TypeError,"Expected a mapping");throw PythonError{};}
    Py_ssize_t pos=0;PyObject *key,*value;
    while(PyDict_Next(dict,&pos,&key,&value))fn(text(key),value);
}
Schema schema(PyObject* obj){
    Schema s;
    if(obj!=Py_None)entries(obj,[&](auto t,PyObject* cols){
        entries(cols,[&](auto k,PyObject* v){s[lower(t)].emplace_back(lower(k),text(v));});
    });
    return s;
}
Value cell(PyObject* obj){
    if(obj==Py_None)return std::monostate{};
    if(PyBool_Check(obj))return obj==Py_True;
    if(PyLong_Check(obj)){auto n=PyLong_AsLongLong(obj);if(PyErr_Occurred())throw PythonError{};return int64_t(n);}
    if(PyFloat_Check(obj))return PyFloat_AsDouble(obj);
    return text(obj);
}
PyObject* python(const Value& value){
    if(auto n=std::get_if<int64_t>(&value))return checked(PyLong_FromLongLong(*n));
    if(auto n=std::get_if<double>(&value))return checked(PyFloat_FromDouble(*n));
    if(auto n=std::get_if<bool>(&value))return checked(PyBool_FromLong(*n));
    if(auto n=std::get_if<std::string>(&value))return string(*n);
    return Py_NewRef(Py_None);
}
PyObject* scan_py(PyObject*,PyObject* args){
    PyObject *s,*d;if(!PyArg_ParseTuple(args,"UU",&s,&d))return nullptr;
    return protect([&]{
        auto sql=string_view(s);auto tokens=scan(sql,Dialect::get(string_view(d)));
        Owned out(checked(PyList_New(tokens.size())));
        for(size_t i=0;i<tokens.size();++i){
            auto t=tokens[i];
            PyList_SET_ITEM(out.get(),i,checked(Py_BuildValue("(NIII)",string(sql.substr(t.start,t.length)),t.start,t.length,unsigned(t.kind))));
        }
        return out.release();
    });
}
PyObject* parse_py(PyObject*,PyObject* args){
    PyObject *s,*d;if(!PyArg_ParseTuple(args,"UU",&s,&d))return nullptr;
    return protect([&]{
        auto sql=string_view(s), dialect=string_view(d);
        Tree parsed;
        { Unlocked unlocked; parsed=parse(sql,dialect); }
        return wrap(std::move(parsed));
    });
}
PyObject* parse_many_py(PyObject*,PyObject* args){
    PyObject *s,*d;
    if(!PyArg_ParseTuple(args,"UU",&s,&d))return nullptr;
    return protect([&]{
        auto sql=string_view(s),dialect=string_view(d);
        std::vector<Tree> parsed;
        { Unlocked unlocked; parsed=parse_statements(sql,dialect); }
        Owned out(checked(PyList_New(parsed.size())));
        for(size_t i=0;i<parsed.size();++i){
            auto value=parsed[i].arena?wrap(std::move(parsed[i])):Py_NewRef(Py_None);
            PyList_SET_ITEM(out.get(),i,value);
        }
        return out.release();
    });
}
PyObject* emit_py(PyObject*,PyObject* args){
    int revised=1;
    PyObject *n,*d;if(!PyArg_ParseTuple(args,"OU|p",&n,&d,&revised))return nullptr;
    return protect([&]{
        Tree source=tree(n);
        auto dialect=string_view(d);
        std::string rendered;
        { Unlocked unlocked; rendered=emit(source,dialect,revised); }
        return string(rendered);
    });
}
PyObject* kind_py(PyObject*,PyObject* n){
    return protect([&]{auto& t=tree(n);return string(t.arena->kind(t.id));});
}
PyObject* name_py(PyObject*,PyObject* n){
    return protect([&]{auto& t=tree(n);return string(t.arena->name(t.id));});
}
PyObject* scalar_py(PyObject*,PyObject* n){
    return protect([&]{auto& t=tree(n);return string(t.arena->value(t.id));});
}
PyObject* parent_py(PyObject*,PyObject* n){
    return protect([&]{auto& t=tree(n);Id id=t.arena->parent(t.id);return id==missing?Py_NewRef(Py_None):wrap({t.arena,id});});
}
PyObject* member_py(PyObject*,PyObject* args){
    PyObject *n,*k;if(!PyArg_ParseTuple(args,"OU",&n,&k))return nullptr;
    return protect([&]{auto& t=tree(n);Id child=t.arena->get(t.id,string_view(k));return child==missing?Py_NewRef(Py_None):wrap({t.arena,child});});
}
PyObject* children_py(PyObject*,PyObject* n){
    return protect([&]{
        auto& t=tree(n);Owned list(checked(PyList_New(t.arena->count(t.id))));
        for(Id i=0;i<t.arena->count(t.id);++i){
            auto [role,child]=t.arena->member(t.id,i);
            PyList_SET_ITEM(list.get(),i,checked(Py_BuildValue("(NN)",string(role),wrap({t.arena,child}))));
        }
        return list.release();
    });
}
PyObject* optimize_py(PyObject*,PyObject* args){
    PyObject *obj,*s,*r;int revised;
    if(!PyArg_ParseTuple(args,"OOOp",&obj,&s,&r,&revised))return nullptr;
    return protect([&]{
        std::vector<std::string> passes;
        if(r==Py_None)passes=rules();else each(r,[&](auto v){passes.push_back(text(v));});
        auto input=tree(obj);
        auto metadata=schema(s);
        Tree result;
        { Unlocked unlocked; result=optimize(input,metadata,passes,revised); }
        return wrap(std::move(result));
    });
}
PyObject* type_py(PyObject*,PyObject* args){
    PyObject *obj,*s;if(!PyArg_ParseTuple(args,"OO",&obj,&s))return nullptr;
    return protect([&]{return string(type_of(tree(obj),schema(s)));});
}
PyObject* lineage_py(PyObject*,PyObject* args){
    PyObject *obj,*field,*s;if(!PyArg_ParseTuple(args,"OUO",&obj,&field,&s))return nullptr;
    return protect([&]{
        auto links=lineage(tree(obj),text(field),schema(s));
        Owned out(checked(PyList_New(links.size())));
        for(size_t j=0;j<links.size();++j)PyList_SET_ITEM(out.get(),j,checked(Py_BuildValue("(NN)",string(links[j].first),string(links[j].second))));
        return out.release();
    });
}
PyObject* scopes_py(PyObject*,PyObject* obj){
    return protect([&]{
        auto t=tree(obj);
        std::vector<ScopeRecord> result;
        {Unlocked unlocked;result=build_scopes(t);}
        Owned out(checked(PyList_New(0)));
        for(const auto& scope:result){
            Owned sources(checked(PyList_New(0))),columns(checked(PyList_New(0)));
            for(const auto& s:scope.sources){
                Owned entry(checked(Py_BuildValue("(NiN)",string(s.name),s.query==missing?-1:int(s.query),wrap({t.arena,s.relation}))));
                if(PyList_Append(sources.get(),entry.get())<0)throw PythonError{};
            }
            for(Id id:scope.columns){
                Owned col(wrap({t.arena,id}));
                if(PyList_Append(columns.get(),col.get())<0)throw PythonError{};
            }
            Owned row(checked(Py_BuildValue("(NiNN)",wrap({t.arena,scope.expression}),scope.parent==missing?-1:int(scope.parent),
                                             sources.release(),columns.release())));
            if(PyList_Append(out.get(),row.get())<0)throw PythonError{};
        }
        return out.release();
    });
}
PyObject* find_py(PyObject*,PyObject* args){
    PyObject *root,*names;
    if(!PyArg_ParseTuple(args,"OO",&root,&names))return nullptr;
    return protect([&]{
        auto t=tree(root);
        std::set<std::string,std::less<>> kinds;
        each(names,[&](auto value){kinds.insert(text(value));});
        std::vector<Id> todo{t.id};
        Owned result(checked(PyList_New(0)));
        while(!todo.empty()){
            const auto id=todo.back();todo.pop_back();
            auto kind=t.arena->kind(id);
            if(!kind.starts_with("#")&&(kinds.empty()||kinds.contains(kind))){
                Owned node(wrap({t.arena,id}));
                if(PyList_Append(result.get(),node.get())<0)throw PythonError{};
            }
            for(Id i=t.arena->count(id);i>0;--i)todo.push_back(t.arena->member(id,i-1).second);
        }
        return result.release();
    });
}
PyObject* execute_py(PyObject*,PyObject* args){
    PyObject *obj,*t;if(!PyArg_ParseTuple(args,"OO",&obj,&t))return nullptr;
    return protect([&]{
        Tables tables;
        entries(t,[&](auto name,PyObject* seq){
            auto& rows=tables[lower(name)];
            each(seq,[&](auto item){Row row;entries(item,[&](auto k,auto v){row[lower(k)]=cell(v);});rows.push_back(std::move(row));});
        });
        auto result=execute(tree(obj),tables);
        Owned cols(checked(PyTuple_New(result.columns.size()))),rows(checked(PyList_New(result.rows.size())));
        for(size_t i=0;i<result.columns.size();++i)PyTuple_SET_ITEM(cols.get(),i,string(result.columns[i]));
        for(size_t j=0;j<result.rows.size();++j){
            Owned row(checked(PyTuple_New(result.rows[j].size())));
            for(size_t i=0;i<result.rows[j].size();++i)PyTuple_SET_ITEM(row.get(),i,python(result.rows[j][i]));
            PyList_SET_ITEM(rows.get(),j,row.release());
        }
        return checked(Py_BuildValue("(NN)",cols.release(),rows.release()));
    });
}
PyObject* clone_py(PyObject*,PyObject* obj){
    return protect([&]{auto& x=tree(obj);auto a=std::make_shared<Arena>(x.arena->dialect);
        a->root=a->copy_from(*x.arena,x.id);return wrap({a,a->root});});
}
PyObject* alias_py(PyObject*,PyObject* args){
    PyObject *obj,*name;int quoted;if(!PyArg_ParseTuple(args,"OUp",&obj,&name,&quoted))return nullptr;
    return protect([&]{auto& x=tree(obj);auto a=std::make_shared<Arena>(x.arena->dialect);
        Id n=a->copy_from(*x.arena,x.id);
        a->root=a->node("Alias",{{"this",n},{"alias",a->ident(string_view(name),quoted)}});
        return wrap({a,a->root});});
}
// Return None from the hook to keep visiting children. A replacement owns a separate arena.
PyObject* transform_py(PyObject*,PyObject* args){
    PyObject *root,*hook,*filter;
    if(!PyArg_ParseTuple(args,"OOO",&root,&hook,&filter))return nullptr;
    return protect([&]{
        Tree input=tree(root);
        std::string kind_filter=filter==Py_None ? "" : text(filter);
        auto dest=std::make_shared<Arena>(input.arena->dialect);
        std::vector<std::pair<Id,bool>> stack{{input.id,false}};
        std::unordered_map<Id,Id> copied;
        while(!stack.empty()){
            auto [id,ready]=stack.back();
            stack.pop_back();
            if(copied.contains(id))continue;
            if(!ready){
                auto kind=input.arena->kind(id);
                if(!kind.starts_with("#") && (kind_filter.empty()||kind==kind_filter)){
                    Owned arg(wrap({input.arena,id}));
                    Owned replacement(checked(PyObject_CallOneArg(hook,arg.get())));
                    if(replacement.get()!=Py_None){
                        Tree other=tree(replacement.get());
                        copied[id]=dest->copy_from(*other.arena,other.id);
                        continue;
                    }
                }
                stack.emplace_back(id,true);
                auto children=input.arena->children(id);
                for(auto it=children.rbegin();it!=children.rend();++it)stack.emplace_back(*it,false);
            }else{
                std::vector<Child> children;
                for(Id i=0;i<input.arena->count(id);++i){
                    auto [role,child]=input.arena->member(id,i);
                    children.emplace_back(role,copied.at(child));
                }
                copied[id]=dest->make(input.arena->kind(id),input.arena->value(id),children);
            }
        }
        dest->root=copied.at(input.id);
        return wrap({dest,dest->root});
    });
}
PyObject* callback_py(PyObject*,PyObject* args){
    PyObject *callback,*node,*module;
    if(!PyArg_ParseTuple(args,"OOO",&callback,&node,&module))return nullptr;
    return protect([&]{
        Owned answer(checked(PyObject_CallFunctionObjArgs(callback,node,module,nullptr)));
        Owned capsule(checked(PyObject_GetAttrString(answer.get(),"_tree")));
        return wrap(tree(capsule.get()));
    });
}
PyObject* archive_py(PyObject*,PyObject* args){
    PyObject* obj;const char* path;if(!PyArg_ParseTuple(args,"Os",&obj,&path))return nullptr;
    return protect([&]{auto data=dump(tree(obj));std::ofstream out(path,std::ios::binary);
        out.exceptions(std::ios::badbit|std::ios::failbit);out.write(reinterpret_cast<const char*>(data.data()),data.size());out.close();
        return Py_NewRef(Py_None);});
}
PyObject* load_py(PyObject*,PyObject* args){
    const char* path;if(!PyArg_ParseTuple(args,"s",&path))return nullptr;
    return protect([&]{return wrap(load(path));});
}
PyMethodDef methods[]={
    {"parse",parse_py,METH_VARARGS,nullptr},{"parse_many",parse_many_py,METH_VARARGS,nullptr},
    {"scan",scan_py,METH_VARARGS,nullptr},{"emit",emit_py,METH_VARARGS,nullptr},
    {"kind",kind_py,METH_O,nullptr},{"name",name_py,METH_O,nullptr},{"value",scalar_py,METH_O,nullptr},
    {"parent",parent_py,METH_O,nullptr},{"get",member_py,METH_VARARGS,nullptr},{"children",children_py,METH_O,nullptr},
    {"optimize",optimize_py,METH_VARARGS,nullptr},{"type_of",type_py,METH_VARARGS,nullptr},{"execute",execute_py,METH_VARARGS,nullptr},
    {"lineage",lineage_py,METH_VARARGS,nullptr},{"clone",clone_py,METH_O,nullptr},{"alias",alias_py,METH_VARARGS,nullptr},
    {"transform",transform_py,METH_VARARGS,nullptr},{"callback",callback_py,METH_VARARGS,nullptr},
    {"scopes",scopes_py,METH_O,nullptr},{"find",find_py,METH_VARARGS,nullptr},
    {"dump",archive_py,METH_VARARGS,nullptr},{"load",load_py,METH_VARARGS,nullptr},{nullptr,nullptr,0,nullptr}};
PyModuleDef module={PyModuleDef_HEAD_INIT,"_warehouse_core",nullptr,-1,methods,nullptr,nullptr,nullptr,nullptr};
}
PyMODINIT_FUNC PyInit__warehouse_core(){
    Owned out(PyModule_Create(&module));
    if(!out)return nullptr;
    syntax_error=PyErr_NewException("_warehouse_core.SyntaxError",PyExc_ValueError,nullptr);
    if(!syntax_error||PyModule_AddObject(out.get(),"SyntaxError",syntax_error)<0)return nullptr;
    return out.release();
}
