#pragma once
#include <algorithm>
#include <cmath>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

// Public wire format. All times are integer seconds since shift start.
namespace orbit {
struct Satellite {
    int capacity, initial_energy, reserve, buffer, charge_rate, idle_rate;
    int year_phase, eclipse_period, eclipse_length, slew_mdeg_per_s, cooldown;
};
struct Request { int value, units, deadline, looks; };
struct Window {
    char kind; // I=image, X=inter-satellite transfer, G=ground contact
    int source, target, start, end, roll, pitch, energy_rate, units;
};
struct Mission {
    int horizon, sites;
    std::vector<Satellite> fleet;
    std::vector<Request> jobs;
    std::vector<Window> windows;
    std::vector<int> locked, cancelled;
};
template<class... T> void read(std::istream &s, T&... fields) {
    if (!(s >> ... >> fields)) throw std::runtime_error("incomplete mission record");
}
inline Mission load(std::istream &s) {
    Mission m; std::string signature; int ns,nj,nw,nl,nc;
    read(s,signature,m.horizon,m.sites,ns,nj,nw,nl,nc);
    if (signature!="ORBIT1" || ns<1 || ns>120 || nj<1 || nj>4000 || nw<0 || nw>500000
        || m.sites<1 || m.sites>18 || nl<0 || nc<0 || nl>nw || nc>nw
        || m.horizon<1 || m.horizon>43200) throw std::runtime_error("bad mission header");
    m.fleet.resize(ns); m.jobs.resize(nj); m.windows.resize(nw);
    for(auto &a:m.fleet) {
        read(s,a.capacity,a.initial_energy,a.reserve,a.buffer,a.charge_rate,a.idle_rate,
             a.year_phase,a.eclipse_period,a.eclipse_length,a.slew_mdeg_per_s,a.cooldown);
        if (a.eclipse_period<=0 || a.eclipse_length<0 || a.eclipse_length>a.eclipse_period
            || a.initial_energy<a.reserve || a.capacity<a.initial_energy || a.slew_mdeg_per_s<=0)
            throw std::runtime_error("bad spacecraft specification");
    }
    for(auto &a:m.jobs) {
        read(s,a.value,a.units,a.deadline,a.looks);
        if (a.value<=0 || a.units<=0 || a.deadline<0 || a.deadline>m.horizon || (a.looks!=1 && a.looks!=2))
            throw std::runtime_error("bad request specification");
    }
    for(auto &w:m.windows) {
        read(s,w.kind,w.source,w.target,w.start,w.end,w.roll,w.pitch,w.energy_rate,w.units);
        int targets=w.kind=='G'?m.sites:w.kind=='I'?nj:ns;
        if ((w.kind!='G'&&w.kind!='X'&&w.kind!='I') || w.source<0 || w.source>=ns
            || w.target<0 || w.target>=targets || (w.kind=='X'&&w.target==w.source)
            || w.start<0 || w.end>m.horizon || w.start>=w.end || w.energy_rate<0 || w.units<=0)
            throw std::runtime_error("bad opportunity");
    }
    for(auto *ids:{&m.locked,&m.cancelled}) {
        ids->resize(ids==&m.locked?nl:nc);
        for(int &i:*ids){read(s,i);if(i<0||i>=nw)throw std::runtime_error("bad opportunity id");}
    }
    std::string extra;if(s>>extra)throw std::runtime_error("unexpected mission trailer");
    return m;
}
// Angular separation between two boresights, followed by triangular settling overhead.
inline int slew_seconds(int r1,int p1,int r2,int p2,int rate) {
    if(r1==r2 && p1==p2)return 0;
    constexpr double rad=3.14159265358979323846/180000.;
    double a=std::sin(p1*rad)*std::sin(p2*rad)+std::cos(p1*rad)*std::cos(p2*rad)*std::cos((r1-r2)*rad);
    double angle=std::acos(std::clamp(a,-1.,1.))/rad;
    return int(std::ceil(angle/rate + std::sqrt(angle/1000.)));
}
}
