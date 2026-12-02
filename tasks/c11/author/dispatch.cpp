// Author controls. Baseline and portfolio variants share the public mission protocol.
#include "../sdk/mission.hpp"
#include <deque>
#include <map>
#include <tuple>
#include <random>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <numeric>
using namespace orbit;
struct Batch {int image, units;};
struct Vehicle {
    int until=0, ready=0, roll=0, pitch=0, fill=0, energy;
    std::deque<Batch> queue;
    explicit Vehicle(int e):energy(e){}
};
struct Policy {double cutoff, reserve_ratio, relay_fraction; int minimum_units;};
struct Result {std::vector<int> chosen; int value=0;};
static int energy(const Satellite &a,int battery,int t,int end,int draw) {
    while (t<end) {
        int phase=(t+a.year_phase)%a.eclipse_period;
        bool sun=phase>=a.eclipse_length;
        int dt=std::min(end-t,(sun?a.eclipse_period:a.eclipse_length)-phase);
        battery=std::min(a.capacity,battery+dt*((sun?a.charge_rate:0)-a.idle_rate-draw));
        if(battery<a.reserve)return -1;
        t+=dt;
    }
    return battery;
}
struct Reservations {
    std::vector<std::map<int,int>> by_sat;
    std::vector<bool> selected;
    explicit Reservations(const Mission &m):by_sat(m.fleet.size()),selected(m.windows.size()){}
    bool compatible(const Mission &m,int sat,int id) const {
        const auto &w=m.windows[id];const auto &schedule=by_sat[sat];
        auto next=schedule.lower_bound(w.start);
        if(next!=schedule.end() && next->second==id)return true;
        auto rate=m.fleet[sat].slew_mdeg_per_s;
        if(next!=schedule.end()){
            auto &n=m.windows[next->second];
            if(w.end+slew_seconds(w.roll,w.pitch,n.roll,n.pitch,rate)>n.start)return false;
        }
        if(next!=schedule.begin()){
            auto &prev=m.windows[std::prev(next)->second];
            if(prev.end+slew_seconds(prev.roll,prev.pitch,w.roll,w.pitch,rate)>w.start)return false;
        }
        return true;
    }
    void add(const Mission &m,int id){
        auto &w=m.windows[id];by_sat[w.source][w.start]=id;selected[id]=true;
    }
};
static Reservations stereo_plan(const Mission &m,int variant){
    Reservations bookings(m);std::vector<std::vector<int>> options(m.jobs.size());
    std::vector<bool> broken(m.windows.size());for(int i:m.cancelled)broken[i]=true;
    for(size_t i=0;i<m.windows.size();i++){
        auto &w=m.windows[i];
        if(!broken[i] && w.kind=='I' && m.jobs[w.target].looks==2 && w.end<m.jobs[w.target].deadline)
            options[w.target].push_back(i);
    }
    std::vector<int> ids(m.jobs.size());std::iota(ids.begin(),ids.end(),0);
    std::mt19937 rng(31337+variant);
    std::vector<double> weight(m.jobs.size());
    for(size_t j=0;j<m.jobs.size();j++)
        weight[j]=m.jobs[j].value*(.8+(rng()%400)*.001)/(1.+.09*m.jobs[j].units);
    std::stable_sort(ids.begin(),ids.end(),[&](int i,int j){return weight[i]>weight[j];});
    for(int j:ids){
        double best=1.e100;int first=-1,second=-1;
        for(int i:options[j])for(int k:options[j]){
            auto &a=m.windows[i],&b=m.windows[k];
            if(i>=k || a.source==b.source || std::abs(a.start-b.start)>90)continue;
            if(!bookings.compatible(m,a.source,i)||!bookings.compatible(m,b.source,k))continue;
            double price=std::max(a.start,b.start)*.005+std::abs(a.start-b.start)*.25
                        +(bookings.by_sat[a.source].size()+bookings.by_sat[b.source].size())*(1+variant%4)
                        +(rng()%250)*.1;
            if(price<best){best=price;first=i;second=k;}
        }
        if(first>=0){bookings.add(m,first);bookings.add(m,second);}
    }
    return bookings;
}
struct ContactForecast {
    std::vector<int> home,via;
    ContactForecast(const Mission &m,const std::vector<int> &order):home(order.size()),via(order.size()){
        // Earliest delivery in the time-expanded contact network. Capacity and slew are
        // checked by the actual running schedule; this is a routing estimate only.
        int infinity=m.horizon+1;
        std::vector<std::map<int,int>> future(m.fleet.size());
        for(auto &f:future)f[infinity]=infinity;
        std::vector<bool> cancelled(order.size());
        for(int id:m.cancelled)cancelled[id]=true;
        for(auto it=order.rbegin();it!=order.rend();++it){
            int id=*it;auto &w=m.windows[id];auto &route=future[w.source];
            int current=route.lower_bound(w.start)->second;
            home[id]=route.lower_bound(w.end)->second;via[id]=infinity;
            if(cancelled[id])continue;
            if(w.kind=='G')current=std::min(current,w.end);
            if(w.kind=='X'){
                via[id]=future[w.target].lower_bound(w.end)->second;
                current=std::min(current,via[id]);
            }
            route[w.start]=current;
        }
    }
};
static Result construct(const Mission &m,const std::vector<int>& order,Policy p,const Reservations *bookings=nullptr,const ContactForecast *forecast=nullptr) {
    std::vector<bool> lock(m.windows.size()),cancel(m.windows.size());
    int frozen_end=0;
    for(int id:m.locked){lock[id]=true;frozen_end=std::max(frozen_end,m.windows[id].end);}
    for(int id:m.cancelled)cancel[id]=true;
    std::vector<Vehicle> fleet;for(auto &s:m.fleet)fleet.emplace_back(s.initial_energy);
    std::vector<int> stations(m.sites), first(m.jobs.size(),-1), landed(m.windows.size());
    std::vector<std::vector<int>> delivered(m.jobs.size());
    std::vector<int> next_ground(m.windows.size(),m.horizon+1),next(m.fleet.size(),m.horizon+1);
    for(auto it=order.rbegin();it!=order.rend();++it){
        auto &w=m.windows[*it];if(cancel[*it])continue;
        if(w.kind=='G')next[w.source]=w.start;
        next_ground[*it]=next[w.source];
    }
    Result result;
    for(int id:order){
        if(cancel[id])continue;
        const auto &w=m.windows[id];auto &s=fleet[w.source];auto &a=m.fleet[w.source];
        bool fixed=lock[id];
        if(!fixed && w.start<frozen_end)continue;
        if(bookings && !fixed){
            if(!bookings->compatible(m,w.source,id) || (w.kind=='X' && !bookings->compatible(m,w.target,id)))continue;
            if(w.kind=='I' && m.jobs[w.target].looks==2 && !bookings->selected[id])continue;
        }
        if(w.kind=='G' && stations[w.target]>w.start)continue;
        if(w.kind!='I' && (w.start<s.ready || (!fixed && s.fill<p.minimum_units)))continue;
        if(w.kind=='I'){
            auto &j=m.jobs[w.target];int last=first[w.target];
            if(s.fill+j.units>a.buffer)continue;
            if(!fixed){
                if(w.end>j.deadline || j.value/double(j.units)<p.cutoff)continue;
                if(last>=0 && (j.looks==1 || m.windows[last].source==w.source ||
                    std::abs(w.start-m.windows[last].start)>90))continue;
                if(forecast && forecast->home[id]>j.deadline)continue;
                if(next_ground[id]>j.deadline && p.relay_fraction<=0)continue;
                if(s.fill+j.units>a.buffer*(1-p.reserve_ratio) && j.value<55)continue;
            }
        }
        int moved=std::min(s.fill,w.units);
        if(w.kind=='X'){
            auto &d=fleet[w.target];
            if(d.fill+moved>m.fleet[w.target].buffer)continue;
            if(!fixed){
                if(p.relay_fraction<=0)continue;
                if(forecast){
                    if(forecast->via[id]>=forecast->home[id] || forecast->via[id]>m.horizon)continue;
                }else if(d.fill+moved>s.fill*p.relay_fraction || next_ground[id]-w.start<150)continue;
            }
        }
        auto remaining=[&](int sat,int draw){
            auto &v=fleet[sat];auto &sp=m.fleet[sat];
            if(v.until+slew_seconds(v.roll,v.pitch,w.roll,w.pitch,sp.slew_mdeg_per_s)>w.start)return -1;
            int before=energy(sp,v.energy,v.until,w.start,0);
            if(before<0)return -1;
            int after=energy(sp,before,w.start,w.end,draw);
            if(after<0)return -1;
            // A command must leave enough power to survive the next uninterrupted eclipse.
            int safety_end=std::min(m.horizon,w.end+sp.eclipse_period);
            return energy(sp,after,w.end,safety_end,0)<0?-1:after;
        };
        int source_energy=remaining(w.source,w.energy_rate);
        int recv_energy=w.kind=='X'?remaining(w.target,(w.energy_rate+1)/2):0;
        if(source_energy<0 || recv_energy<0)continue;
        auto apply=[&](Vehicle &v,int charge){v.until=w.end;v.roll=w.roll;v.pitch=w.pitch;v.energy=charge;};
        apply(s,source_energy);result.chosen.push_back(id);
        if(w.kind=='I'){
            first[w.target]=id;s.queue.push_back({id,m.jobs[w.target].units});s.fill+=m.jobs[w.target].units;
            continue;
        }
        s.ready=w.end+a.cooldown;
        if(w.kind=='X')apply(fleet[w.target],recv_energy);
        else stations[w.target]=w.end;
        while(moved>0){
            auto &b=s.queue.front();int n=std::min(b.units,moved);
            if(w.kind=='X'){
                auto &d=fleet[w.target];d.queue.push_back({b.image,n});d.fill+=n;
            }else{
                auto &im=m.windows[b.image];auto &j=m.jobs[im.target];landed[b.image]+=n;
                if(landed[b.image]==j.units && w.end<=j.deadline)delivered[im.target].push_back(b.image);
            }
            s.fill-=n;b.units-=n;moved-=n;if(!b.units)s.queue.pop_front();
        }
    }
    for(size_t j=0;j<m.jobs.size();++j){
        const auto &list=delivered[j];bool done=m.jobs[j].looks==1 && !list.empty();
        if(m.jobs[j].looks==2)for(size_t i=0;i<list.size()&&!done;i++)for(size_t k=0;k<i;k++){
            auto &x=m.windows[list[i]],&y=m.windows[list[k]];
            if(x.source!=y.source && std::abs(x.start-y.start)<=90){done=true;break;}
        }
        if(done)result.value+=m.jobs[j].value;
    }
    return result;
}
int main(int argc,char **argv){
    try{
        auto m=load(std::cin);
        if(const char *path=std::getenv("ORBIT_TERMS")){
            std::ifstream terms(path);if(!terms)throw std::runtime_error("missing compiled terms");
            std::map<std::tuple<int,int,int>,int> capacity;
            std::string key;
            while(terms>>key){
                int sat,value,hour,site;
                if(key=="capacity"){read(terms,site,sat,hour,value);capacity[{site,sat,hour}]=value;}
                else{
                    read(terms,sat,value);
                    if(sat<0 || sat>=int(m.fleet.size()))continue;
                    if(key=="reserve")m.fleet[sat].reserve=std::max(value,m.fleet[sat].reserve);
                    else if(key=="cooldown")m.fleet[sat].cooldown=std::max(value,m.fleet[sat].cooldown);
                    else throw std::runtime_error("unknown terms record");
                }
            }
            for(auto &w:m.windows)if(w.kind=='G'){
                auto it=capacity.find({w.target,w.source,w.start/3600});
                if(it!=capacity.end())w.units=std::min(w.units,it->second);
            }
        }
        std::vector<int> order(m.windows.size());std::iota(order.begin(),order.end(),0);
        std::stable_sort(order.begin(),order.end(),[&](int x,int y){
            auto &a=m.windows[x],&b=m.windows[y];return a.start!=b.start?a.start<b.start:x<y;
        });
        std::vector<Policy> policies={{0,0,0,1}};
        std::string strategy=argc>1?argv[1]:"greedy";
        // Neither a stereo-only pass nor a relay-only pass covers a mixed request stream.
        // Specialists use the common portfolio when neither class of commitment is rare.
        if(strategy=="pairs" || strategy=="mesh"){
            size_t stereo=0;for(auto &job:m.jobs)stereo+=job.looks==2;
            double fraction=double(stereo)/m.jobs.size();
            if((fraction>.12 && fraction<.48) || !m.locked.empty())strategy="portfolio";
        }
        if(strategy!="greedy"){
            for(double price:{0.,4.,7.,11.,17.,27.})
                for(double relay:{0.0,0.75,1.4})policies.push_back({price,.18,relay,1});
        }
        auto start=std::chrono::steady_clock::now();int budget=std::getenv("ORBIT_BUDGET_MS")?std::atoi(std::getenv("ORBIT_BUDGET_MS")):5000;
        Result best;bool first=true;
        auto update=[&](Result candidate){
            if(!first && candidate.value<=best.value)return;
            best=std::move(candidate);first=false;
            if(const char *slot=std::getenv("ORBIT_INCUMBENT")){
                std::string tmp=std::string(slot)+".new";
                {std::ofstream f(tmp);f<<"PLAN1 "<<best.chosen.size()<<"\n";for(int i:best.chosen)f<<i<<"\n";}
                std::rename(tmp.c_str(),slot);
            }
        };
        auto left=[&](){return budget-std::chrono::duration_cast<std::chrono::milliseconds>(
                    std::chrono::steady_clock::now()-start).count();};
        if(m.windows.size()<=14 && strategy!="greedy"){
            unsigned mandatory=0, forbidden=0;
            for(int id:m.locked)mandatory|=1u<<id;
            for(int id:m.cancelled)forbidden|=1u<<id;
            for(unsigned mask=0;mask<(1u<<m.windows.size()) && left()>10;mask++){
                if((mask&mandatory)!=mandatory || (mask&forbidden))continue;
                Mission trial=m;trial.locked.clear();trial.cancelled.clear();
                for(size_t i=0;i<m.windows.size();i++)((mask&(1u<<i))?trial.locked:trial.cancelled).push_back(i);
                auto exact=construct(trial,order,{0,0,1,0});
                if(exact.chosen.size()==trial.locked.size())update(std::move(exact));
            }
        }
        update(construct(m,order,policies[0]));
        for(size_t i=1;i<policies.size() && left()>120;i++){
            if((strategy=="direct" || strategy=="pairs") && policies[i].relay_fraction>0)continue;
            update(construct(m,order,policies[i]));
        }
        if(policies.size()>1 && strategy!="direct"){
            ContactForecast prediction(m,order);
            for(auto policy:policies){
                if(strategy=="pairs" || left()<100)break;
                update(construct(m,order,policy,nullptr,&prediction));
            }
            for(int pass=0;strategy!="mesh" && pass<5 && left()>180;pass++){
                auto bookings=stereo_plan(m,pass);
                for(auto policy:policies){
                    if(left()<80)break;
                    if(strategy=="pairs" && policy.relay_fraction>0)continue;
                    update(construct(m,order,policy,&bookings,strategy!="pairs" && pass%2?&prediction:nullptr));
                }
            }
        }
        std::cout<<"PLAN1 "<<best.chosen.size()<<"\n";for(int id:best.chosen)std::cout<<id<<"\n";
    }catch(const std::exception &e){std::cerr<<e.what()<<"\n";return 2;}
}
