#pragma once
#include "compiler.hpp"
#include <variant>

namespace warehouse {
using Value=std::variant<std::monostate,int64_t,double,std::string,bool>;
using Row=std::map<std::string,Value>;
using Tables=std::map<std::string,std::vector<Row>>;
struct Result {std::vector<std::string> columns; std::vector<std::vector<Value>> rows;};
Result execute(const Tree& query,const Tables& tables);
}
