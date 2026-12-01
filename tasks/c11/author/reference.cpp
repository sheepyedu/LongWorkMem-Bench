// Civil dispatch reference. Reads only the public mission and the release's
// compiled operating register. Submit builds of this source run with seat limits.
#include "../public/sdk/mission.hpp"
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <numeric>
#include <set>
#include <tuple>
using namespace orbit;
using namespace std;
struct Use {int arc;bool rx;};
using Path=vector<Op>;
struct Book {
 const Mission&m; vector<vector<Use>> bysat;vector<vector<int>> bystation;
 vector<vector<pair<int,int>>> quiet,sitequiet;vector<vector<Solar>> sun;vector<Path> transactions;
 vector<bool> used,served,cloud;vector<vector<int>> look,down,link;
 explicit Book(const Mission&ref):m(ref),bysat(m.sat.size()),bystation(m.site.size()),
 quiet(m.sat.size()),sitequiet(m.site.size()),sun(m.sat.size()),used(m.arc.size()),served(m.job.size()),cloud(m.arc.size()),
 look(m.job.size()),down(m.sat.size()),link(m.sat.size()){
  for(auto c:m.closed){(c.d<0?quiet[-1-c.d]:sitequiet[c.d]).emplace_back(c.t,c.end);}
  for(auto b:m.cloudy)cloud[b]=true;for(auto z:m.solar)sun[z.s].push_back(z);
  for(int i=0;i<(int)m.arc.size();i++){auto a=m.arc[i];
   if(a.kind==0)look[a.d].push_back(i);else if(a.kind==1)link[a.s].push_back(i);else down[a.s].push_back(i);}
  auto order=[&](int a,int b){return tie(m.arc[a].t,a)<tie(m.arc[b].t,b);};
  for(auto& v:look)sort(v.begin(),v.end(),order);for(auto&v:down)sort(v.begin(),v.end(),order);for(auto&v:link)sort(v.begin(),v.end(),order);
 }
 bool fit(int id,int sat,bool rx)const{
  auto &arr=bysat[sat];auto &a=m.arc[id];auto pos=pointing(a,rx);
  for(auto [l,h]:quiet[sat])if(a.t<h&&a.end>l)return false;
  auto it=lower_bound(arr.begin(),arr.end(),a.t,[&](Use u,int t){return m.arc[u.arc].t<t;});
  int end=0,cool=0;Pose pre{0,0,0};
  if(it!=arr.begin()){auto u=*prev(it);pre=pointing(m.arc[u.arc],u.rx);end=m.arc[u.arc].end;}
  if(a.t-end<maneuver(pre,pos,m.sat[sat].slew))return false;
  if(it!=arr.end()&&m.arc[it->arc].t-a.end<maneuver(pos,pointing(m.arc[it->arc],it->rx),m.sat[sat].slew))return false;
  auto hot=[&](const Arc&v,bool receiving){return !receiving&&(v.kind==1||(v.kind==0&&m.sat[sat].shell==2));};
  if(hot(a,rx)){
   for(auto p=it;p!=arr.begin();){auto u=*--p;if(m.arc[u.arc].end+m.sat[sat].cool<=a.t)break;if(hot(m.arc[u.arc],u.rx))return false;}
   for(auto p=it;p!=arr.end()&&m.arc[p->arc].t<a.end+m.sat[sat].cool;++p)if(hot(m.arc[p->arc],p->rx))return false;
  }
  return true;
 }
 bool groundok(int id)const{
  auto &a=m.arc[id];for(auto [l,h]:sitequiet[a.d])if(a.t<h&&a.end>l)return false;
  // Reserving a dish for 45s after every contact is conservative even if retargeting the same satellite.
  vector<pair<int,int>> events{{a.t,1},{a.end+45,-1}};
  for(int i:bystation[a.d]){auto&w=m.arc[i];if(w.t<a.end+45&&w.end+45>a.t){events.emplace_back(max(w.t,a.t),1);events.emplace_back(min(w.end+45,a.end+45),-1);}}
  sort(events.begin(),events.end());int n=0;for(auto [t,d]:events)if((n+=d)>m.site[a.d].ant)return false;return true;
 }
 void use(int id,bool insert){
  auto&a=m.arc[id];used[id]=insert;
  auto change=[&](int s,bool rx){auto&v=bysat[s];auto it=lower_bound(v.begin(),v.end(),a.t,[&](Use u,int t){return m.arc[u.arc].t<t;});if(insert)v.insert(it,{id,rx});else v.erase(it);};
  change(a.s,false);if(a.kind==1)change(a.d,true);
  if(a.kind==2){auto&v=bystation[a.d];if(insert)v.push_back(id);else v.erase(find(v.begin(),v.end(),id));}
 }
 bool resource(int sat,const Path& extra)const{
  auto&a=m.sat[sat];auto&sky=sun[sat];int t=0,k=0;long long power=a.initial;
  auto step=[&](int end,int draw){while(t<end){while(k+1<(int)sky.size()&&sky[k+1].t<=t)++k;
    int n=k+1<(int)sky.size()?min(end,sky[k+1].t):end;power=min<long long>(a.cap,power+1LL*(n-t)*(sky[k].level*4-12-draw));t=n;if(power<a.reserve)return false;}return true;};
  Pose last{0,0,0};for(auto u:bysat[sat]){auto&w=m.arc[u.arc];auto p=pointing(w,u.rx);
   if(!step(w.t-maneuver(last,p,a.slew),0)||!step(w.t,15)||!step(w.end,u.rx?(w.watts+1)/2:w.watts))return false;last=p;}
  return step(m.horizon,0);
 }
 vector<vector<pair<int,int>>> storage;
 bool commit(Path path,bool mandatory=false){
  if(storage.empty())storage.resize(m.sat.size());vector<int>added;set<int> touched;
  map<int,vector<pair<int,int>>> flow;
  bool valid=true;
  for(auto &op:path){auto&w=m.arc[op.arc];
   if(used[op.arc]||!fit(op.arc,w.s,false)||(w.kind==1&&!fit(op.arc,w.d,true))||(w.kind==2&&!groundok(op.arc))){valid=false;break;}
   use(op.arc,true);added.push_back(op.arc);touched.insert(w.s);if(w.kind==1)touched.insert(w.d);
   int q=0;for(auto lot:op.lots)q+=lot.units;
   flow[w.s].push_back({w.end,w.kind==0?w.units:-q});if(w.kind==1)flow[w.d].push_back({w.end,q});
  }
  if(valid){for(int s:touched){
    auto f=storage[s];f.insert(f.end(),flow[s].begin(),flow[s].end());sort(f.begin(),f.end());int load=0;
    for(auto e:f)if((load+=e.second)>m.sat[s].buffer||load<0){valid=false;break;}
    if(!valid||!resource(s,path)){valid=false;break;}
  }}
  if(!valid){for(auto it=added.rbegin();it!=added.rend();++it)use(*it,false);return false;}
  for(auto&[s,f]:flow)storage[s].insert(storage[s].end(),f.begin(),f.end());
  transactions.push_back(std::move(path));return true;
 }
 int ground(int sat,int t,int deadline,int i,int restricted,int depth)const{
  auto&j=m.job[m.arc[i].d];if(restricted&&m.sat[sat].shell!=4)return -1;
  const auto&v=down[sat];auto it=lower_bound(v.begin(),v.end(),t,[&](int a,int tt){return m.arc[a].t<tt;});
  for(;it!=v.end()&&depth>0;++it){auto&w=m.arc[*it];if(w.end>deadline)break;
   if(used[*it]||(restricted&&(m.site[w.d].net!=j.net||m.site[w.d].code>=34)))continue;
   --depth;if(groundok(*it)&&fit(*it,sat,false))return *it;
  }return -1;
 }
 Path route(int i,bool relay,int depth)const{
  auto&a=m.arc[i];auto&j=m.job[a.d];bool radar=m.sat[a.s].shell==2;
  if(a.t<m.incident||used[i]||(!radar&&cloud[i])||(radar&&j.mode==0&&!j.substitute)||(!radar&&j.mode==1)||!fit(i,a.s,false))return {};
  Path p{{i,{}}};int d=ground(a.s,a.end+45,j.deadline,i,j.restricted,depth);
  if(d>=0){p.push_back({d,{{i,a.units}}});return p;}
  if(!relay)return {};
  const auto&v=link[a.s];auto it=lower_bound(v.begin(),v.end(),a.end+45,[&](int w,int t){return m.arc[w].t<t;});
  for(;it!=v.end()&&depth>0;++it){auto &x=m.arc[*it];if(x.t>j.deadline)break;
   if(used[*it]||a.units>x.units||!fit(*it,x.s,false)||!fit(*it,x.d,true))continue;--depth;
   d=ground(x.d,x.end+45,j.deadline,i,j.restricted,20);if(d>=0){
     p.push_back({*it,{{i,a.units}}});p.push_back({d,{{i,a.units}}});return p;}
  }return {};
 }
 Path flatten()const{Path out;for(auto&v:transactions)out.insert(out.end(),v.begin(),v.end());return out;}
};
void load_policy(Mission &m,const string&file){
 vector<Closure> reserved;ifstream in(file);string op;int since,id,a,b,c;
 while(in>>op>>since>>id>>a>>b>>c){if(since>m.phase)continue;
  if(op=="health"){for(auto&s:m.sat)if(s.catalog==id){s.reserve=s.cap*a/100;s.slew=b;s.cool=c;}}
  else if(op=="client"){for(auto&j:m.job)if(j.client==id){j.net=a;j.restricted=b;j.substitute=c;}}
  else if(op=="quiet"&&id>=-int(m.sat.size())&&id<int(m.site.size())&&a<m.horizon)reserved.push_back({id,a,min(b,m.horizon)});
  else if(op=="closure"&&id<int(m.site.size())){
   m.closed.erase(remove_if(m.closed.begin(),m.closed.end(),[&](auto v){return v.d==id;}),m.closed.end());
   if(a>=0&&a<m.horizon)m.closed.push_back({id,a,min(b,m.horizon)});
  }
 }
 m.closed.insert(m.closed.end(),reserved.begin(),reserved.end());
}
int main(int argc,char**argv){
 ios::sync_with_stdio(false);cin.tie(nullptr);
 try{
  auto m=load(cin);string mode=argc>1?argv[1]:"adaptive";
  string dir=filesystem::absolute(argv[0]).parent_path();load_policy(m,dir+"/policy.tsv");
  if(const char* edit=getenv("ORBIT_AMENDMENT"))load_policy(m,edit);
  Book b(m);if(!m.locked.empty()){Path initial=m.locked;set<int> existing,captured;
   for(auto &op:m.locked){existing.insert(op.arc);if(m.arc[op.arc].kind==0)captured.insert(op.arc);}
   for(const auto &op:m.incumbent)if(!existing.count(op.arc)&&!op.lots.empty()&&all_of(op.lots.begin(),op.lots.end(),[&](auto lot){return captured.count(lot.look);}))initial.push_back(op);
   if(!b.commit(std::move(initial),true))throw runtime_error("inconsistent published commitments");
   for(auto&op:m.locked)if(m.arc[op.arc].kind==0)b.served[m.arc[op.arc].d]=true;}
  vector<int> sequence(m.job.size());iota(sequence.begin(),sequence.end(),0);
  int stereo=0,restricted=0;for(auto&j:m.job){stereo+=j.looks==2;restricted+=j.restricted;}
  bool greedy=mode=="greedy";string selected=mode;
  if(mode=="adaptive")selected=m.phase==4?"repair":stereo*4>int(m.job.size())?"stereo":restricted*5>int(m.job.size())?"network":"density";
  if(const char* file=getenv("ORBIT_BRANCH")){ofstream f(file);f<<selected<<'\n';}
  auto priority=[&](int id){auto&j=m.job[id];double scale=selected=="stereo"?1.2:selected=="network"?1.75:2.3;
    return j.value/(1.+(j.looks-1)*scale+j.size*(selected=="network"?.035:.008)+j.restricted*.45);};
  if(!greedy)stable_sort(sequence.begin(),sequence.end(),[&](int a,int c){return priority(a)>priority(c);});
  auto save=[&]{if(const char*f=getenv("ORBIT_INCUMBENT")){string tmp=string(f)+".tmp";{ofstream o(tmp);emit(o,b.flatten());}rename(tmp.c_str(),f);}};
  save();
  int quota=greedy?1:selected=="repair"?3:6;
  for(size_t step=0;step<sequence.size();++step){
   int id=sequence[step];if(b.served[id])continue;auto&j=m.job[id];int attempts=0;
   for(int i:b.look[id]){auto p=b.route(i,!greedy,greedy?4:18);if(p.empty())continue;
    if(j.looks==2){bool ok=false;for(int h:b.look[id]){auto&a=m.arc[i];auto&d=m.arc[h];
     if(m.sat[a.s].plane==m.sat[d.s].plane||std::abs(a.t-d.t)>90)continue;
     auto q=b.route(h,!greedy,14);if(q.empty())continue;Path both=p;both.insert(both.end(),q.begin(),q.end());if(b.commit(std::move(both))){ok=true;break;}}
     if(ok){b.served[id]=true;break;}
    }else if(b.commit(std::move(p))){b.served[id]=true;break;}
    if(++attempts>=quota)break;
   }if(step%256==255)save();
  }
  emit(cout,b.flatten());return 0;
 }catch(const exception&e){cerr<<e.what()<<'\n';return 2;}
}
