#pragma once

#include <array>
#include <bit>
#include <cstdint>
#include <istream>
#include <ostream>
#include <stdexcept>
#include <type_traits>

namespace aero::wire {

template<class T>
T read(std::istream& in) {
    static_assert(std::is_arithmetic_v<T>);
    std::array<unsigned char, sizeof(T)> bytes{};
    if (!in.read(reinterpret_cast<char*>(bytes.data()), bytes.size())) {
        throw std::runtime_error("truncated binary object");
    }
    if constexpr (std::endian::native == std::endian::big) {
        for (std::size_t i = 0; i < sizeof(T)/2; ++i) {
            std::swap(bytes[i], bytes[sizeof(T)-1-i]);
        }
    }
    return std::bit_cast<T>(bytes);
}

template<class T>
void write(std::ostream& out, T value) {
    static_assert(std::is_arithmetic_v<T>);
    auto bytes = std::bit_cast<std::array<unsigned char, sizeof(T)>>(value);
    if constexpr (std::endian::native == std::endian::big) {
        for (std::size_t i = 0; i < sizeof(T)/2; ++i) {
            std::swap(bytes[i], bytes[sizeof(T)-1-i]);
        }
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), bytes.size());
}

template<std::size_t N>
void expect(std::istream& in, const std::array<char, N>& expected) {
    std::array<char, N> actual{};
    if (!in.read(actual.data(), actual.size()) || actual != expected) {
        throw std::runtime_error("unexpected binary object signature");
    }
}

}
