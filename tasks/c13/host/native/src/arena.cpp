#include "arena.hpp"
#include <algorithm>
#include <limits>

namespace warehouse {
Id Arena::intern(std::string_view s) {
    if(s.empty())return 0;
    // Double hashing an immutable vocabulary dominates small SQL statements if the
    // atoms for every identifier and every edge go through an unordered_map.
    static constexpr auto hash=[](std::string_view text){
        uint32_t h=2166136261u;
        for(unsigned char c:text)h=(h^c)*16777619u;
        return h;
    };
    static constexpr auto vocabulary=[]{
        std::array<Id,1024> slots{};
        for(Id i=1;i<grammar_size;++i){
            auto pos=hash(grammar_atoms[i])&(slots.size()-1);
            while(slots[pos])pos=(pos+1)&(slots.size()-1);
            slots[pos]=i;
        }
        return slots;
    }();
    auto slot=hash(s)&(vocabulary.size()-1);
    while(Id index=vocabulary[slot]){
        if(grammar_atoms[index]==s)return index;
        slot=(slot+1)&(vocabulary.size()-1);
    }
    auto existing=names_.find(s);
    if(existing!=names_.end())return existing->second;
    auto [it,inserted]=names_.try_emplace(std::string(s),Id(string_count()));
    if(inserted)strings_.push_back(&it->first);
    return it->second;
}
Id Arena::make(std::string_view type,std::string_view text,std::span<const Child> kids) {
    if (nodes.size()>=missing || edges.size()+kids.size()>=missing)
        throw std::length_error("AST capacity exceeded");
    Id id=nodes.size(), first=edges.size();
    for (auto [role,child]:kids) {
        if (child==missing) continue;
        if (child>=id) throw std::invalid_argument("Invalid AST child");
        edges.push_back({intern(role),child});
        parents[child]=id;
    }
    nodes.push_back({intern(type),intern(text),first,Id(edges.size()-first)});
    parents.push_back(missing);
    return id;
}
Id Arena::node(std::string_view type,std::initializer_list<Child> kids) {
    return make(type,"",{kids.begin(),kids.size()});
}
Id Arena::add(Id kind,Id value,std::span<const Edge> children){
    if(nodes.size()>=missing||edges.size()+children.size()>=missing)throw std::length_error("AST capacity exceeded");
    const Id id=nodes.size(), first=edges.size();
    for(auto edge:children){
        if(edge.child>=id)throw std::invalid_argument("Invalid AST child");
        parents[edge.child]=id;
        edges.push_back(edge);
    }
    nodes.push_back({kind,value,first,Id(children.size())});
    parents.push_back(missing);
    return id;
}
Id Arena::list(const std::vector<Id>& items) {
    if(nodes.size()>=missing||edges.size()+items.size()>=missing)throw std::length_error("AST capacity exceeded");
    Id root=nodes.size(),first=edges.size();
    for(Id child:items){
        if(child>=root)throw std::invalid_argument("Invalid AST list item");
        edges.push_back({0,child});parents[child]=root;
    }
    nodes.push_back({atom_id("#list"),0,first,Id(items.size())});parents.push_back(missing);
    return root;
}
Id Arena::scalar(std::string_view k,std::string_view v) { return add(intern(k),intern(v),{}); }
Id Arena::ident(std::string_view text,bool quoted) {
    const Edge fields[]={{atom_id("this"),add(atom_id("#str"),intern(text),{})},
                         {atom_id("quoted"),add(atom_id("#bool"),quoted?atom_id("true"):atom_id("false"),{})}};
    return add(atom_id("Identifier"),0,fields);
}
Id Arena::literal(std::string_view text,bool is_string) {
    const Edge fields[]={{atom_id("this"),add(atom_id("#str"),intern(text),{})},
                         {atom_id("is_string"),add(atom_id("#bool"),is_string?atom_id("true"):atom_id("false"),{})}};
    return add(atom_id("Literal"),0,fields);
}
Id Arena::count(Id id) const {
    return id == missing ? 0 : mapping ? mapping->count(id) : nodes.at(id).count;
}
Child Arena::member(Id id,Id pos) const {
    if (mapping) return mapping->child(id,pos);
    const auto& n=nodes.at(id);
    if (pos>=n.count) throw std::out_of_range("AST member index");
    auto e=edges.at(n.edge+pos);
    return {str(e.role),e.child};
}
Id Arena::parent(Id id) const {
    return mapping ? mapping->parent(id) : parents.at(id);
}
Id Arena::get(Id id,std::string_view role) const {
    if(id==missing)return missing;
    if(mapping)return mapping->lookup(id,role);
    const auto node=nodes.at(id);
    for(Id j=0;j<node.count;++j){
        const Edge e=edges[node.edge+j];
        if(str(e.role)==role)return e.child;
    }
    return missing;
}
std::vector<Id> Arena::children(Id id) const {
    std::vector<Id> items;
    items.reserve(count(id));
    for (Id i=0;i<count(id);++i) items.push_back(member(id,i).second);
    return items;
}
std::string Arena::name(Id id) const {
    if (id==missing) return {};
    auto k=kind(id);
    if (k=="#str" || k=="#enum") return std::string(value(id));
    if (k=="Alias") return name(get(id,"alias"));
    if (k=="Star") return "*";
    if (k=="Identifier" || k=="Column" || k=="Table" || k=="Literal" || k=="TableAlias")
        return name(get(id,"this"));
    return {};
}
Id Arena::copy_from(const Arena& other,Id root_id) {
    struct Frame { Id node, next, count; size_t begin; std::string_view role; };
    std::vector<Frame> stack{{root_id,0,other.count(root_id),0,{}}};
    std::vector<Child> complete;
    while(!stack.empty()){
        auto& frame=stack.back();
        if(frame.next<frame.count){
            auto [role,id]=other.member(frame.node,frame.next++);
            stack.push_back({id,0,other.count(id),complete.size(),role});
        }else{
            const auto children=std::span<const Child>(complete).subspan(frame.begin);
            Id id=make(other.kind(frame.node),other.value(frame.node),children);
            auto role=frame.role;
            complete.resize(frame.begin);
            stack.pop_back();
            if(stack.empty())return id;
            complete.emplace_back(role,id);
        }
    }
    throw std::logic_error("Empty AST copy");
}
namespace {
// Breadth-first storage makes each node's children contiguous. Adjacent first-child
// offsets encode the count, and binary search supplies a parent without a pointer.
template<class Index>
class Packed final : public Mapping {
    struct Entry { Index type,role,value,first; };
    std::vector<Entry> entries_;
    std::string pool_;
    std::vector<Id> offsets_;
    std::string_view atom(Index id) const {
        if(id<grammar_size)return grammar_atoms[id];
        auto local=Id(id)-grammar_size;
        return std::string_view(pool_).substr(offsets_[local],offsets_[local+1]-offsets_[local]);
    }
public:
    explicit Packed(const Tree& tree){
        const Arena& src=*tree.arena;
        offsets_.reserve(src.string_count()-grammar_size+1);
        for(Id i=grammar_size;i<src.string_count();++i){
            offsets_.push_back(pool_.size());
            pool_.append(src.str(i));
        }
        offsets_.push_back(pool_.size());
        entries_.reserve(src.nodes.size()+1);
        std::vector<Id> pending;
        pending.reserve(src.nodes.size());
        auto append=[&](Id id,Id role){
            if(entries_.size()>=std::numeric_limits<Index>::max())throw std::length_error("Packed node index overflow");
            const auto& old=src.nodes[id];
            entries_.push_back({Index(old.kind),Index(role),Index(old.value),0});
            pending.push_back(id);
        };
        append(tree.id,0);
        for(size_t i=0;i<pending.size();++i){
            entries_[i].first=Index(entries_.size());
            const auto& old=src.nodes[pending[i]];
            for(Id j=0;j<old.count;++j){
                const auto e=src.edges[old.edge+j];
                append(e.child,e.role);
            }
        }
        entries_.push_back({0,0,0,Index(entries_.size())});
    }
    std::string_view kind(Id id)const override{return atom(entries_.at(id).type);}
    std::string_view value(Id id)const override{return atom(entries_.at(id).value);}
    Id count(Id id)const override{return entries_.at(id+1).first-entries_.at(id).first;}
    Child child(Id id,Id position)const override{
        if(position>=count(id))throw std::out_of_range("AST member index");
        Id index=Id(entries_[id].first)+position;
        return {atom(entries_[index].role),index};
    }
    Id lookup(Id id,std::string_view role)const override{
        const Id end=entries_.at(id+1).first;
        for(Id j=entries_[id].first;j<end;++j)if(atom(entries_[j].role)==role)return j;
        return missing;
    }
    Id parent(Id id)const override{
        if(!id)return missing;
        auto it=std::upper_bound(entries_.begin(),entries_.end(),id,[](Id n,const Entry& e){return n<e.first;});
        return Id(it-entries_.begin()-1);
    }
};
}
Tree compact(const Tree& source){
    auto arena=std::make_shared<Arena>(source.arena->dialect,true);
    if(source.arena->nodes.size()<UINT16_MAX && source.arena->string_count()<UINT16_MAX){
        try{arena->mapping=std::make_shared<Packed<uint16_t>>(source);}
        catch(const std::length_error&){/* Subtrees shared by the builder may expand in a packed tree. */}
    }
    if(!arena->mapping)arena->mapping=std::make_shared<Packed<uint32_t>>(source);
    arena->root=0;
    return {std::move(arena),0};
}

}
