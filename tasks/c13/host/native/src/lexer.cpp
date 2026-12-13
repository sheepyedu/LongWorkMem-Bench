#include "lexer.hpp"
#include <algorithm>
#include <array>
#include <cctype>
#include <limits>

namespace warehouse {
namespace {
bool alpha(unsigned char c) { return c >= 128 || std::isalpha(c) || c == '_' || c == '$'; }
bool digit(unsigned char c) { return c >= '0' && c <= '9'; }
bool word(unsigned char c) { return alpha(c) || digit(c); }

void check_utf8(std::string_view text) {
    for (size_t i = 0; i < text.size();) {
        const auto c = static_cast<unsigned char>(text[i]);
        if (c == 0) throw SyntaxError("Unexpected NUL", i);
        if (c < 128) { ++i; continue; }
        const unsigned count = c >= 0xf0 ? 4 : c >= 0xe0 ? 3 : 2;
        if (c < 0xc2 || c > 0xf4 || count > text.size()-i)
            throw SyntaxError("Invalid UTF-8", i);
        const auto first = static_cast<unsigned char>(text[i+1]);
        if ((c==0xe0 && first<0xa0) || (c==0xed && first>=0xa0) ||
            (c==0xf0 && first<0x90) || (c==0xf4 && first>=0x90))
            throw SyntaxError("Invalid UTF-8 scalar", i);
        for (unsigned j=1; j<count; ++j)
            if ((static_cast<unsigned char>(text[i+j])&0xc0)!=0x80)
                throw SyntaxError("Invalid UTF-8 continuation",i+j);
        i += count;
    }
}
}

std::string lower(std::string_view text) {
    std::string out(text);
    for (char& c : out) if (c >= 'A' && c <= 'Z') c = char(c-'A'+'a');
    return out;
}

std::string upper(std::string_view text) {
    std::string out(text);
    for (char& c : out) if (c >= 'a' && c <= 'z') c = char(c-'a'+'A');
    return out;
}

Dialect Dialect::get(std::string_view raw) {
    std::string name = lower(raw);
    if (name.empty()) name = "ansi";
    bool backticks = name=="mysql" || name=="bigquery" || name=="spark" || name=="spark2" ||
        name=="hive" || name=="databricks" || name=="doris" || name=="starrocks" ||
        name=="foundry" || name=="tideway" || name=="clickhouse";
    return {name, backticks ? '`' : '"',backticks,name=="tsql" || name=="sqlite"};
}

std::string unquote(std::string_view text) {
    if (text.size()<2) return std::string(text);
    char close = text[0]=='[' ? ']' : text[0];
    std::string out;
    out.reserve(text.size()-2);
    for (size_t j=1; j+1<text.size(); ++j) {
        out += text[j];
        if (text[j]==close && j+2<text.size() && text[j+1]==close) ++j;
    }
    return out;
}

std::vector<Token> scan(std::string_view sql, const Dialect& dialect) {
    if (sql.size() > std::numeric_limits<uint32_t>::max()) throw std::length_error("SQL too large");
    check_utf8(sql);
    std::vector<Token> result;
    result.reserve(std::min<size_t>(sql.size()/4+1,65536));
    std::vector<char> delimiters;
    for (size_t i=0; i<sql.size();) {
        unsigned char c=sql[i];
        if (std::isspace(c)) { ++i; continue; }
        size_t start=i++;
        Kind kind=Kind::punctuation;
        if (c=='-' && i<sql.size() && sql[i]=='-') {
            ++i;
            while (i<sql.size() && sql[i]!='\n') ++i;
            kind=Kind::comment;
        } else if (c=='/' && i<sql.size() && sql[i]=='*') {
            unsigned depth=1; ++i;
            while (depth && i<sql.size()) {
                if (sql.substr(i,2)=="/*") { ++depth; i+=2; }
                else if (sql.substr(i,2)=="*/") { --depth; i+=2; }
                else ++i;
            }
            if (depth) throw SyntaxError("Unclosed comment",start);
            kind=Kind::comment;
        } else if (c=='\'' || c=='"' || c=='`' || (dialect.brackets && c=='[')) {
            char close=c=='[' ? ']' : char(c);
            bool closed=false;
            while (i<sql.size()) {
                char d=sql[i++];
                if (d=='\\' && dialect.backslash && i<sql.size()) { ++i; continue; }
                if (d!=close) continue;
                if (i<sql.size() && sql[i]==close) { ++i; continue; }
                closed=true; break;
            }
            if (!closed) throw SyntaxError("Unclosed quoted token",start);
            kind=c=='\'' ? Kind::text : Kind::quoted;
        } else if (digit(c) || (c=='.' && i<sql.size() && digit(sql[i]))) {
            while (i<sql.size() && digit(sql[i])) ++i;
            if (i<sql.size() && sql[i]=='.' && c!='.') {
                ++i;
                while (i<sql.size() && digit(sql[i])) ++i;
            }
            if (i<sql.size() && (sql[i]=='e' || sql[i]=='E')) {
                size_t exponent=i+1;
                if (exponent<sql.size() && (sql[exponent]=='+' || sql[exponent]=='-')) ++exponent;
                if (exponent<sql.size() && digit(sql[exponent])) {
                    i=exponent+1;
                    while (i<sql.size() && digit(sql[i])) ++i;
                }
            }
            kind=Kind::number;
        } else if (alpha(c)) {
            while (i<sql.size() && word(sql[i])) ++i;
            kind=Kind::word;
        } else if (c=='(' || c=='[' || c=='{') {
            if (delimiters.size()>=1024) throw SyntaxError("Nesting limit",start);
            delimiters.push_back(c=='(' ? ')' : c=='[' ? ']' : '}');
        } else if (c==')' || c==']' || c=='}') {
            if (delimiters.empty() || delimiters.back()!=c) throw SyntaxError("Unexpected closing delimiter",start);
            delimiters.pop_back();
        } else if (c!=',' && c!='.' && c!=';') {
            kind=Kind::op;
            std::string_view pair=sql.substr(start,2);
            if (pair=="<=" || pair==">=" || pair=="!=" || pair=="<>" || pair=="||" ||
                pair=="::" || pair=="//" || pair=="->" || pair=="=>" || pair==":=") ++i;
        }
        result.push_back({uint32_t(start),uint32_t(i-start),kind});
    }
    if (!delimiters.empty())
        throw SyntaxError("Missing closing delimiter",result.empty()?0:result.back().start);
    return result;
}
}
