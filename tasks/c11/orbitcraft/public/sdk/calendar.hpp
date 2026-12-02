#pragma once
// Editable local insertion calendar for the public flight API. The next and
// previous slews, incoming pose and periodic reservations matter on both ends.
#include "mission.hpp"
#include <map>
#include <optional>
#include <tuple>
namespace orbit {
struct Visit { int start,end; Pose pose; int opportunity; bool hot; };
class Calendar {
    std::map<int,Visit> visits;
    std::vector<std::pair<int,int>> downtime;
    int rate,cooling;
public:
    explicit Calendar(const Sat& s):rate(s.slew),cooling(s.cool){}
    void close(int start,int end) { if(start>=end)throw std::invalid_argument("empty closure"); downtime.emplace_back(start,end); }
    bool fits(const Visit& v) const {
        if(v.start>=v.end)return false;
        for(auto [a,b]:downtime)if(v.start<b&&a<v.end)return false;
        auto next=visits.lower_bound(v.start);Pose previous{};int end=0;
        if(next!=visits.begin()){
            const auto& p=std::prev(next)->second;previous=p.pose;end=p.end;
        }
        if(end+maneuver(previous,v.pose,rate)>v.start)return false;
        if(next!=visits.end() && v.end+maneuver(v.pose,next->second.pose,rate)>next->second.start)return false;
        if(v.hot){
            for(auto it=next;it!=visits.begin();){
                const auto& prev=(--it)->second;if(prev.end+cooling<=v.start)break;if(prev.hot)return false;
            }
            for(auto it=next;it!=visits.end()&&it->first<v.end+cooling;++it)if(it->second.hot)return false;
        }
        return true;
    }
    bool reserve(Visit v){if(!fits(v))return false;return visits.emplace(v.start,v).second;}
    bool release(int start,int opportunity){
        auto v=visits.find(start);if(v==visits.end()||v->second.opportunity!=opportunity)return false;
        visits.erase(v);return true;
    }
    long long busy_seconds()const{long long total=0;for(auto& [_,v]:visits)total+=v.end-v.start;return total;}
};
struct PairedBooking{
    Calendar& source; Calendar& receiver;
    bool reserve(const Arc& a,int id){
        if(a.kind!=1)throw std::invalid_argument("two-endpoint booking requires a relay");
        Visit send{a.t,a.end,pointing(a,false),id,true},receive{a.t,a.end,pointing(a,true),id,false};
        if(!source.reserve(send))return false;
        if(receiver.reserve(receive))return true;
        source.release(send.start,id);return false;
    }
};
}
