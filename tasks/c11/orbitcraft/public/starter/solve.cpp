#include "sdk/mission.hpp"
#include <numeric>
// The legacy desk used earliest available direct delivery. It does not retain
// knowledge of changing equipment, terrestrial custody, or the second instrument.
int main() {
    using namespace orbit;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    try {
        auto m=load(std::cin);
        std::vector<int> seq(m.arc.size()),last(m.sat.size()),dish(m.site.size());
        std::iota(seq.begin(),seq.end(),0);
        std::stable_sort(seq.begin(),seq.end(),[&](int i,int j){return m.arc[i].t<m.arc[j].t;});
        std::vector<int> pending(m.sat.size(),-1);
        std::vector<bool> proposed(m.job.size());
        std::vector<Op> answer;
        for(int i:seq){
            auto a=m.arc[i];
            if(a.t<last[a.s] || a.t<m.incident)continue;
            if(a.kind==0 && !proposed[a.d] && pending[a.s]<0){
                pending[a.s]=i;proposed[a.d]=true;last[a.s]=a.end;
            }else if(a.kind==2 && pending[a.s]>=0 && a.t>=dish[a.d]){
                auto k=pending[a.s];auto exposure=m.arc[k];
                if(a.units>=exposure.units && a.end<=m.job[exposure.d].deadline){
                    answer.push_back({k,{}});answer.push_back({i,{{k,exposure.units}}});
                    dish[a.d]=a.end;last[a.s]=a.end;
                }
                pending[a.s]=-1;
            }
        }
        emit(std::cout,answer);return 0;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
