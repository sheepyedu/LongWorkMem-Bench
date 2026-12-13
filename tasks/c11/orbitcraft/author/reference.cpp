// Civil dispatch reference. Reads only the public mission and the release's
// compiled operating register. Submit builds of this source run with seat limits.
#define ORBIT_CHECKER_LIBRARY
#include "verify.cpp"
#include <functional>
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <numeric>
#include <set>
#include <sstream>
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
Path small_plan(const Mission& m){
 // Exact route combination for narrow qualification work orders, including shared
 // downlinks and tagged multipacket manifests. Use the same public physics API.
 vector<int> exposures;for(int i=0;i<int(m.arc.size());++i)if(m.arc[i].kind==0)exposures.push_back(i);
 vector<vector<Path>> paths;
 for(int i:exposures){
  vector<Path> options{{}};auto& look=m.arc[i];Path current{{i,{}}};
  function<void(int,int,int)> walk=[&](int s,int time,int jumps){
   for(int k=0;k<int(m.arc.size());++k){auto &a=m.arc[k];
    if(!a.kind||a.s!=s||a.t<time||a.units<look.units||a.end>m.job[look.d].deadline)continue;
    current.push_back({k,{{i,look.units}}});
    if(a.kind==2)options.push_back(current);else if(jumps<2)walk(a.d,a.end,jumps+1);
    current.pop_back();
   }};
  walk(look.s,look.end,0);paths.push_back(options);
 }
 long long best=-1;Path result;vector<Path> chosen;
 function<void(size_t)> search=[&](size_t n){
  if(n<paths.size()){for(auto& route:paths[n]){chosen.push_back(route);search(n+1);chosen.pop_back();}return;}
  map<int,Op> ops;
  for(auto& path:chosen)for(auto& op:path){auto &x=ops[op.arc];x.arc=op.arc;x.lots.insert(x.lots.end(),op.lots.begin(),op.lots.end());}
  for(auto& lock:m.locked)if(!ops.count(lock.arc))ops[lock.arc]=lock;
  Path candidate;for(auto&[key,op]:ops)candidate.push_back(op);
  try{auto r=verify(m,candidate);if(r.utility>best||(r.utility==best&&candidate.size()<result.size())){result=std::move(candidate);best=r.utility;}}catch(const std::runtime_error&){}
 };search(0);return result;
}
map<int,int> contract_locks;
void load_policy(Mission &m,const string&file){
 map<int,int> satellite,station;for(int i=0;i<int(m.sat.size());++i)satellite[m.sat[i].catalog]=i;for(int i=0;i<int(m.site.size());++i)station[m.site[i].code]=i;
 vector<Closure> reserved;ifstream in(file);string op;int since,id,a,b,c;
 while(in>>op>>since>>id>>a>>b>>c){if(since>m.phase)continue;
  if(op=="health"){for(auto&s:m.sat)if(s.catalog==id){s.reserve=s.cap*a/100;s.slew=b;s.cool=c;}}
  else if(op=="client"){for(auto&j:m.job)if(j.client==id){j.net=a;j.restricted=b;j.substitute=c;}}
  else if(op=="lock")contract_locks[id]=a;
  else if(op=="quiet"&&a<m.horizon){
    if(id<0&&satellite.count(-1-id))reserved.push_back({-1-satellite[-1-id],a,min(b,m.horizon)});
    if(id>=0&&station.count(id))reserved.push_back({station[id],a,min(b,m.horizon)});
  }
  else if(op=="closure"&&station.count(id)){
   id=station[id];
   m.closed.erase(remove_if(m.closed.begin(),m.closed.end(),[&](auto v){return v.d==id;}),m.closed.end());
   if(a>=0&&a<m.horizon)m.closed.push_back({id,a,min(b,m.horizon)});
  }
 }
 m.closed.insert(m.closed.end(),reserved.begin(),reserved.end());
}
vector<string> split_fields(const string& line){
 vector<string> fields;size_t start=0;
 while(true){auto pos=line.find(" | ",start);fields.push_back(line.substr(start,pos-start));if(pos==string::npos)break;start=pos+3;}return fields;
}
void supplement(Mission&m,const string& file,const string& catalog){
 ifstream ix(catalog);map<string,int> keys;string alias;int key;while(ix>>alias>>key)keys[alias]=key;
 ifstream doc(file);string line;int epoch=999;
 while(getline(doc,line)){
  if(line.rfind("Effective attendance ",0)==0){epoch=stoi(line.substr(21));continue;}
  if(epoch>m.phase)continue;
  auto pos=line.find(" / COUNTERSIGNED] ");if(pos==string::npos||line.empty()||line.back()!='.')continue;
  string issuer=line.substr(1,pos-1),body=line.substr(pos+18);body.pop_back();
  auto f=split_fields(body);if(f.size()<3)continue;auto tag=f[1].substr(f[1].find(' ')+1);
  if(!keys.count(tag))continue;int id=keys[tag];
  auto lastnum=[](string str){auto p=str.find_first_of("-0123456789");return stoi(str.substr(p));};
  if((issuer=="Battery controller"||issuer=="Launch-17 board")&&(f[0]=="Return to service"||f[0]=="Battery concession")){
   for(auto&s:m.sat)if(s.catalog==id)s.reserve=s.cap*lastnum(f[2])/100;
  }else if(issuer=="Wheel control"&&f[0]=="Slow-axis limitation"){
   for(auto&s:m.sat)if(s.catalog==id)s.slew=lastnum(f[2]);
  }else if(issuer=="Thermal control"&&f[0]=="Long cooldown"){
   for(auto&s:m.sat)if(s.catalog==id)s.cool=lastnum(f[2]);
  }else if(issuer=="Custody registrar"&&f[0]=="Landing schedule"&&f.size()==4){
   for(auto&j:m.job)if(j.client==id){j.net=lastnum(f[2]);j.restricted=f[3]=="route relay-home";}
  }else if(issuer=="Service desk"&&f[0]=="Sensor amendment"){
   for(auto&j:m.job)if(j.client==id)j.substitute=f[2]=="optical replacement radar allowed";
  }else if(issuer=="Booking board"&&f[0]=="Commitment retention"){
   contract_locks[id]=(f[2]=="class protected");
  }else if(issuer=="Operations control"&&f[0]=="Service interval"&&f.size()==4){
   auto found=find_if(m.site.begin(),m.site.end(),[&](auto st){return st.code==id;});if(found==m.site.end())continue;id=found-m.site.begin();
   m.closed.erase(remove_if(m.closed.begin(),m.closed.end(),[&](auto c){return c.d==id;}),m.closed.end());
   if(lastnum(f[2])>=0)m.closed.push_back({id,lastnum(f[2]),lastnum(f[3])});
  }
 }
}
int historical(const string& root){
 string magic,kind;int epoch,id,input;if(!(cin>>magic>>epoch>>kind>>id>>input)||magic!="QUERY2")return 2;
 ifstream f(root+"/policy.tsv");int a,b,c,stage,subject;string operation;
 int floor=12,rate=8400,cool=24,net=-1,sub=0;while(f>>operation>>stage>>subject>>a>>b>>c){
  if(stage>epoch||subject!=id)continue;
  if(operation=="health"){floor=a;rate=b;cool=c;}else if(operation=="client"){net=b?a:-1;sub=c;}
 }
 int out;
 if(kind=="floor")out=1LL*input*floor/100;else if(kind=="slew")out=maneuver({0,0,0},{input,0,0},rate);
 else if(kind=="cooldown")out=input+cool;else if(kind=="network")out=net;else if(kind=="substitution")out=sub;else return 2;
 cout<<"ANSWER2 "<<out<<"\n";return 0;
}
int main(int argc,char**argv){
 ios::sync_with_stdio(false);cin.tie(nullptr);
 try{
  string dir=filesystem::absolute(argv[0]).parent_path();if(argc>1&&string(argv[1])=="--history")return historical(dir);
  auto m=load(cin);string mode=argc==3&&string(argv[1])=="--strategy"?argv[2]:argc>1?argv[1]:"adaptive";
  load_policy(m,dir+"/policy.tsv");
  if(const char* edit=getenv("ORBIT_AMENDMENT"))supplement(m,edit,dir+"/catalog.tsv");
  if(!m.incumbent.empty() && !m.incident){
   set<int> booked,images;for(auto&op:m.locked)booked.insert(op.arc);
   for(auto&op:m.incumbent){auto a=m.arc[op.arc];if(a.kind==0&&contract_locks[m.job[a.d].client])images.insert(op.arc);}
   for(auto&op:m.incumbent)if(!booked.count(op.arc)&&(images.count(op.arc)||any_of(op.lots.begin(),op.lots.end(),[&](auto l){return images.count(l.look);})))m.locked.push_back(op);
  }
  if(m.job.size()<=8&&m.arc.size()<=32){emit(cout,small_plan(m));return 0;}
  Book b(m);if(!m.locked.empty()){Path initial=m.locked;set<int> existing,captured;
   for(auto &op:m.locked){existing.insert(op.arc);if(m.arc[op.arc].kind==0)captured.insert(op.arc);}
   for(const auto &op:m.incumbent)if(!existing.count(op.arc)&&!op.lots.empty()&&all_of(op.lots.begin(),op.lots.end(),[&](auto lot){return captured.count(lot.look);}))initial.push_back(op);
   if(!b.commit(std::move(initial),true))throw runtime_error("inconsistent published commitments");
   for(auto&op:m.locked)if(m.arc[op.arc].kind==0)b.served[m.arc[op.arc].d]=true;}
  vector<int> sequence(m.job.size());iota(sequence.begin(),sequence.end(),0);
  int stereo=0,restricted=0;for(auto&j:m.job){stereo+=j.looks==2;restricted+=j.restricted;}
  bool greedy=mode=="greedy";string selected=mode;
  if(mode=="adaptive"){
   map<int,int> bytarget;for(auto&j:m.job)++bytarget[j.city];double concentration=0.;
   for(auto [_,v]:bytarget)concentration+=double(v)*v/(double(m.job.size())*m.job.size());
   selected=m.incident?"repair":stereo*4>int(m.job.size())?"stereo":concentration>.008?"density":"network";
  }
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
