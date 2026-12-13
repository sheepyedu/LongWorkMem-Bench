#include "compiler.hpp"
#include <algorithm>
#include <set>

namespace warehouse {
namespace {
struct Source {
    Id query=missing;
    std::string physical;
};
using Sources=std::map<std::string,Source>;
using Ctes=std::map<std::string,Id>;

class Lineage {
    const Arena& a;
    const Schema& schema;
    std::set<std::pair<std::string,std::string>> result;
    std::set<std::pair<Id,std::string>> active;
    std::string normalize(std::string value,bool quoted=false) const{
        const auto& d=a.dialect;
        bool sensitive=d=="mysql"||d=="clickhouse"||d=="doris"||d=="starrocks";
        bool fold_quoted=d=="duckdb"||d=="sqlite"||d=="spark"||d=="hive"||d=="databricks"||
            d=="trino"||d=="presto"||d=="athena"||d=="bigquery"||d=="spark2"||d=="redshift"||
            d=="tsql"||d=="ledger"||d=="foundry"||d=="tideway"||d=="quarry";
        if(sensitive||(quoted&&!fold_quoted))return value;
        return d=="oracle"||d=="snowflake"||d=="switchyard"?upper(value):lower(value);
    }
    std::string get_name(Id x)const{
        if(x==missing)return {};
        auto kind=a.kind(x);
        if(kind=="Alias")x=a.get(x,"alias");
        else if(kind=="TableAlias"||kind=="Column"||kind=="Table")x=a.get(x,"this");
        if(x==missing)return {};
        auto flag=a.get(x,"quoted");
        return normalize(a.name(x),flag!=missing&&a.value(flag)=="true");
    }
    std::vector<Id> list(Id x,std::string_view role)const{return a.children(a.get(x,role));}
    void trace(Id query,const std::string& field,std::string label,Ctes ctes,const Sources& outer,int depth) {
        if(depth>128)throw std::invalid_argument("Lineage scope depth");
        if(!active.emplace(query,field).second) return;
        struct Guard {
            std::set<std::pair<Id,std::string>>& seen;
            std::pair<Id,std::string> key;
            ~Guard(){seen.erase(key);}
        } guard{active,{query,field}};
        for(Id c:list(a.get(query,"with"),"expressions"))ctes[get_name(a.get(c,"alias"))]=a.get(c,"this");
        auto kind=a.kind(query);
        if(kind=="Union"||kind=="Intersect"||kind=="Except") {
            Id l=a.get(query,"this"),r=a.get(query,"expression");
            auto first=list(l,"expressions"),second=list(r,"expressions");
            for(size_t j=0;j<first.size();++j){
                if(get_name(first[j])!=field)continue;
                auto pos=std::to_string(j);
                result.emplace(upper(kind),pos);
                trace(l,field,pos,ctes,outer,depth+1);
                if(j<second.size())trace(r,get_name(second[j]),pos,ctes,outer,depth+1);
                return;
            }
            throw std::invalid_argument("Unknown set-operation output");
        }
        if(kind!="Select")throw std::invalid_argument("Expected query scope");
        Sources local;
        auto add_source=[&](Id r){
            if(r==missing)return;
            auto alias=get_name(a.get(r,"alias"));
            if(a.kind(r)=="Lateral")r=a.get(r,"this");
            if(a.kind(r)=="Subquery"){local[alias]={a.get(r,"this"),{}};return;}
            auto table=get_name(r);
            if(alias.empty())alias=table;
            auto c=ctes.find(table);
            local[alias]=c==ctes.end()?Source{missing,table}:Source{c->second,{}};
        };
        add_source(a.get(a.get(query,"from"),"this"));
        for(Id j:list(query,"joins"))add_source(a.get(j,"this"));
        Sources visible=outer;
        for(const auto& [k,v]:local)visible[k]=v;
        auto dependency=[&](std::string table,std::string column){
            if(table.empty()||!visible.contains(table)){
                if(!table.empty() && !visible.contains(table))column=table;
                std::vector<std::string> matches;
                for(const auto& [alias,src]:local){
                    if(src.query!=missing)matches.push_back(alias);
                    else if(auto it=schema.find(lower(src.physical));it!=schema.end()){
                        for(const auto& [key,type]:it->second)if(normalize(key)==column){matches.push_back(alias);break;}
                    }else matches.push_back(alias);
                }
                if(matches.size()!=1)return;
                table=matches[0];
            }
            auto source=visible.at(table);
            std::string next=(source.physical.empty()?table:source.physical)+"."+column;
            result.emplace(label,next);
            if(source.query!=missing)trace(source.query,column,next,ctes,visible,depth+1);
        };
        for(Id projection:list(query,"expressions")){
            if(a.kind(projection)=="Star"){dependency("",field);return;}
            if(get_name(projection)!=field)continue;
            std::vector<Id> todo{projection};
            while(!todo.empty()){
                Id node=todo.back();todo.pop_back();
                auto k=a.kind(node);
                if(k=="Column"){dependency(get_name(a.get(node,"table")),get_name(node));continue;}
                if(k=="Subquery"||(!k.empty()&&k.front()=='#'&&k!="#list"))continue;
                for(Id i=0;i<a.count(node);++i){
                    auto [role,child]=a.member(node,i);
                    if(role!="$type"&&role!="$meta")todo.push_back(child);
                }
            }
            return;
        }
        throw std::invalid_argument("Unknown projection");
    }
public:
    Lineage(const Arena& tree,const Schema& s):a(tree),schema(s){}
    Links run(Id root,const std::string& col){
        trace(root,normalize(col),normalize(col),{},{},0);
        return {result.begin(),result.end()};
    }
};
}
Links lineage(const Tree& tree,const std::string& field,const Schema& schema){
    return Lineage(*tree.arena,schema).run(tree.id,field);
}
}
