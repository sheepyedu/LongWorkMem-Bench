#include "../sdk/mission.hpp"
#include <iostream>
int main(){
    auto m=orbit::load(std::cin);int stereo=0,ground=0,cross=0;
    for(auto &r:m.jobs)stereo+=r.looks==2;
    for(auto &w:m.windows){ground+=w.kind=='G';cross+=w.kind=='X';}
    if(double(cross)/std::max(1,ground)>3.2)std::cout<<"mesh\n";
    else if(double(stereo)/m.jobs.size()>.04)std::cout<<"pairs\n";
    else std::cout<<"direct\n";
}
