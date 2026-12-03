#pragma once
#include "matrix.hpp"
#include <cstdint>
#include <map>
#include <string_view>
#include <tuple>
#include <vector>

namespace wire {
struct Record {
    std::string_view head, payload;
    uint32_t first, count;
};
class View {
    unsigned char *bytes=nullptr;
    size_t size=0;
    uint32_t nodes=0,edges=0,pool=0;
    size_t edge_offset=0,pool_offset=0;
    void validate();
public:
    explicit View(const char *file);
    ~View();
    View(const View &)=delete;
    View &operator=(const View &)=delete;
    Record record(uint32_t i) const;
    uint32_t child(const Record &r,uint32_t n) const;
    uint32_t root() const {return nodes-1;}
    std::pair<size_t,size_t> shape() const;
};
class Writer {
    using Key=std::tuple<std::string,std::string,std::vector<uint32_t>>;
    std::map<Key,uint32_t> identifiers;
    std::vector<Key> records;
public:
    uint32_t node(std::string head,std::string payload,std::vector<uint32_t> children={});
    void save(const char *file) const;
};
}
