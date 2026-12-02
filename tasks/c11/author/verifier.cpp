#include "../sdk/mission.hpp"
#include <deque>
#include <iostream>
#include <set>
#include <tuple>

using namespace orbit;
struct Lot { int image, units; };
struct State {
    int time=0, energy, roll=0, pitch=0, next_transmit=0, filled=0;
    std::deque<Lot> queue;
    explicit State(int e):energy(e){}
};
struct Invalid: std::runtime_error { using std::runtime_error::runtime_error; };
static void require(bool ok,const char *code) { if(!ok) throw Invalid(code); }
static void integrate(State &s,const Satellite &a,int end,int load) {
    while(s.time<end) {
        int phase=(s.time+a.year_phase)%a.eclipse_period;
        bool dark=phase<a.eclipse_length;
        int step=std::min(end-s.time,(dark?a.eclipse_length:a.eclipse_period)-phase);
        int delta=(dark?0:a.charge_rate)-a.idle_rate-load;
        s.energy=std::min<long long>(a.capacity,s.energy+1LL*step*delta);
        require(s.energy>=a.reserve,"energy_reserve"); s.time+=step;
    }
}
static long long evaluate(const Mission &m,const std::set<int> &chosen) {
    for(int id:m.locked)require(chosen.count(id),"locked_commitment");
    for(int id:m.cancelled)require(!chosen.count(id),"unavailable_window");
    std::vector<State> states;for(auto &a:m.fleet)states.emplace_back(a.initial_energy);
    std::vector<int> ground_free(m.sites),landed(m.windows.size());
    std::vector<std::vector<int>> delivered(m.jobs.size());
    // Only endpoints of non-overlapping intervals can affect an instrument.
    // A completion at t is visible to all operations starting at t.
    std::vector<std::tuple<int,int,int>> events;
    for(int id:chosen) {
        const auto &w=m.windows.at(id); events.emplace_back(w.start,1,id);events.emplace_back(w.end,0,id);
    }
    std::sort(events.begin(),events.end());
    for(const auto &event:events) {
        const int t=std::get<0>(event), start=std::get<1>(event), id=std::get<2>(event);
        const auto &w=m.windows[id];State &s=states[w.source];
        if(start) {
            auto occupy=[&](int sat,int load) {
                State &z=states[sat];const auto &a=m.fleet[sat];
                require(z.time<=t,"spacecraft_overlap");
                require(t-z.time>=slew_seconds(z.roll,z.pitch,w.roll,w.pitch,a.slew_mdeg_per_s),"slew");
                integrate(z,a,t,0);integrate(z,a,w.end,load);z.roll=w.roll;z.pitch=w.pitch;
            };
            occupy(w.source,w.energy_rate);
            if(w.kind=='X')occupy(w.target,(w.energy_rate+1)/2);
            if(w.kind=='G'){
                require(ground_free[w.target]<=t,"station_overlap");ground_free[w.target]=w.end;
            }
            if(w.kind!='I'){
                require(t>=s.next_transmit,"cooldown");s.next_transmit=w.end+m.fleet[w.source].cooldown;
            }
            continue;
        }
        if(w.kind=='I'){
            int size=m.jobs[w.target].units;s.queue.push_back({id,size});s.filled+=size;
            require(s.filled<=m.fleet[w.source].buffer,"buffer_capacity");continue;
        }
        int capacity=w.units;
        while(capacity && !s.queue.empty()){
            auto &lot=s.queue.front();int moved=std::min(capacity,lot.units);
            if(w.kind=='X'){
                auto &d=states[w.target];d.queue.push_back({lot.image,moved});d.filled+=moved;
                require(d.filled<=m.fleet[w.target].buffer,"relay_capacity");
            }else{
                const auto &exposure=m.windows[lot.image];const auto &job=m.jobs[exposure.target];
                landed[lot.image]+=moved;
                if(landed[lot.image]==job.units && t<=job.deadline)
                    delivered[exposure.target].push_back(lot.image);
            }
            capacity-=moved;s.filled-=moved;lot.units-=moved;
            if(!lot.units)s.queue.pop_front();
        }
    }
    for(size_t i=0;i<states.size();i++)integrate(states[i],m.fleet[i],m.horizon,0);
    long long value=0;
    for(size_t k=0;k<delivered.size();k++){
        auto &v=delivered[k];bool served=!v.empty() && m.jobs[k].looks==1;
        if(m.jobs[k].looks==2){
            for(size_t i=0;i<v.size()&&!served;i++)for(size_t j=0;j<i;j++){
                auto &a=m.windows[v[i]], &b=m.windows[v[j]];
                if(a.source!=b.source && std::abs(a.start-b.start)<=90){served=true;break;}
            }
        }
        if(served)value+=m.jobs[k].value;
    }
    return value;
}
int main(int argc,char **argv){
    if(argc!=3)return 2;
    try{
        std::ifstream mission(argv[1]);auto m=load(mission);std::ifstream plan(argv[2]);
        std::string magic;long long n;
        require(bool(plan>>magic>>n)&&magic=="PLAN1"&&n>=0&&n<=(long long)m.windows.size(),"plan_header");
        std::set<int> chosen;
        for(long long i=0;i<n;i++){
            long long id;require(bool(plan>>id)&&id>=0&&id<(long long)m.windows.size(),"window_id");
            require(chosen.insert(int(id)).second,"duplicate_window");
        }
        std::string extra;require(!(plan>>extra),"plan_trailer");
        auto v=evaluate(m,chosen);std::cout<<"{\"valid\":true,\"value\":"<<v<<"}\n";
    }catch(const Invalid &e){
        std::cout<<"{\"valid\":false,\"value\":0,\"reason\":\""<<e.what()<<"\"}\n";
    }catch(const std::exception &e){std::cerr<<e.what()<<"\n";return 2;}
}
