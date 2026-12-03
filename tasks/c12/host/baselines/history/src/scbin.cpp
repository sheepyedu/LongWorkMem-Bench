#include "scbin.hpp"
#include <array>
#include <charconv>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <stdexcept>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace wire {
static const std::array<char,16> magic={'S','Y','M','C','O','R','E','_','B','I','N','_','V','1',0,0};
static uint32_t le(const unsigned char *p) {
    return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24);
}
static uint32_t word(size_t n) {
    if (n>UINT32_MAX) throw std::length_error("archive field too large");
    return static_cast<uint32_t>(n);
}
View::View(const char *file) {
    int fd=open(file,O_RDONLY|O_CLOEXEC);
    if (fd<0) throw std::runtime_error("cannot open archive");
    struct stat st;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<32) {
        close(fd); throw std::invalid_argument("invalid archive size");
    }
    size=static_cast<size_t>(st.st_size);
    void *mapping=mmap(nullptr,size,PROT_READ,MAP_PRIVATE,fd,0);
    close(fd);
    if (mapping==MAP_FAILED) throw std::runtime_error("cannot map archive");
    bytes=static_cast<unsigned char *>(mapping);
    try { validate(); } catch (...) { munmap(bytes,size); throw; }
}
View::~View() { munmap(bytes,size); }

Record View::record(uint32_t i) const {
    if (i>=nodes) throw std::out_of_range("archive node index");
    const auto *p=bytes+32+24*size_t(i);
    auto text=[&](const unsigned char *s) {
        uint32_t off=le(s),len=le(s+4);
        if (off>pool || len>pool-off) throw std::invalid_argument("invalid string range");
        return std::string_view(reinterpret_cast<const char *>(bytes+pool_offset+off),len);
    };
    return {text(p),text(p+8),le(p+16),le(p+20)};
}
uint32_t View::child(const Record &r,uint32_t n) const {
    if (n>=r.count) throw std::out_of_range("archive edge index");
    return le(bytes+edge_offset+4*(size_t(r.first)+n));
}
void View::validate() {
    if (memcmp(bytes,magic.data(),16) || le(bytes+28)!=0) throw std::invalid_argument("invalid archive header");
    nodes=le(bytes+16); edges=le(bytes+20); pool=le(bytes+24);
    uint64_t total=32+24*uint64_t(nodes)+4*uint64_t(edges)+pool;
    if (!nodes || total!=size) throw std::invalid_argument("inconsistent archive areas");
    edge_offset=32+24*size_t(nodes); pool_offset=edge_offset+4*size_t(edges);
    std::vector<bool> seen(nodes,false);
    for (uint32_t i=0;i<nodes;++i) {
        auto r=record(i);
        if (r.head.empty() || r.first>edges || r.count>edges-r.first)
            throw std::invalid_argument("invalid record");
        for (uint32_t j=0;j<r.count;++j) {
            uint32_t k=child(r,j);
            if (k>=i) throw std::invalid_argument("invalid dependency");
            seen[k]=true;
        }
    }
    if (std::find(seen.begin(),seen.end()-1,false)!=seen.end()-1)
        throw std::invalid_argument("disconnected archive");
}
std::pair<size_t,size_t> View::shape() const {
    auto r=record(root());
    auto comma=r.payload.find(',');
    if (r.head!="Matrix" || comma==std::string_view::npos) throw std::domain_error("matrix required");
    auto integer=[](std::string_view s) {
        uint32_t n=0;
        auto [last,error]=std::from_chars(s.data(),s.data()+s.size(),n);
        if (error!=std::errc{} || last!=s.data()+s.size()) throw std::invalid_argument("invalid shape");
        return n;
    };
    auto rows=integer(r.payload.substr(0,comma)),cols=integer(r.payload.substr(comma+1));
    if (uint64_t(rows)*cols!=r.count) throw std::invalid_argument("matrix child count mismatch");
    return {rows,cols};
}
uint32_t Writer::node(std::string head,std::string payload,std::vector<uint32_t> children) {
    Key key{std::move(head),std::move(payload),std::move(children)};
    uint32_t next=word(records.size());
    auto [slot,fresh]=identifiers.emplace(key,next);
    if (fresh) records.push_back(std::move(key));
    return slot->second;
}
void Writer::save(const char *file) const {
    std::map<std::string,std::pair<uint32_t,uint32_t>> slices;
    std::string bytes;
    auto intern=[&](const std::string &s) {
        auto [it,new_slice]=slices.try_emplace(s,word(bytes.size()),word(s.size()));
        if (new_slice) bytes+=s;
        return it->second;
    };
    std::vector<uint32_t> headers,edges;
    for (const auto &[h,p,c]:records) {
        auto [hi,hn]=intern(h); auto [pi,pn]=intern(p);
        headers.insert(headers.end(),{hi,hn,pi,pn,word(edges.size()),word(c.size())});
        edges.insert(edges.end(),c.begin(),c.end());
    }
    std::ofstream stream(file,std::ios::binary|std::ios::trunc);
    stream.exceptions(std::ios::badbit|std::ios::failbit);
    auto emit=[&](uint32_t n) {
        unsigned char out[]={static_cast<unsigned char>(n),static_cast<unsigned char>(n>>8),
                             static_cast<unsigned char>(n>>16),static_cast<unsigned char>(n>>24)};
        stream.write(reinterpret_cast<const char *>(out),4);
    };
    stream.write(magic.data(),16);
    emit(word(records.size())); emit(word(edges.size())); emit(word(bytes.size())); emit(0);
    for (auto n:headers) emit(n);
    for (auto n:edges) emit(n);
    stream.write(bytes.data(),bytes.size());
    stream.close();
}
}
