#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>
namespace orbit {
struct Sat { int catalog,shell,plane,cap,initial,reserve,buffer,slew,cool; };
struct Site { int code,net,ant,tariff; };
struct Job { int city,client,value,size,deadline,looks,mode,net,restricted,substitute; };
struct Arc { int kind,s,d,t,end,roll,pitch,yaw,rxroll,rxpitch,rxyaw,watts,units; };
struct Solar {int s,t,level;};
struct Closure {int d,t,end;};
struct Lot {int look,units;};
struct Op {int arc; std::vector<Lot> lots;};
struct Mission {
 int horizon,phase,incident; std::vector<Sat> sat; std::vector<Site> site; std::vector<Job> job; std::vector<Arc> arc;
 std::vector<Solar> solar; std::vector<Closure> closed; std::vector<Op> locked,incumbent; std::vector<int> cloudy;
};
template<typename... T> void read(std::istream& in,T&... x) {
 if(!(in>>...>>x)) throw std::runtime_error("incomplete or malformed record");
}
inline void demand(bool b,const char *msg){if(!b)throw std::runtime_error(msg);}
inline Op operation(std::istream& in,int count){
 int a,n;read(in,a,n);demand(a>=0&&a<count&&n>=0&&n<=8192,"operation range");
 Op op{a,{}};op.lots.resize(n);for(auto &v:op.lots){read(in,v.look,v.units);demand(v.look>=0&&v.look<count&&v.units>0&&v.units<=100000,"packet range");}return op;
}
inline Mission load(std::istream& in){
 Mission m{};std::string magic;int ns,ng,nj,na,np,nc,nl,nh,nw;
 read(in,magic,m.horizon,m.phase,m.incident,ns,ng,nj,na,np,nc,nl,nh,nw);
 demand(magic=="ORBIT2"&&m.horizon>0&&m.horizon<=43200&&m.phase>=1&&m.phase<=5&&m.incident>=0&&m.incident<=m.horizon,"header");
 demand(ns>0&&ns<=240&&ng>0&&ng<=42&&nj>0&&nj<=8240&&na>=0&&na<=500000&&np>=0&&np<=200000&&nc>=0&&nc<=10000&&nl>=0&&nl<=na&&nh>=0&&nh<=na&&nw>=0&&nw<=na,"dimensions");
 m.sat.resize(ns);m.site.resize(ng);m.job.resize(nj);m.arc.resize(na);m.solar.resize(np);m.closed.resize(nc);m.cloudy.resize(nw);
 for(auto &v:m.sat){read(in,v.catalog,v.shell,v.plane,v.cap,v.initial,v.reserve,v.buffer,v.slew,v.cool);demand(v.shell>=1&&v.shell<=4&&v.plane>=1&&v.cap>=v.initial&&v.initial>=v.reserve&&v.slew>0,"satellite");}
 for(auto &v:m.site){read(in,v.code,v.net,v.ant,v.tariff);demand(v.ant>=1&&v.ant<=4&&v.tariff>=0,"station");}
 for(auto &v:m.job){read(in,v.city,v.client,v.value,v.size,v.deadline,v.looks,v.mode,v.net,v.restricted,v.substitute);demand(v.value>0&&v.size>0&&(v.looks==1||v.looks==2),"request");}
 for(auto &v:m.arc){read(in,v.kind,v.s,v.d,v.t,v.end,v.roll,v.pitch,v.yaw,v.rxroll,v.rxpitch,v.rxyaw,v.watts,v.units);
 demand(v.kind>=0&&v.kind<=2&&v.s>=0&&v.s<ns&&v.d>=0&&v.d<(v.kind==2?ng:v.kind==1?ns:nj)&&v.t>=0&&v.end<=m.horizon&&v.t<v.end&&v.watts>=0&&v.units>0,"opportunity");}
 for(auto &v:m.solar){read(in,v.s,v.t,v.level);demand(v.s>=0&&v.s<ns&&v.t>=0&&v.t<=m.horizon&&v.level>=0&&v.level<=10,"sunlight");}
 for(auto &v:m.closed){read(in,v.d,v.t,v.end);demand(v.d>=-ns&&v.d<ng&&v.t<v.end,"closure");}
 for(int i=0;i<nl;++i)m.locked.push_back(operation(in,na));
 for(int i=0;i<nh;++i)m.incumbent.push_back(operation(in,na));
 for(auto &v:m.cloudy){read(in,v);demand(v>=0&&v<na,"cloud");}
 std::string extra;demand(!(in>>extra),"unexpected input");return m;
}
inline std::vector<Op> plan(std::istream& in,int na){
 std::string magic;int n;read(in,magic,n);demand(magic=="PLAN2"&&n>=0&&n<=na,"plan header");
 std::vector<Op> out;out.reserve(n);std::vector<bool> seen(na);for(int i=0;i<n;i++){auto r=operation(in,na);demand(!seen[r.arc],"repeated arc");seen[r.arc]=true;out.push_back(std::move(r));}
 std::string extra;demand(!(in>>extra),"unexpected plan trailer");return out;
}
inline void emit(std::ostream& o,const std::vector<Op>& v){
 o<<"PLAN2 "<<v.size()<<'\n';for(const auto &op:v){o<<op.arc<<' '<<op.lots.size();for(auto l:op.lots)o<<' '<<l.look<<' '<<l.units;o<<'\n';}
}
using Pose=std::array<int,3>;
inline Pose pointing(const Arc& v,bool rx){return rx?Pose{v.rxroll,v.rxpitch,v.rxyaw}:Pose{v.roll,v.pitch,v.yaw};}
inline int maneuver(Pose a,Pose b,int rate){
 int d=0;for(int i=0;i<3;i++)d=std::max(d,std::abs(a[i]-b[i]));
 if(!d)return 0;
 return int(std::ceil(double(d)/rate+std::sqrt(double(d)/6000.)))+(rate<8000?4:2);
}
} // namespace orbit
