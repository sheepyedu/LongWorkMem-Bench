#include "mission.hpp"
#include <iostream>
// The starter retains confirmed activities. Replace it with a scheduling algorithm.
int main() {
    try {
        auto shift=orbit::load(std::cin);
        std::cout<<"PLAN1 "<<shift.locked.size()<<"\n";
        for(int id:shift.locked)std::cout<<id<<"\n";
    } catch(const std::exception &e) {
        std::cerr<<e.what()<<"\n";return 2;
    }
}
