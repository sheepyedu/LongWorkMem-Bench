#include "arena.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <span>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace warehouse {
namespace {
using Bytes=std::vector<unsigned char>;
using Span=std::pair<Id,Id>;
void put(Bytes& out,Id value) {
    for(int bit=0;bit<32;bit+=8) out.push_back(static_cast<unsigned char>(value>>bit));
}
void span(Bytes& out,Span s){put(out,s.first);put(out,s.second);}
Id u32(const unsigned char* p) {
    if constexpr(std::endian::native==std::endian::little){
        Id out;std::memcpy(&out,p,sizeof(out));return out;
    }
    return static_cast<Id>(p[0]) | static_cast<Id>(p[1])<<8 | static_cast<Id>(p[2])<<16 | static_cast<Id>(p[3])<<24;
}
bool valid_utf8(std::string_view s) {
    for(size_t i=0;i<s.size();){
        auto c=static_cast<unsigned char>(s[i++]);
        if(c<128) continue;
        int rest=c<0xe0?1:c<0xf0?2:3;
        if(c<0xc2||c>0xf4||size_t(rest)>s.size()-i)return false;
        auto first=static_cast<unsigned char>(s[i]);
        if((c==0xe0&&first<0xa0)||(c==0xed&&first>=0xa0)||(c==0xf0&&first<0x90)||(c==0xf4&&first>=0x90))return false;
        while(rest--)if((static_cast<unsigned char>(s[i++])&0xc0)!=0x80)return false;
    }
    return true;
}
struct Region {
    void* data=MAP_FAILED;
    size_t bytes=0;
    explicit Region(const char* path){
        int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        if(fd<0)throw std::runtime_error("Cannot open cache");
        struct stat st{};
        if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<40||st.st_size>INT32_MAX) {
            close(fd);throw std::invalid_argument("Invalid cache size");
        }
        bytes=static_cast<size_t>(st.st_size);
        int flags=MAP_PRIVATE;
#ifdef MAP_POPULATE
        flags|=MAP_POPULATE;
#endif
        data=mmap(nullptr,bytes,PROT_READ,flags,fd,0);
        close(fd);
        if(data==MAP_FAILED)throw std::runtime_error("Cannot map cache");
    }
    Region(const Region&)=delete;
    ~Region(){if(data!=MAP_FAILED)munmap(data,bytes);}
};
class Image final: public Mapping {
    Region bytes_;
    const unsigned char *base_,*edges_,*pool_;
    Id n_,e_,size_;
    const unsigned char* node(Id id) const {
        if(id>=n_)throw std::out_of_range("Cache node");
        return base_+40+size_t(id)*24;
    }
    std::string_view view(const unsigned char* pair) const noexcept {
        return {reinterpret_cast<const char*>(pool_+u32(pair)),u32(pair+4)};
    }
    std::string_view checked_span(const unsigned char* pair,bool ascii)const {
        Id offset=u32(pair),len=u32(pair+4);
        if(offset>size_||len>size_-offset||(!len && offset))throw std::invalid_argument("Invalid string span");
        if(!ascii && ((offset<size_ && (pool_[offset]&0xc0)==0x80) ||
                     (offset+len<size_ && (pool_[offset+len]&0xc0)==0x80)))
            throw std::invalid_argument("String span splits a UTF-8 code point");
        return view(pair);
    }
public:
    std::string dialect;
    explicit Image(const char* path):bytes_(path),base_(static_cast<const unsigned char*>(bytes_.data)){
        if(std::memcmp(base_,"SGAST_V1",8)!=0)throw std::invalid_argument("Unknown cache revision");
        n_=u32(base_+8);e_=u32(base_+12);size_=u32(base_+16);
        if(n_==0||e_!=n_-1||u32(base_+28)||u32(base_+32)||u32(base_+36)||
           40+uint64_t(n_)*24+uint64_t(e_)*12+size_!=bytes_.bytes)throw std::invalid_argument("Invalid cache layout");
        edges_=base_+40+size_t(n_)*24;pool_=edges_+size_t(e_)*12;
        std::string_view pool(reinterpret_cast<const char*>(pool_),size_);
        bool ascii=std::all_of(pool.begin(),pool.end(),[](unsigned char c){return c<128;});
        if(!ascii&&!valid_utf8(pool))throw std::invalid_argument("Invalid UTF-8 pool");
        auto tag=checked_span(base_+20,ascii);
        if(tag.empty())throw std::invalid_argument("Invalid dialect tag");
        dialect=tag;
        // Check every offset before interpreting pool contents. With an ASCII pool,
        // bounds and canonical empty spans suffice, so both scans can be vectorized.
        auto valid_span=[&](const unsigned char* pair){
            Id off=u32(pair),len=u32(pair+4);
            return (uint64_t(off)+len<=size_) & ((off==0)|(len!=0));
        };
        unsigned bad=0;
        for(Id i=0;i<n_;++i){
            const auto* p=base_+40+size_t(i)*24;
            bad|=!(valid_span(p)&valid_span(p+8));
        }
        for(Id i=0;i<e_;++i){
            const auto* edge=edges_+size_t(i)*12;
            bad|=!valid_span(edge) | unsigned(u32(edge+8)!=i+1);
        }
        if(bad)throw std::invalid_argument("Invalid cache field or ownership");
        if(!ascii){
            for(Id i=0;i<n_;++i){
                const auto* p=base_+40+size_t(i)*24;
                checked_span(p,false);checked_span(p+8,false);
            }
            for(Id i=0;i<e_;++i)checked_span(edges_+size_t(i)*12,false);
        }
        auto tag_for=[&](std::string_view name){
            auto off=pool.find(name);
            return off==pool.npos?UINT64_MAX:uint64_t(off)|(uint64_t(name.size())<<32);
        };
        auto span_key=[](const unsigned char* p){
            return uint64_t(u32(p))|(uint64_t(u32(p+4))<<32);
        };
        const auto list_key=tag_for("#list"), map_key=tag_for("#map");
        const auto string_key=tag_for("#str"), bool_key=tag_for("#bool");
        Id cursor=0;
        for(Id i=0;i<n_;++i){
            const auto* p=base_+40+size_t(i)*24;
            Id klen=u32(p+4),vlen=u32(p+12),num=u32(p+20);
            if(!klen || u32(p+16)!=cursor || num>e_-cursor || (num&&cursor<i))
                throw std::invalid_argument("Invalid cache node");
            bool list=false;
            if(pool_[u32(p)]=='#'){
                if(i==0)throw std::invalid_argument("Invalid cache root");
                auto key=span_key(p);
                if(key==list_key)list=true;
                else if(key!=map_key){
                    if(key==string_key||key==bool_key){
                        if(num)throw std::invalid_argument("Scalar with outgoing edges");
                        continue;
                    }
                    // Also accept a valid noncanonical pool containing duplicate text.
                    auto kind=view(p);
                    list=kind=="#list";
                    if(!list && kind!="#map"){
                        if(num || (kind!="#str"&&kind!="#bool"&&kind!="#none"&&kind!="#int"&&kind!="#float"&&kind!="#enum"))
                            throw std::invalid_argument("Invalid cache scalar");
                        continue;
                    }
                }
            }
            if(vlen)throw std::invalid_argument("Unexpected node scalar");
            const auto* first=edges_+size_t(cursor)*12;
            if(list){
                for(Id j=0;j<num;++j)if(u32(first+size_t(j)*12+4))throw std::invalid_argument("Named cache list edge");
            }else{
                for(Id j=1;j<num;++j){
                    const auto* edge=first+size_t(j)*12;
                    if(view(edge)<=view(edge-12))throw std::invalid_argument("Unsorted cache edge");
                }
            }
            cursor+=num;
        }
        if(cursor!=e_)throw std::invalid_argument("Invalid cache edge count");
    }
    std::string_view kind(Id id) const override{return view(node(id));}
    std::string_view value(Id id) const override{return view(node(id)+8);}
    Id count(Id id) const override{return u32(node(id)+20);}
    Child child(Id id,Id position) const override{
        auto p=node(id);
        if(position>=u32(p+20))throw std::out_of_range("Cache member index");
        auto e=edges_+size_t(u32(p+16)+position)*12;
        return {view(e),u32(e+8)};
    }
    Id parent(Id id) const override{
        if(id==0)return missing;
        Id lo=0,hi=id;
        while(lo<hi){
            Id mid=lo+(hi-lo)/2;
            auto p=node(mid);
            if(u32(p+16)+u32(p+20)<=id-1)lo=mid+1;
            else hi=mid;
        }
        return lo;
    }
};
}
std::vector<unsigned char> dump(const Tree& tree){
    Bytes nodes,edges,pool;
    std::unordered_map<std::string_view,Span> interned{{"",{0,0}}};
    auto intern=[&](std::string_view value){
        auto it=interned.find(value);
        if(it!=interned.end())return it->second;
        if(value.size()+pool.size()>=missing)throw std::length_error("Cache string pool capacity");
        Span s{Id(pool.size()),Id(value.size())};
        pool.insert(pool.end(),value.begin(),value.end());interned.emplace(value,s);return s;
    };
    auto& a=*tree.arena;
    Span dialect=intern(a.dialect);
    std::deque<Id> queue{tree.id};
    Id next=1;
    while(!queue.empty()){
        Id id=queue.front();queue.pop_front();
        span(nodes,intern(a.kind(id)));span(nodes,intern(a.value(id)));
        put(nodes,next-1);put(nodes,a.count(id));
        std::vector<Child> members;
        for(Id j=0;j<a.count(id);++j)members.push_back(a.member(id,j));
        if(a.kind(id)!="#list")std::sort(members.begin(),members.end(),[](auto a,auto b){return a.first<b.first;});
        for(auto [key,child]:members){
            span(edges,intern(key));put(edges,next++);queue.push_back(child);
        }
    }
    Bytes out{'S','G','A','S','T','_','V','1'};
    put(out,next);put(out,next-1);put(out,pool.size());span(out,dialect);
    put(out,0);put(out,0);put(out,0);
    out.reserve(40+nodes.size()+edges.size()+pool.size());
    for(const auto* region:{&nodes,&edges,&pool})out.insert(out.end(),region->begin(),region->end());
    return out;
}
Tree load(const char* path){
    auto image=std::make_shared<Image>(path);
    auto arena=std::make_shared<Arena>(image->dialect,true);
    arena->mapping=image;arena->root=0;
    return {arena,0};
}
}
