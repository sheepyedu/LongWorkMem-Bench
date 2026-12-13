#include "executor.hpp"
#include <algorithm>
#include <cmath>
#include <set>

namespace warehouse {
namespace {
using Null=std::monostate;
bool absent(const Value& v){return std::holds_alternative<Null>(v);}
double numeric(const Value& v){
    if(auto n=std::get_if<int64_t>(&v))return static_cast<double>(*n);
    if(auto n=std::get_if<double>(&v))return *n;
    if(auto b=std::get_if<bool>(&v))return *b?1:0;
    throw std::invalid_argument("Expected numeric value");
}
bool truth(const Value& v){return !absent(v)&&numeric(v)!=0;}
int compare(const Value& l,const Value& r){
    if(absent(l)||absent(r))return absent(l)?(absent(r)?0:-1):1;
    if(auto text=std::get_if<std::string>(&l)){
        auto right=std::get_if<std::string>(&r);
        if(!right)throw std::invalid_argument("Incomparable values");
        return text->compare(*right);
    }
    double a=numeric(l),b=numeric(r);return (a>b)-(a<b);
}
Value arithmetic(std::string_view k,const Value& l,const Value& r){
    if(absent(l)||absent(r))return Null{};
    if(auto i=std::get_if<int64_t>(&l);i&&std::holds_alternative<int64_t>(r)){
        int64_t j=std::get<int64_t>(r),out=0;
        if(k=="Add"&&!__builtin_add_overflow(*i,j,&out))return out;
        if(k=="Sub"&&!__builtin_sub_overflow(*i,j,&out))return out;
        if(k=="Mul"&&!__builtin_mul_overflow(*i,j,&out))return out;
        if(k=="IntDiv"||k=="Mod"){
            if(j==0||(*i==INT64_MIN&&j==-1))return Null{};
            return k=="IntDiv"?*i/j:*i%j;
        }
    }
    double a=numeric(l),b=numeric(r);
    if(k=="Add")return a+b;
    if(k=="Sub")return a-b;
    if(k=="Mul")return a*b;
    if(k=="Div"||k=="SafeDivide")return b?Value(a/b):Value(Null{});
    if(k=="Mod")return b?Value(std::fmod(a,b)):Value(Null{});
    throw std::invalid_argument("Unsupported arithmetic");
}
class Evaluator {
    const Arena& a;
    const Tables& input;
    using Group=std::vector<const Row*>;
    using Temps=std::map<std::string,Result>;
    std::vector<Id> list(Id n,const char* r)const{return a.children(a.get(n,r));}
    Value eval(Id n,const Row& row,const Group& group,int depth=0)const{
        if(n==missing)return Null{};
        if(depth>200)throw std::invalid_argument("Expression depth");
        auto k=a.kind(n);
        auto child=[&](const char* key){return eval(a.get(n,key),row,group,depth+1);};
        if(k=="Alias"||k=="Paren")return child("this");
        if(k=="Column"){
            auto key=lower(a.name(n)),table=lower(a.name(a.get(n,"table")));
            auto it=row.find(table.empty()?key:table+"."+key);
            if(it==row.end())throw std::invalid_argument("Unknown input column");
            return it->second;
        }
        if(k=="Literal"){
            auto val=a.name(n);
            if(a.value(a.get(n,"is_string"))=="true")return val;
            if(val.find_first_of(".Ee")!=val.npos)return std::stod(val);
            return static_cast<int64_t>(std::stoll(val));
        }
        if(k=="Boolean")return a.value(a.get(n,"this"))=="true";
        if(k=="Null")return Null{};
        if(k=="Count"||k=="Sum"||k=="Avg"||k=="Max"||k=="Min"){
            Id arg=a.get(n,"this");int64_t count=0;Value acc=Null{};
            for(auto r:group){
                Value v=(arg==missing||a.kind(arg)=="Star")?Value(int64_t(1)):eval(arg,*r,{},depth+1);
                if(absent(v))continue;
                ++count;
                if(absent(acc))acc=v;
                else if(k=="Sum"||k=="Avg")acc=arithmetic("Add",acc,v);
                else if((k=="Max"&&compare(v,acc)>0)||(k=="Min"&&compare(v,acc)<0))acc=v;
            }
            if(k=="Count")return count;
            if(k=="Avg"&&count)return numeric(acc)/count;
            return acc;
        }
        if(k=="Case"){
            for(Id arm:list(n,"ifs"))
                if(truth(eval(a.get(arm,"this"),row,group,depth+1)))return eval(a.get(arm,"true"),row,group,depth+1);
            return child("default");
        }
        if(k=="Coalesce"){
            auto v=child("this");if(!absent(v))return v;
            for(Id p:list(n,"expressions")){v=eval(p,row,group,depth+1);if(!absent(v))return v;}
            return Null{};
        }
        if(k=="Not"){auto v=child("this");return absent(v)?v:Value(!truth(v));}
        if(k=="Neg")return arithmetic("Sub",int64_t(0),child("this"));
        auto l=child("this"),r=child("expression");
        if(k=="Is"||k=="NullSafeEQ")return compare(l,r)==0;
        if(k=="And"){if((!absent(l)&&!truth(l))||(!absent(r)&&!truth(r)))return false;return absent(l)||absent(r)?Value(Null{}):Value(true);}
        if(k=="Or"){if(truth(l)||truth(r))return true;return absent(l)||absent(r)?Value(Null{}):Value(false);}
        if(absent(l)||absent(r))return Null{};
        if(k=="EQ")return compare(l,r)==0;
        if(k=="NEQ")return compare(l,r)!=0;
        if(k=="LT")return compare(l,r)<0;
        if(k=="GT")return compare(l,r)>0;
        if(k=="GTE")return compare(l,r)>=0;
        if(k=="LTE")return compare(l,r)<=0;
        return arithmetic(k,l,r);
    }
    bool aggregate(Id n)const{
        std::vector<Id> todo{n};
        while(!todo.empty()){
            auto i=todo.back();todo.pop_back();auto k=a.kind(i);
            if(k=="Count"||k=="Avg"||k=="Sum"||k=="Min"||k=="Max")return true;
            for(Id x:a.children(i))todo.push_back(x);
        }
        return false;
    }
    Result query(Id q,Temps temps,int depth)const{
        if(depth>100||a.kind(q)!="Select")throw std::invalid_argument("Unsupported relation");
        for(Id c:list(a.get(q,"with"),"expressions"))
            temps[lower(a.name(a.get(c,"alias")))]=query(a.get(c,"this"),temps,depth+1);
        Id rel=a.get(a.get(q,"from"),"this");
        std::vector<Row> rows;
        if(rel==missing)rows.emplace_back();
        else {
            std::string name=lower(a.name(rel));
            auto it=temps.find(name);
            if(it==temps.end()){
                auto tab=input.find(name);if(tab==input.end())throw std::invalid_argument("Unknown table");
                rows=tab->second;
            }else{
                for(const auto& values:it->second.rows){
                    Row r;for(size_t j=0;j<values.size();++j)r[lower(it->second.columns[j])]=values[j];
                    rows.push_back(std::move(r));
                }
            }
            std::string alias=lower(a.name(a.get(rel,"alias")));if(alias.empty())alias=name;
            for(Row& r:rows){
                Row qualified;
                for(auto& [k,v]:r)qualified[alias+"."+k]=v;
                r.insert(qualified.begin(),qualified.end());
            }
        }
        if(a.get(q,"joins")!=missing)throw std::invalid_argument("Unsupported executor join");
        Id where=a.get(a.get(q,"where"),"this");
        if(where!=missing)rows.erase(std::remove_if(rows.begin(),rows.end(),[&](const Row& r){return !truth(eval(where,r,{}));}),rows.end());
        auto props=list(q,"expressions"),grouping=list(a.get(q,"group"),"expressions");
        bool grouped=!grouping.empty()||std::any_of(props.begin(),props.end(),[&](Id p){return aggregate(p);});
        std::map<std::vector<Value>,Group> groups;
        for(size_t i=0;i<rows.size();++i){
            std::vector<Value> key;
            for(Id g:grouping)key.push_back(eval(g,rows[i],{}));
            if(!grouped)key.emplace_back(int64_t(i));
            groups[key].push_back(&rows[i]);
        }
        if(grouped&&grouping.empty()&&groups.empty())groups[{}]={};
        Result result;
        for(Id p:props)result.columns.push_back(a.name(p));
        std::vector<std::pair<std::vector<Value>,std::vector<Value>>> sorted;
        auto ordering=list(a.get(q,"order"),"expressions");
        for(auto& [key,g]:groups){
            Row row=g.empty()?Row{}:*g[0];std::vector<Value> output,order_values;
            for(Id p:props)output.push_back(eval(p,row,g));
            for(size_t i=0;i<output.size();++i)row[lower(result.columns[i])]=output[i];
            for(Id ord:ordering)order_values.push_back(eval(a.get(ord,"this"),row,g));
            sorted.emplace_back(std::move(order_values),std::move(output));
        }
        std::stable_sort(sorted.begin(),sorted.end(),[&](const auto& l,const auto& r){
            for(size_t i=0;i<ordering.size();++i){
                auto& x=l.first[i];auto& y=r.first[i];int order=compare(x,y);
                if(!order)continue;
                if(absent(x)||absent(y))return absent(x)==(a.value(a.get(ordering[i],"nulls_first"))=="true");
                return (order<0)!=(a.value(a.get(ordering[i],"desc"))=="true");
            }
            return false;
        });
        for(auto& entry:sorted)result.rows.push_back(std::move(entry.second));
        return result;
    }
public:
    Evaluator(const Arena& arena,const Tables& tables):a(arena),input(tables){}
    Result run(Id root){return query(root,{},0);}
};
}
Result execute(const Tree& tree,const Tables& tables){return Evaluator(*tree.arena,tables).run(tree.id);}
}
