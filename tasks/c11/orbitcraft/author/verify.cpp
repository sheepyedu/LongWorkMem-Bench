#include "../public/sdk/mission.hpp"
#include <fstream>
#include <map>
#include <set>
#include <tuple>
using namespace orbit;
struct SatelliteState{
 int clock=0,cooldown=0,load=0,index=0;long long charge;Pose pose{0,0,0};
 std::map<int,int> store;
 explicit SatelliteState(int initial):charge(initial){}
};
struct Report{
 long long utility=0;int fee=0,stereo=0,relay=0,looks=0,ground=0;
 std::vector<int> delivered;
};
void power(SatelliteState &s,const Sat& sat,const std::vector<Solar>& sky,int end,int draw){
 demand(!sky.empty()&&sky[0].t==0,"missing ephemeris");
 while(s.clock<end){
  while(s.index+1<int(sky.size())&&sky[s.index+1].t<=s.clock)++s.index;
  int stop=s.index+1<int(sky.size())?std::min(end,sky[s.index+1].t):end;
  if(stop<=s.clock)throw std::runtime_error("unsorted energy events");
  s.charge=std::min<long long>(sat.cap,s.charge+1LL*(stop-s.clock)*(sky[s.index].level*4-12-draw));
  demand(s.charge>=sat.reserve,"soc_floor");s.clock=stop;
 }
}
std::map<int,int> packets(const Op& op){
 std::map<int,int> m;for(auto v:op.lots){demand(!m.count(v.look),"repeated manifest lot");m[v.look]=v.units;}return m;
}
Report verify(const Mission&m,const std::vector<Op>& plan){
 Report out;std::map<int,int> selected;for(int k=0;k<int(plan.size());++k) selected[plan[k].arc]=k;
 std::set<int> frozen;for(auto& op:m.locked)frozen.insert(op.arc);
 for(auto [i,k]:selected)demand(m.arc[i].t>=m.incident||frozen.count(i),"past_is_sealed");
 for(const auto& lock:m.locked){auto it=selected.find(lock.arc);demand(it!=selected.end()&&packets(plan[it->second])==packets(lock),"locked_commitment");}
 std::vector<bool> blocked(m.arc.size());for(auto id:m.cloudy)blocked[id]=true;
 std::vector<std::vector<Solar>> sky(m.sat.size());for(auto v:m.solar)sky[v.s].push_back(v);
 std::vector<SatelliteState> state;for(auto s:m.sat)state.emplace_back(s.initial);
 std::vector<std::vector<std::pair<int,int>>> dishes;for(auto s:m.site)dishes.emplace_back(s.ant,std::pair<int,int>{-45,-1});
 std::vector<int> landed(m.arc.size()),via(m.arc.size());std::vector<std::vector<int>> ready(m.job.size());
 std::vector<std::tuple<int,int,int>> events;
 for(auto [id,i]:selected){auto a=m.arc[id];events.emplace_back(a.t,1,id);events.emplace_back(a.end,0,id);}
 std::sort(events.begin(),events.end());
 for(auto [t,open,id]:events){
  const auto& op=plan[selected.at(id)];auto &a=m.arc[op.arc];auto &src=state[a.s];
  if(open){
   auto occupy=[&](int who,bool rx){
    for(auto c:m.closed)if(c.d==-1-who)demand(!(a.t<c.end&&a.end>c.t),"qualification_reservation");
    auto &s=state[who];auto &sat=m.sat[who];int slew=maneuver(s.pose,pointing(a,rx),sat.slew);
    demand(s.clock+slew<=a.t,"slew_or_overlap");power(s,sat,sky[who],a.t-slew,0);
    power(s,sat,sky[who],a.t,15);power(s,sat,sky[who],a.end,rx?(a.watts+1)/2:a.watts);
    s.pose=pointing(a,rx);
   };occupy(a.s,false);
   if(a.kind==1){demand(a.s!=a.d,"self_relay");occupy(a.d,true);}
   if(a.kind==1||(a.kind==0&&m.sat[a.s].shell==2)){
     demand(t>=src.cooldown,"thermal_cooldown");src.cooldown=a.end+m.sat[a.s].cool;
   }
   if(a.kind==0){
    demand(op.lots.empty()&&m.sat[a.s].shell!=4,"instrument");
    auto j=m.job[a.d];bool radar=m.sat[a.s].shell==2;
    demand(radar||!blocked[op.arc],"cloud_visibility");
    demand((j.mode==1&&radar)||(j.mode==0&&(!radar||j.substitute)),"payload_contract");
   }else{
    auto cargo=packets(op);long long units=0;
    for(auto [look,qty]:cargo){
     demand(m.arc[look].kind==0&&src.store[look]>=qty,"custody");units+=qty;
     if(a.kind==2){const auto &j=m.job[m.arc[look].d];if(j.restricted){
       demand(m.site[a.d].net==j.net&&m.site[a.d].code<34&&m.sat[a.s].shell==4,"sovereignty");
     }}
    }
    demand(units<=a.units&&units>0,"link_capacity");
    if(a.kind==2){
     for(auto c:m.closed)if(c.d==a.d)demand(!(a.t<c.end&&a.end>c.t),"station_maintenance");
     auto &pool=dishes[a.d];auto available=[&](auto v){return v.first+(v.second==a.s?0:45)<=t;};
     auto it=std::find_if(pool.begin(),pool.end(),[&](auto v){return v.second==a.s&&available(v);});
     if(it==pool.end())it=std::min_element(pool.begin(),pool.end(),[&](auto x,auto y){return x.first<y.first;});
     demand(available(*it),"antenna_reacquisition");*it={a.end,a.s};out.ground++;
     if(m.site[a.d].tariff){int minutes=(a.end-a.t+59)/60;out.fee+=m.site[a.d].tariff*(minutes+(t/3600>=8?1:0));}
    }
   }
  }else if(a.kind==0){
   src.store[op.arc]=a.units;src.load+=a.units;demand(src.load<=m.sat[a.s].buffer,"storage");out.looks++;
  }else{
   for(auto v:op.lots){
    src.store[v.look]-=v.units;src.load-=v.units;
    if(a.kind==1){auto &dst=state[a.d];dst.store[v.look]+=v.units;dst.load+=v.units;demand(dst.load<=m.sat[a.d].buffer,"relay_storage");via[v.look]=1;}
    else if(t<=m.job[m.arc[v.look].d].deadline){
      landed[v.look]+=v.units;if(landed[v.look]==m.arc[v.look].units)ready[m.arc[v.look].d].push_back(v.look);
    }
   }
  }
 }
 for(int i=0;i<int(state.size());++i)power(state[i],m.sat[i],sky[i],m.horizon,0);
 for(int j=0;j<int(m.job.size());++j){
  bool fulfilled=m.job[j].looks==1&&!ready[j].empty();bool routed=false;
  for(int i:ready[j]){routed|=bool(via[i]);if(m.job[j].looks==2)for(int b:ready[j]){
    if(m.sat[m.arc[i].s].plane!=m.sat[m.arc[b].s].plane&&std::abs(m.arc[i].t-m.arc[b].t)<=90)fulfilled=true;
  }}
  if(m.job[j].looks==2&&ready[j].size()>=2)demand(fulfilled,"stereo_geometry");
  if(fulfilled){out.delivered.push_back(j);out.utility+=m.job[j].value;out.stereo+=m.job[j].looks==2;out.relay+=routed&&m.job[j].restricted;}
 }
 out.utility-=out.fee;return out;
}
#ifndef ORBIT_CHECKER_LIBRARY
int main(int argc,char**argv){
 if(argc!=3)return 2;std::ifstream mfile(argv[1]);if(!mfile)return 3;
 Mission m;try{m=load(mfile);}catch(const std::exception&e){std::cerr<<e.what();return 3;}
 try{std::ifstream file(argv[2]);if(!file)throw std::runtime_error("missing plan");
  auto r=verify(m,plan(file,m.arc.size()));std::cout<<"{\"valid\":true,\"value\":"<<r.utility<<",\"fee\":"<<r.fee<<",\"stereo\":"<<r.stereo<<",\"relay\":"<<r.relay<<",\"images\":"<<r.looks<<",\"downlinks\":"<<r.ground<<",\"served\":[";
  for(size_t i=0;i<r.delivered.size();++i){if(i)std::cout<<',';std::cout<<r.delivered[i];}std::cout<<"]}\n";
 }catch(const std::exception&e){std::cout<<"{\"valid\":false,\"value\":0,\"reason\":\""<<e.what()<<"\"}\n";}
}

#endif
