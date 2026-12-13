#include "compiler.hpp"
#include <array>
#include <algorithm>
#include <charconv>
#include <optional>
#include <set>
#include <unordered_set>

namespace warehouse {
const std::vector<std::string>& rules(){
    static const std::vector<std::string> sequence={
        "qualify","pushdown_projections","normalize","unnest_subqueries","pushdown_predicates",
        "optimize_joins","eliminate_subqueries","merge_subqueries","eliminate_joins","eliminate_ctes",
        "quote_identifiers","annotate_types","canonicalize","simplify","eliminate_window_aliases"};
    return sequence;
}
namespace {
using Names=std::map<std::string,Id>;
std::vector<Id> walk(const Arena& a,Id id,std::string_view match,bool local=false) {
    std::vector<Id> todo,found;
    if(id!=missing)todo.push_back(id);
    while(!todo.empty()) {
        Id x=todo.back(); todo.pop_back();
        auto k=a.kind(x);
        if(k==match)found.push_back(x);
        if(local && x!=id && (k=="Select"||k=="Subquery"||k=="CTE"))continue;
        for(Id i=0;i<a.count(x);++i)todo.push_back(a.member(x,i).second);
    }
    return found;
}
std::vector<Id> items(const Arena& a,Id x,const char* key){return a.children(a.get(x,key));}
std::string name(const Arena& a,Id x){return lower(a.name(x));}
std::string column_table(const Arena& a,Id col){return name(a,a.get(col,"table"));}
std::string relation_name(const Arena& a,Id r){
    if(r==missing)return {};
    Id tag=a.get(r,"alias");
    return name(a,tag==missing?r:tag);
}
std::vector<Id> relations(const Arena& a,Id q){
    std::vector<Id> result;
    Id from=a.get(a.get(q,"from"),"this");
    if(from!=missing)result.push_back(from);
    for(Id j:items(a,q,"joins"))result.push_back(a.get(j,"this"));
    return result;
}
Names cte_map(const Arena& a,Id q,Names parent={}){
    for(Id c:items(a,a.get(q,"with"),"expressions"))parent[relation_name(a,c)]=a.get(c,"this");
    return parent;
}
Id logical_source(const Arena& a,Id rel,const Names& ctes){
    if(rel==missing)return missing;
    auto k=a.kind(rel);
    if(k=="Lateral")return logical_source(a,a.get(rel,"this"),ctes);
    if(k=="Subquery")return a.get(rel,"this");
    auto it=ctes.find(name(a,rel));
    return it==ctes.end()?missing:it->second;
}
bool correlated_lateral(const Arena& a,Id query){
    std::set<std::string> visible;
    for(Id source:relations(a,query)){
        if(a.kind(source)!="Lateral"){visible.insert(relation_name(a,source));continue;}
        Id body=a.get(source,"this");
        if(body!=missing&&a.kind(body)=="Subquery")body=a.get(body,"this");
        if(body==missing)continue;
        auto outer=visible;
        for(Id local:relations(a,body))outer.erase(relation_name(a,local));
        for(Id col:walk(a,body,"Column",true))if(outer.contains(column_table(a,col)))return true;
    }
    return false;
}
bool references(const Arena& a,Id expr,const std::string& table){
    for(Id col:walk(a,expr,"Column",true))if(column_table(a,col)==table)return true;
    return false;
}
std::string infer(const Arena& a,Id id,const Schema& schema,int depth){
    if(id==missing||depth>240)return "UNKNOWN";
    auto k=a.kind(id);
    if(k=="Alias"||k=="Paren"||k=="Neg"||k=="Abs"||k=="Min"||k=="Max")
        return infer(a,a.get(id,"this"),schema,depth+1);
    if(k=="Cast"||k=="TryCast"){
        Id target=a.get(id,"to");
        if(target!=missing){
            // Retain precision and scale on parameterized casts.
            auto ptr=std::shared_ptr<Arena>(const_cast<Arena*>(&a),[](Arena*){});
            return emit({ptr,target},"duckdb");
        }
    }
    if(k=="Column"){
        std::string col=name(a,id),table=column_table(a,id),found;
        for(const auto& [t,fields]:schema){
            if(!table.empty()&&lower(t)!=table)continue;
            for(const auto& [key,type]:fields)if(lower(key)==col){
                if(!found.empty()&&found!=type)return "UNKNOWN";
                found=type;
            }
        }
        return found.empty()?"UNKNOWN":upper(found);
    }
    if(k=="Literal"){
        if(a.value(a.get(id,"is_string"))=="true")return "VARCHAR";
        return a.name(id).find_first_of(".eE")==std::string::npos?"INT":"DOUBLE";
    }
    if(k=="Count"||k=="RowNumber"||k=="Rank"||k=="DenseRank"||k=="Sum")return "BIGINT";
    if(k=="Avg"||k=="Div"||k=="SafeDivide")return "DOUBLE";
    if(k=="Upper"||k=="Lower"||k=="DPipe")return "VARCHAR";
    if(k=="EQ"||k=="NEQ"||k=="LT"||k=="GT"||k=="LTE"||k=="GTE"||k=="Is"||k=="And"||k=="Or"||k=="Boolean")return "BOOLEAN";
    if(k=="Add"||k=="Mul"||k=="Sub"||k=="Mod"||k=="Coalesce")return infer(a,a.get(id,"this"),schema,depth+1);
    if(k=="Null")return "NULL";
    return "UNKNOWN";
}

class Rewrite {
    Arena& a;
    const Schema& schema;
    bool revised;
    Id rekey(Id n,const std::string& key,Id value){
        if(n==missing)return n;
        auto old=a.get(n,key);
        if(old==value)return n;
        Node before=a.nodes.at(n);
        if(old!=missing && value!=missing){
            for(Id j=0;j<before.count;++j){
                auto& e=a.edges[before.edge+j];
                if(a.str(e.role)==key){e.child=value;a.parents[value]=n;break;}
            }
            return n;
        }
        std::vector<Edge> keep;
        for(Id j=0;j<before.count;++j){
            auto e=a.edges[before.edge+j];
            if(a.str(e.role)!=key)keep.push_back(e);
        }
        if(value!=missing){keep.push_back({a.intern(key),value});a.parents[value]=n;}
        Id offset=a.edges.size();a.edges.insert(a.edges.end(),keep.begin(),keep.end());
        a.nodes[n].edge=offset;a.nodes[n].count=keep.size();
        return n;
    }
    void replace(Id id,Id next){
        if(id==next||next==missing)return;
        Id parent=a.parent(id);
        if(parent==missing||id==a.root){a.root=next;a.parents[next]=missing;return;}
        Node p=a.nodes[parent];
        for(Id j=0;j<p.count;++j){
            auto& e=a.edges[p.edge+j];
            if(e.child==id){e.child=next;a.parents[next]=parent;return;}
        }
    }
    Id clone(Id n){return a.copy_from(a,n);}
    void where(Id stmt,Id predicate){
        Id old=a.get(a.get(stmt,"where"),"this");
        Id next=old==missing?predicate:a.node("And",{{"this",old},{"expression",predicate}});
        rekey(stmt,"where",a.node("Where",{{"this",next}}));
    }
    void qualify(Id q,const Names& ctes){
        auto sources=relations(a,q);
        if(sources.empty())return;
        std::vector<Id> projection;
        bool expanded=false;
        for(Id expr:items(a,q,"expressions")){
            Id inner=a.get(expr,"this");
            bool star=a.kind(expr)=="Star" || (a.kind(expr)=="Column" && a.kind(inner)=="Star");
            std::string qualifier=column_table(a,expr);
            std::vector<Id> fields;
            if(star)for(Id r:sources){
                std::string label=relation_name(a,r);
                if(!qualifier.empty()&&qualifier!=label)continue;
                std::vector<std::string> names;
                Id child=logical_source(a,r,ctes);
                if(child!=missing){
                    for(Id col:items(a,child,"expressions"))names.push_back(name(a,col));
                }else if(auto table=schema.find(name(a,r));table!=schema.end()){
                    for(const auto& field:table->second)names.push_back(field.first);
                }
                if(names.empty()||std::find(names.begin(),names.end(),"*")!=names.end()){
                    fields.clear();break;
                }
                for(const auto& f:names)fields.push_back(a.node("Column",{{"this",a.ident(f)},{"table",a.ident(label)}}));
            }
            if(fields.empty())projection.push_back(expr);
            else {projection.insert(projection.end(),fields.begin(),fields.end());expanded=true;}
        }
        if(expanded)rekey(q,"expressions",a.list(projection));
        for(Id col:walk(a,q,"Column",true)){
            if(a.get(col,"table")!=missing)continue;
            std::string key=name(a,col),resolved;
            for(Id r:sources){
                std::string label=relation_name(a,r);
                bool present=false;
                auto table=schema.find(name(a,r));
                if(table!=schema.end())for(auto& f:table->second)present|=lower(f.first)==key;
                Id derived=logical_source(a,r,ctes);
                if(derived!=missing)for(Id p:items(a,derived,"expressions"))present|=name(a,p)==key;
                if(present||sources.size()==1){if(!resolved.empty()){resolved.clear();break;}resolved=label;}
            }
            if(!resolved.empty())rekey(col,"table",a.ident(resolved));
        }
    }
    void push(Id q,const Names& ctes){
        Id pred=a.get(a.get(q,"where"),"this");
        if(pred==missing)return;
        auto cols=walk(a,pred,"Column",true);
        if(cols.empty())return;
        std::string table=column_table(a,cols.front());
        if(table.empty())return;
        for(Id c:cols)if(column_table(a,c)!=table)return;
        Id first=a.get(a.get(q,"from"),"this");
        if(first==missing||relation_name(a,first)!=table)return;
        Id sub=logical_source(a,first,ctes);
        if(sub==missing||a.kind(sub)!="Select"||a.get(sub,"group")!=missing||a.get(sub,"limit")!=missing)return;
        if(a.kind(first)=="Table"){
            size_t uses=0;
            for(Id t:walk(a,a.root,"Table"))uses+=name(a,t)==name(a,first);
            if(uses!=1)return;
        }
        bool small=std::set<std::string>{"ansi","bigquery","mysql","sqlite","spark","hive","tsql","databricks","spark2","starrocks","teradata","foundry","tideway","doris","tableau"}.contains(a.dialect);
        if(revised&&small&&(a.get(sub,"qualify")!=missing||correlated_lateral(a,sub)))return;
        for(Id p:items(a,sub,"expressions"))if(!walk(a,p,"Window").empty())return;
        Names aliases;
        auto sources=relations(a,sub);
        for(Id expr:items(a,sub,"expressions"))aliases[name(a,expr)]=a.kind(expr)=="Alias"?a.get(expr,"this"):expr;
        Id copied=clone(pred);
        for(Id col:walk(a,copied,"Column",true)){
            auto it=aliases.find(name(a,col));
            if(it!=aliases.end())replace(col,clone(it->second));
            else if(sources.size()==1)rekey(col,"table",a.ident(relation_name(a,sources[0])));
            else return;
        }
        // A predicate confined to an inner-join input can be applied before the join itself.
        Id inside=a.get(a.get(sub,"from"),"this");
        auto joins=items(a,sub,"joins");
        bool local=inside!=missing && a.kind(inside)=="Table" && !joins.empty();
        for(Id col:walk(a,copied,"Column",true))local=local&&column_table(a,col)==relation_name(a,inside);
        for(Id j:joins){
            Id side=a.get(j,"side");
            local=local&&(side==missing||(a.value(side)!="RIGHT"&&a.value(side)!="FULL"));
        }
        if(local){
            auto alias=relation_name(a,inside);
            Id scan=a.node("Select",{{"expressions",a.list({a.node("Star")})},{"from",a.node("From",{{"this",clone(inside)}})},
                                      {"where",a.node("Where",{{"this",copied}})}});
            Id rel=a.node("Subquery",{{"this",scan},{"alias",a.node("TableAlias",{{"this",a.ident(alias)}})}});
            rekey(a.get(sub,"from"),"this",rel);
        }else where(sub,copied);
        rekey(q,"where",missing);
    }
    void prune_join(Id q,const Names& ctes){
        auto joins=items(a,q,"joins");
        if(joins.empty())return;
        std::vector<Id> keep;
        for(Id j:joins){
            Id r=a.get(j,"this"),sub=logical_source(a,r,ctes),side=a.get(j,"side");
            bool safe=side!=missing&&a.value(side)=="LEFT"&&sub!=missing;
            std::string right=relation_name(a,r);
            auto projections=items(a,sub,"expressions"),group=items(a,a.get(sub,"group"),"expressions");
            Id on=a.get(j,"on");
            std::set<std::string> unique;
            if(a.get(sub,"distinct")!=missing)for(Id p:projections)unique.insert(name(a,p));
            else for(Id p:group)unique.insert(name(a,p));
            safe=safe&&on!=missing&&a.kind(on)=="EQ"&&unique.size()==1;
            if(safe){
                bool matched=false;
                for(Id col:walk(a,on,"Column",true))
                    matched|=column_table(a,col)==right&&name(a,col)==*unique.begin();
                safe=matched;
            }
            if(safe){
                for(Id i=0;i<a.count(q);++i){
                    auto [role,child]=a.member(q,i);
                    if(role!="joins"&&references(a,child,right))safe=false;
                }
                for(Id other:joins)if(other!=j&&references(a,a.get(other,"on"),right))safe=false;
                for(Id p:items(a,q,"expressions"))if(a.kind(p)=="Star")safe=false;
            }
            if(!safe)keep.push_back(j);
        }
        if(keep.size()!=joins.size())rekey(q,"joins",keep.empty()?missing:a.list(keep));
    }
    void prune_projections(Id q,const Names& ctes){
        for(Id p:items(a,q,"expressions"))if(a.kind(p)=="Star")return;
        for(Id r:relations(a,q)){
            Id inner=logical_source(a,r,ctes);
            if(inner==missing||a.kind(inner)!="Select"||a.get(inner,"distinct")!=missing)continue;
            if(a.kind(r)=="Table"){
                auto tables=walk(a,a.root,"Table");
                if(std::count_if(tables.begin(),tables.end(),[&](Id t){return name(a,t)==name(a,r);})!=1)continue;
            }
            std::set<std::string> needed;
            for(Id c:walk(a,q,"Column",true))if(column_table(a,c)==relation_name(a,r))needed.insert(name(a,c));
            std::vector<Id> keep;
            auto all=items(a,inner,"expressions");
            for(Id p:all)if(needed.contains(name(a,p))||a.kind(p)=="Star")keep.push_back(p);
            if(!keep.empty()&&keep.size()<all.size())rekey(inner,"expressions",a.list(keep));
        }
    }
    void eliminate_ctes(Id q){
        Id w=a.get(q,"with");if(w==missing)return;
        auto ctes=items(a,w,"expressions");
        std::vector<Id> live;
        for(Id c:ctes){
            bool used=false;
            for(Id t:walk(a,q,"Table"))used|=name(a,t)==relation_name(a,c);
            if(used)live.push_back(c);
        }
        if(live.empty())rekey(q,"with",missing);
        else if(live.size()!=ctes.size())rekey(w,"expressions",a.list(live));
    }
    void windows(Id q){
        auto defs=items(a,q,"windows");if(defs.empty())return;
        Names names;
        for(Id w:defs)names[name(a,a.get(w,"this"))]=w;
        for(Id w:walk(a,q,"Window",true)){
            if(std::find(defs.begin(),defs.end(),w)!=defs.end())continue;
            Id alias=a.get(w,"alias");if(alias==missing)continue;
            std::set<Id> seen;
            while(alias!=missing){
                auto it=names.find(name(a,alias));if(it==names.end()||!seen.insert(it->second).second)throw std::invalid_argument("Unresolved window");
                for(auto key:{"partition_by","order","spec"}){
                    Id inherited=a.get(it->second,key);
                    if(a.get(w,key)==missing && inherited!=missing)rekey(w,key,clone(inherited));
                }
                alias=a.get(it->second,"alias");
            }
            rekey(w,"alias",missing);
        }
        rekey(q,"windows",missing);
    }
    Id strip_parens(Id n) const {
        while(a.kind(n)=="Paren")n=a.get(n,"this");
        return n;
    }
    void normalize_where(Id q){
        Id condition=a.get(q,"where");
        if(condition==missing)return;
        Id pred=a.get(condition,"this");
        if(a.kind(pred)=="Not"&&a.kind(a.get(pred,"this"))=="Not")
            rekey(condition,"this",a.get(a.get(pred,"this"),"this"));
        // A budget prevents exponential CNF expansion on adversarial boolean formulae.
        size_t budget=128;
        while(budget){
            bool changed=false;
            for(Id term:walk(a,condition,"Or",true)){
                Id left=strip_parens(a.get(term,"this")),right=strip_parens(a.get(term,"expression"));
                if(a.kind(left)!="And")std::swap(left,right);
                if(a.kind(left)!="And")continue;
                Id x=a.get(left,"this"),y=a.get(left,"expression");
                auto branch=[&](Id value){return a.node("Paren",{{"this",a.node("Or",{{"this",clone(value)},{"expression",clone(right)}})}});};
                replace(term,a.node("And",{{"this",branch(x)},{"expression",branch(y)}}));
                --budget;changed=true;break;
            }
            if(!changed)break;
        }
    }
    bool independent(Id select) const {
        std::set<std::string> local;
        for(Id r:relations(a,select))local.insert(relation_name(a,r));
        for(Id col:walk(a,select,"Column",true)){
            auto t=column_table(a,col);
            if(!t.empty()&&!local.contains(t))return false;
            if(t.empty()&&local.empty())return false;
        }
        return true;
    }
    std::string unique_alias(std::string prefix){
        std::set<std::string> used;
        for(Id id:walk(a,a.root,"Identifier"))used.insert(name(a,id));
        while(used.contains(lower(prefix)))prefix+="_";
        return prefix;
    }
    void unnest_scalar(Id q){
        Id where=a.get(q,"where");
        if(where==missing)return;
        for(Id item:walk(a,where,"Subquery",true)){
            Id sub=a.get(item,"this");
            if(a.kind(sub)!="Select"||!independent(sub)||a.get(sub,"group")!=missing||
               a.get(sub,"limit")!=missing||a.get(sub,"having")!=missing||!walk(a,sub,"Window").empty())continue;
            auto cols=items(a,sub,"expressions");
            if(cols.size()!=1)continue;
            Id body=cols.front();
            if(a.kind(body)=="Alias")body=a.get(body,"this");
            auto k=a.kind(body);
            if(k!="Max"&&k!="Min"&&k!="Sum"&&k!="Count"&&k!="Avg")continue;
            auto label=name(a,cols.front());
            if(label.empty()){
                label="value";
                Id alias=a.node("Alias",{{"this",body},{"alias",a.ident(label)}});
                rekey(sub,"expressions",a.list({alias}));
            }
            auto source=unique_alias("scalar_result");
            Id rel=a.node("Subquery",{{"this",clone(sub)},{"alias",a.node("TableAlias",{{"this",a.ident(source)}})}});
            auto joins=items(a,q,"joins");
            joins.push_back(a.node("Join",{{"this",rel},{"kind",a.scalar("#str","CROSS")}}));
            rekey(q,"joins",a.list(joins));
            replace(item,a.node("Column",{{"this",a.ident(label)},{"table",a.ident(source)}}));
        }
    }
    void reorder_joins(Id q){
        auto pending=items(a,q,"joins");
        std::vector<Id> predicates,order;
        for(Id j:pending){
            if(a.get(j,"side")!=missing||a.get(j,"using")!=missing||a.kind(a.get(j,"this"))=="Lateral")return;
            Id on=a.get(j,"on");
            if(on!=missing){
                std::vector<Id> terms{on};
                while(!terms.empty()){
                    Id n=terms.back();terms.pop_back();
                    if(a.kind(n)=="And"){terms.push_back(a.get(n,"expression"));terms.push_back(a.get(n,"this"));}
                    else predicates.push_back(n);
                }
            }
        }
        std::set<std::string> joined{relation_name(a,a.get(a.get(q,"from"),"this"))};
        auto ready=[&](Id predicate,const std::string& source){
            bool uses=false;
            for(Id col:walk(a,predicate,"Column",true)){
                auto label=column_table(a,col);
                if(label==source)uses=true;
                else if(!joined.contains(label))return false;
            }
            return uses;
        };
        while(!pending.empty()){
            auto it=std::find_if(pending.begin(),pending.end(),[&](Id j){
                auto table=relation_name(a,a.get(j,"this"));
                return std::any_of(predicates.begin(),predicates.end(),[&](Id p){return ready(p,table);});
            });
            if(it==pending.end())it=pending.begin();
            Id j=*it;pending.erase(it);
            auto source=relation_name(a,a.get(j,"this"));
            Id on=missing;
            for(auto iter=predicates.begin();iter!=predicates.end();){
                if(ready(*iter,source)||pending.empty()){
                    on=on==missing?*iter:a.node("And",{{"this",on},{"expression",*iter}});
                    iter=predicates.erase(iter);
                }else ++iter;
            }
            rekey(j,"on",on);rekey(j,"kind",on==missing?a.scalar("#str","CROSS"):missing);
            order.push_back(j);joined.insert(source);
        }
        if(!order.empty())rekey(q,"joins",a.list(order));
    }
    void extract_relations(Id q){
        for(Id rel:relations(a,q)){
            if(a.kind(rel)!="Subquery")continue;
            Id sub=a.get(rel,"this"),tag=a.get(rel,"alias");
            if(tag==missing||!independent(sub)||a.get(tag,"columns")!=missing)continue;
            auto label=relation_name(a,rel);
            if(label.empty())continue;
            Id owner=q;
            while(owner!=a.root && a.get(owner,"with")==missing){
                Id above=a.parent(owner);
                if(above==missing)break;
                owner=above;
            }
            Id with=a.get(owner,"with");
            auto defs=items(a,with,"expressions");
            auto key=unique_alias(label+"_source");
            Id def=a.node("CTE",{{"this",clone(sub)},{"alias",a.node("TableAlias",{{"this",a.ident(key)}})}});
            Id table=a.node("Table",{{"this",a.ident(key)},{"alias",clone(tag)}});
            replace(rel,table);
            // Keep dependencies before their users when the query is already inside a CTE.
            auto pos=defs.end();
            for(Id parent=q;parent!=owner&&parent!=missing;parent=a.parent(parent)){
                if(a.kind(parent)=="CTE"){
                    pos=std::find(defs.begin(),defs.end(),parent);
                    break;
                }
            }
            defs.insert(pos,def);
            if(with==missing)rekey(owner,"with",a.node("With",{{"expressions",a.list(defs)}}));
            else rekey(with,"expressions",a.list(defs));
        }
    }
    void merge_simple(Id q){
        Id r=a.get(a.get(q,"from"),"this");
        if(a.kind(r)!="Subquery"||a.get(q,"joins")!=missing)return;
        Id sub=a.get(r,"this");
        if(a.kind(sub)!="Select")return;
        for(auto role:{"distinct","joins","group","having","windows","qualify","order","limit","offset","with"})
            if(a.get(sub,role)!=missing)return;
        if(a.get(sub,"from")==missing)return;
        auto mapping=Names{};
        for(Id p:items(a,sub,"expressions")){
            if(a.kind(p)!="Column"&&(a.kind(p)!="Alias"||a.kind(a.get(p,"this"))!="Column"))return;
            mapping[name(a,p)]=a.kind(p)=="Alias"?a.get(p,"this"):p;
        }
        if(!walk(a,q,"Star",true).empty())return;
        auto columns=walk(a,q,"Column",true);
        for(Id col:columns)if(!mapping.contains(name(a,col)))return;
        for(Id col:columns)replace(col,clone(mapping.at(name(a,col))));
        if(Id pred=a.get(a.get(sub,"where"),"this");pred!=missing)where(q,clone(pred));
        rekey(q,"from",clone(a.get(sub,"from")));
    }
    void simplify(){
        std::vector<Id> todo{a.root},order;
        while(!todo.empty()){
            Id n=todo.back();todo.pop_back();order.push_back(n);
            if(a.kind(n).front()=='#' && a.kind(n)!="#list")continue;
            for(Id c:a.children(n))todo.push_back(c);
        }
        for(auto it=order.rbegin();it!=order.rend();++it){
            Id n=*it,l=a.get(n,"this"),r=a.get(n,"expression");
            std::string k(a.kind(n));
            if(l==missing||r==missing)continue;
            if(k=="And"||k=="Or"){
                for(auto [b,o]:std::array<std::pair<Id,Id>,2>{{{l,r},{r,l}}}){
                    if(a.kind(b)=="Boolean"){
                        bool v=a.value(a.get(b,"this"))=="true";
                        replace(n,(k=="And"?v:!v)?o:b);break;
                    }
                }
            }
            if(a.kind(l)!="Literal"||a.kind(r)!="Literal")continue;
            auto number=[&](Id v)->std::optional<int64_t>{
                if(a.value(a.get(v,"is_string"))=="true")return std::nullopt;
                auto text=a.value(a.get(v,"this"));int64_t out;
                auto result=std::from_chars(text.data(),text.data()+text.size(),out);
                return result.ec==std::errc()&&result.ptr==text.data()+text.size()?std::optional(out):std::nullopt;
            };
            auto x=number(l),y=number(r);if(!x||!y)continue;
            int64_t out=0;bool ok=false;
            if(k=="Add")ok=!__builtin_add_overflow(*x,*y,&out);
            if(k=="Sub")ok=!__builtin_sub_overflow(*x,*y,&out);
            if(k=="Mul")ok=!__builtin_mul_overflow(*x,*y,&out);
            if(ok)replace(n,a.literal(std::to_string(out)));
            else if(k=="EQ"||k=="NEQ"||k=="LT"||k=="GT"){
                bool b=k=="EQ"?*x==*y:k=="NEQ"?*x!=*y:k=="LT"?*x<*y:*x>*y;
                replace(n,a.node("Boolean",{{"this",a.scalar("#bool",b?"true":"false")}}));
            }
        }
    }
public:
    Rewrite(Arena& arena,const Schema& s,bool rev):a(arena),schema(s),revised(rev){}
    void pass(const std::string& rule){
        if(rule=="simplify"){simplify();return;}
        auto queries=walk(a,a.root,"Select");
        Names ctes;
        for(Id q:queries)ctes=cte_map(a,q,ctes);
        for(auto it=queries.rbegin();it!=queries.rend();++it){
            Id q=*it;
            if(rule=="qualify")qualify(q,ctes);
            else if(rule=="pushdown_projections")prune_projections(q,ctes);
            else if(rule=="pushdown_predicates")push(q,ctes);
            else if(rule=="eliminate_joins")prune_join(q,ctes);
            else if(rule=="eliminate_ctes")eliminate_ctes(q);
            else if(rule=="eliminate_window_aliases")windows(q);
            else if(rule=="optimize_joins"){reorder_joins(q);}
            else if(rule=="merge_subqueries"){merge_simple(q);}
            else if(rule=="eliminate_subqueries"){extract_relations(q);
            } else if(rule=="canonicalize"){
                auto casts=walk(a,q,"Cast",true);
                for(auto i=casts.rbegin();i!=casts.rend();++i){
                    Id src=a.get(*i,"this");
                    if(infer(a,*i,schema,0)==infer(a,src,schema,0))replace(*i,src);
                }
                for(Id neg:walk(a,q,"Neg",true)){
                    Id inner=a.get(neg,"this");
                    if(a.kind(inner)=="Neg")replace(neg,a.get(inner,"this"));
                }
            } else if(rule=="unnest_subqueries"){
                unnest_scalar(q);
                for(Id e:walk(a,q,"Exists",true)){
                    Id sub=a.get(e,"this");
                    if(sub!=missing&&a.kind(sub)=="Select"&&a.get(sub,"from")==missing&&a.get(sub,"limit")==missing){
                        Id predicate=a.get(a.get(sub,"where"),"this");
                        replace(e,predicate==missing?a.node("Boolean",{{"this",a.scalar("#bool","true")}}):predicate);
                    }
                }
            } else if(rule=="quote_identifiers"){
                for(Id i:walk(a,q,"Identifier",true)){
                    if(a.value(a.get(i,"quoted"))!="true")rekey(i,"quoted",a.scalar("#bool","true"));
                }
            } else if(rule=="annotate_types"){
                for(Id p:items(a,q,"expressions")){
                    auto t=infer(a,p,schema,0);
                    rekey(p,"$type",a.node("DataType",{{"this",a.scalar("#enum","DataType.Type."+t)}}));
                }
            } else if(rule=="normalize"){
                normalize_where(q);
            }
        }
    }
};
}
Tree optimize(const Tree& input,const Schema& schema,const std::vector<std::string>& passes,bool revised){
    auto arena=std::make_shared<Arena>(input.arena->dialect);
    arena->root=arena->copy_from(*input.arena,input.id);
    Rewrite compiler(*arena,schema,revised);
    for(const auto& pass:passes)compiler.pass(pass);
    return {arena,arena->root};
}
std::string type_of(const Tree& tree,const Schema& schema){return infer(*tree.arena,tree.id,schema,0);}
std::vector<ScopeRecord> build_scopes(const Tree& tree){
    const Arena& a=*tree.arena;
    std::vector<ScopeRecord> result;
    std::vector<std::pair<Id,Id>> todo{{tree.id,missing}};
    std::map<Id,Id> scope_index;
    while(!todo.empty()){
        auto [node,owner]=todo.back();
        todo.pop_back();
        const auto k=a.kind(node);
        if(k=="Select"||k=="Union"||k=="Intersect"||k=="Except"){
            Id next=result.size();
            scope_index[node]=next;
            result.push_back({node,owner,{},{}});
            owner=next;
        }else if(owner!=missing&&k=="Column")result[owner].columns.push_back(node);
        if(k!="#list"&&k.starts_with("#"))continue;
        for(Id j=a.count(node);j>0;--j){
            auto [role,child]=a.member(node,j-1);
            if(role!="$meta"&&role!="$type")todo.emplace_back(child,owner);
        }
    }
    std::vector<Names> catalogs;
    for(auto& scope:result){
        catalogs.push_back(cte_map(a,scope.expression,scope.parent==missing?Names{}:catalogs[scope.parent]));
        for(Id rel:relations(a,scope.expression)){
            auto query=logical_source(a,rel,catalogs.back());
            auto it=scope_index.find(query);
            scope.sources.push_back({relation_name(a,rel),rel,it==scope_index.end()?missing:it->second});
        }
    }
    return result;
}
}
