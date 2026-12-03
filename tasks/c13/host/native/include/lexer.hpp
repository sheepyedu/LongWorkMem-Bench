#pragma once
#include <cstdint>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace warehouse {
enum class Kind : uint8_t { word, quoted, number, text, punctuation, op, comment };
struct Token {
    uint32_t start, length;
    Kind kind;
};
struct SyntaxError : std::runtime_error {
    uint32_t offset;
    SyntaxError(const char* message, uint32_t where) : std::runtime_error(message), offset(where) {}
};
struct Dialect {
    std::string name;
    char quote;
    bool backslash, brackets;
    static Dialect get(std::string_view name);
};
std::vector<Token> scan(std::string_view sql, const Dialect& dialect);
std::string lower(std::string_view text);
std::string upper(std::string_view text);
std::string unquote(std::string_view text);
}
