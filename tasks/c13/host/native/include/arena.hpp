#pragma once
#include "lexer.hpp"
#include <initializer_list>
#include <memory>
#include <span>
#include <array>

#include <unordered_map>
#include <utility>

namespace warehouse {
using Id = uint32_t;
constexpr Id missing = UINT32_MAX;
using Child = std::pair<std::string_view, Id>;

// Grammar atoms have process-wide immutable storage; query text remains arena-local.
inline constexpr std::string_view grammar_atoms[] = {
    "", "#str", "#list", "#bool", "#enum", "#float", "#int", "#none", "#map",
    "true", "false", "this", "expression", "expressions", "table", "db", "catalog", "from",
    "where", "select", "with", "joins", "having", "order", "group", "qualify", "windows",
    "alias", "to", "by", "quoted", "is_string", "desc", "nulls_first", "unit", "kind",
    "side", "on", "using", "partition_by", "spec", "over", "limit", "offset", "distinct",
    "recursive", "start", "length", "decimals", "ifs", "default", "query", "low", "high",
    "columns", "zone", "materialized", "$type", "$comments", "$meta", "FROM", "WHERE", "HAVING",
    "QUALIFY", "JOIN", "INNER", "LEFT", "RIGHT", "FULL", "CROSS", "ON", "USING",
    "GROUP", "ORDER", "FETCH", "LIMIT", "OFFSET", "WINDOW", "UNION", "EXCEPT", "INTERSECT",
    "DESC", "ASC", "WHEN", "THEN", "ELSE", "END", "NULLS", "ROWS", "RANGE",
    "AS", "AND", "OR", "LATERAL", "OUTER", "DOUBLE", "PRECISION", "INTEGER", "INT32",
    "INT", "INT64", "BIGINT", "FLOAT64", "STRING", "TEXT", "DataTypeParam", "DataType", "Alias",
    "Subquery", "Table", "Lateral", "TableAlias", "Order", "FIRST", "LAST", "Ordered", "PARTITION",
    "BY", "GROUPS", "FrameTokens", "Window", "OVER", "CAST", "Cast", "TryCast", "EXISTS",
    "Exists", "DISTINCT", "PropertyEQ", "Distinct", "SafeDivide", "SUM", "Sum", "AVG", "Avg",
    "MIN", "Min", "MAX", "Max", "COUNT", "Count", "ABS", "Abs", "UPPER",
    "Upper", "LOWER", "Lower", "COALESCE", "Coalesce", "IFNULL", "NVL", "NULLIF", "Nullif",
    "SUBSTR", "Substring", "SUBSTRING", "RowNumber", "DenseRank", "RANK", "Rank", "GREATEST", "Greatest",
    "STRUCT", "Struct", "LastDay", "ArraySize", "SIZE", "UnixToTime", "NullSafeEQ", "IF", "If",
    "IFF", "IIF", "ROUND", "Round", "DIV", "IntDiv", "DateTrunc", "Anonymous", "WITH",
    "SELECT", "Paren", "Neg", "NOT", "Not", "Star", "NULL", "Null", "TRUE",
    "FALSE", "Boolean", "INTERVAL", "Var", "Interval", "ARRAY", "LIST", "List", "Array",
    "CASE", "Case", "DATE", "TIMESTAMP", "TIMESTAMPTZ", "Column", "Bracket", "AT", "TIME",
    "ZONE", "AtTimeZone", "IS", "NullSafeNEQ", "BETWEEN", "Between", "IN", "In", "Or",
    "And", "EQ", "NEQ", "LT", "GT", "LTE", "GTE", "Is", "LIKE",
    "Like", "DPipe", "Add", "Sub", "Mul", "Div", "Mod", "From", "FILTER",
    "DERIVE", "AGGREGATE", "TAKE", "Limit", "SORT", "Select", "Where", "TOP", "Join",
    "Group", "Having", "Qualify", "Offset", "ROW", "NEXT", "ONLY", "RECURSIVE", "CTE",
    "With", "Union", "Intersect", "Except", "ALL", "UNKNOWN", "Literal", "VARCHAR", "BOOLEAN",
    "Identifier", "WindowSpec", "TimeToStr", "STRFTIME", "StrToTime", "STRPTIME", "DateAdd"
};
inline constexpr Id grammar_size = std::size(grammar_atoms);
constexpr Id atom_id(std::string_view name){
    for(Id i=0;i<grammar_size;++i)if(grammar_atoms[i]==name)return i;
    return missing;
}

struct Node {
    Id kind, value, edge, count;
};
struct Edge { Id role, child; };

class Mapping {
public:
    virtual ~Mapping() = default;
    virtual std::string_view kind(Id id) const = 0;
    virtual std::string_view value(Id id) const = 0;
    virtual Id count(Id id) const = 0;
    virtual Child child(Id id, Id position) const = 0;
    virtual Id parent(Id id) const = 0;
    virtual Id lookup(Id id,std::string_view role) const {
        const auto size=count(id);
        for(Id pos=0;pos<size;++pos){
            auto [key,index]=child(id,pos);
            if(key==role)return index;
        }
        return missing;
    }
};

class Arena {
    struct Hash {
        using is_transparent = void;
        size_t operator()(std::string_view s) const noexcept {return std::hash<std::string_view>{}(s);}
    };
    std::unordered_map<std::string,Id,Hash,std::equal_to<>> names_;
    std::vector<const std::string*> strings_;
    Id add(Id kind,Id value,std::span<const Edge> children);
public:
    std::shared_ptr<const Mapping> mapping;
    std::vector<Node> nodes;
    std::vector<Edge> edges;
    std::vector<Id> parents;
    std::string dialect;
    Id root = missing;
    explicit Arena(std::string d,bool =false) : dialect(std::move(d)) {}
    Arena(const Arena&)=delete;
    Arena& operator=(const Arena&)=delete;
    size_t string_count() const {return grammar_size+strings_.size();}
    Id intern(std::string_view s);
    Id make(std::string_view kind, std::string_view value, std::span<const Child> children);
    Id node(std::string_view kind, std::initializer_list<Child> children={});
    Id list(const std::vector<Id>& children);
    Id scalar(std::string_view kind,std::string_view value);
    Id ident(std::string_view text,bool quoted=false);
    Id literal(std::string_view text,bool is_string=false);
    std::string_view str(Id id) const { return id<grammar_size ? grammar_atoms[id] : std::string_view(*strings_.at(id-grammar_size)); }
    std::string_view kind(Id id) const { return id==missing ? std::string_view{} : mapping ? mapping->kind(id) : str(nodes.at(id).kind); }
    std::string_view value(Id id) const { return id==missing ? std::string_view{} : mapping ? mapping->value(id) : str(nodes.at(id).value); }
    Id count(Id id) const;
    Child member(Id id,Id position) const;
    Id parent(Id id) const;
    Id get(Id id,std::string_view role) const;
    std::vector<Id> children(Id id) const;
    std::string name(Id id) const;
    Id copy_from(const Arena& other,Id id);
};
struct Tree { std::shared_ptr<Arena> arena; Id id; };
Tree compact(const Tree& source);
Tree parse(std::string_view sql,std::string_view dialect);
std::vector<Tree> parse_statements(std::string_view sql,std::string_view dialect);
std::string emit(const Tree& tree,std::string_view dialect,bool revised=true);
std::vector<unsigned char> dump(const Tree& tree);
Tree load(const char* path);
}
