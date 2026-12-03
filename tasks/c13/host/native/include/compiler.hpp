#pragma once
#include "arena.hpp"
#include <map>
#include <set>

namespace warehouse {
using Schema=std::map<std::string,std::vector<std::pair<std::string,std::string>>>;
using Links=std::vector<std::pair<std::string,std::string>>;
const std::vector<std::string>& rules();
Tree optimize(const Tree& input,const Schema& schema,const std::vector<std::string>& passes,bool revised);
std::string type_of(const Tree& tree,const Schema& schema);
struct ScopeSource {std::string name; Id relation, query;};
struct ScopeRecord {Id expression, parent;std::vector<ScopeSource> sources;std::vector<Id> columns;};
std::vector<ScopeRecord> build_scopes(const Tree&);
Links lineage(const Tree& tree,const std::string& field,const Schema& schema);
}
