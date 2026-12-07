#include "aero.hpp"
#include <numeric>
#include <stdexcept>

namespace aero {
namespace {

using Edge = std::pair<Index, Index>;

std::vector<Index> candidates(const Mesh& mesh, const State& state, const Config& config) {
    const std::vector<Real> unset(mesh.faces.size(),std::numeric_limits<Real>::quiet_NaN());
    Stencil stencil(mesh,false);
    const auto du = stencil.gradient(mesh,state.fields[1],unset);
    const auto dv = stencil.gradient(mesh,state.fields[2],unset);
    const auto dw = stencil.gradient(mesh,state.fields[3],unset);
    const auto dp = stencil.gradient(mesh,state.fields[4],unset);
    std::vector<Real> indicator(mesh.cells.size());
    std::vector<Index> order(mesh.cells.size());
    std::iota(order.begin(),order.end(),0);
    const auto uref = std::max(1e-10,norm(config.velocity));
    const auto pref = config.compressible ? config.pressure : config.density*uref*uref;
    for (Index i : order) {
        const Vec curl{dw[i].y-dv[i].z, du[i].z-dw[i].x,dv[i].x-du[i].y};
        const auto& cell = mesh.cells[i];
        const Real h = std::cbrt(cell.volume);
        const Real strain = std::abs(du[i].x+dv[i].y+dw[i].z);
        const Real pressure_jump = h*norm(dp[i])/std::max(1e-20,pref);
        indicator[i] = config.compressible ?
            pressure_jump*(1+std::min(2.,h*strain/uref)) : h*norm(curl)/uref+0.1*pressure_jump;
    }
    std::stable_sort(order.begin(),order.end(),[&](Index a,Index b) {
        if (indicator[a] != indicator[b]) return indicator[a] > indicator[b];
        return mesh.cells[a].id < mesh.cells[b].id;
    });
    std::vector<Index> result;
    const auto max_marked = std::max<std::size_t>(1,mesh.cells.size()/60);
    auto predicted = mesh.cells.size();
    for (Index i : order) {
        if (indicator[i] < 0.015 || result.size() == max_marked) break;
        if (mesh.cells[i].parent || predicted+mesh.cells[i].faces.size()-1 > config.max_cells) continue;
        const auto& cell = mesh.cells[i];
        bool suitable = true;
        for (Index fi : cell.faces) {
            const auto& f = mesh.faces[fi];
            const Real offset = std::abs(dot(f.center-cell.center,f.normal));
            suitable &= offset > 0.12*std::cbrt(cell.volume);
        }
        if (!suitable) continue;
        predicted += mesh.cells[i].faces.size()-1;
        result.push_back(i);
    }
    return result;
}

void orient(Face& f, const Mesh& mesh, Vec inside) {
    Vec average{}, normal{};
    for (std::size_t k = 0; k < f.nodes.size(); ++k) {
        const auto p = mesh.points[f.nodes[k]], q = mesh.points[f.nodes[(k+1)%f.nodes.size()]];
        average += p;
        normal += cross(p,q);
    }
    if (dot(normal,average/Real(f.nodes.size())-inside) < 0) std::reverse(f.nodes.begin(),f.nodes.end());
}

}

bool adapt(Mesh& mesh, State& state, const Config& config) {
    if (mesh.cells.size() >= config.max_cells) return false;
    const auto selected = candidates(mesh,state,config);
    if (selected.empty()) return false;

    std::vector<bool> marked(mesh.cells.size());
    for (auto i : selected) marked[i] = true;
    Mesh next;
    next.points = mesh.points;
    std::vector<Index> old_index;
    std::vector<Index> mapping(mesh.cells.size(),outside);
    std::vector<std::array<Index,2>> child(mesh.faces.size(),{outside,outside});
    std::uint64_t id = 0;
    for (const auto& c : mesh.cells) id = std::max(id,c.id);
    const auto append = [&](Index i, std::uint64_t new_id, std::uint64_t parent, Vec inside) {
        if (!new_id) throw std::runtime_error("refinement cell identifier overflow");
        const auto index = static_cast<Index>(next.cells.size());
        next.cells.push_back({new_id,parent,inside,0,{}});
        old_index.push_back(i);
        return index;
    };

    for (Index i = 0; i < mesh.cells.size(); ++i) {
        const auto& c = mesh.cells[i];
        if (!marked[i]) {
            mapping[i] = append(i,c.id,c.parent,c.center);
            continue;
        }
        const auto apex = static_cast<Index>(next.points.size());
        next.points.push_back(c.center);
        std::map<Edge,Index> seen;
        for (Index fi : c.faces) {
            const auto& f = mesh.faces[fi];
            const auto which = f.owner == i ? 0 : 1;
            const auto new_cell = append(i,++id,c.id,0.65*f.center+0.35*c.center);
            child[fi][which] = new_cell;
            for (std::size_t k = 0; k < f.nodes.size(); ++k) {
                const auto a = f.nodes[k], b = f.nodes[(k+1)%f.nodes.size()];
                const Edge edge = std::minmax(a,b);
                const auto previous = seen.find(edge);
                if (previous == seen.end()) {
                    seen.emplace(edge,new_cell);
                } else {
                    Face side;
                    side.owner = previous->second;
                    side.neighbor = new_cell;
                    side.nodes = {edge.first, edge.second, apex};
                    orient(side,next,next.cells[side.owner].center);
                    next.faces.push_back(std::move(side));
                    seen.erase(previous);
                }
            }
        }
        if (!seen.empty()) throw std::runtime_error("nonmanifold cell interrupts refinement");
    }

    for (Index fi = 0; fi < mesh.faces.size(); ++fi) {
        const auto& f = mesh.faces[fi];
        const auto a = child[fi][0] == outside ? mapping[f.owner] : child[fi][0];
        const auto b = f.neighbor == outside ? outside :
                       (child[fi][1] == outside ? mapping[f.neighbor] : child[fi][1]);
        if (child[fi][0] == outside && child[fi][1] == outside) {
            Face out;
            out.owner = a;
            out.neighbor = b;
            out.patch = f.patch;
            out.nodes = f.nodes;
            next.faces.push_back(std::move(out));
            continue;
        }
        // Keep one shared subface on the coarse side of the interface.
        // The added vertex changes connectivity without duplicating a flux.
        Vec center{};
        for (auto node : f.nodes) center += mesh.points[node];
        center = center/Real(f.nodes.size());
        const auto vertex = static_cast<Index>(next.points.size());
        next.points.push_back(center);
        for (std::size_t k = 0; k < f.nodes.size(); ++k) {
            Face out;
            out.owner = a;
            out.neighbor = b;
            out.patch = f.patch;
            out.nodes = {f.nodes[k],f.nodes[(k+1)%f.nodes.size()],vertex};
            next.faces.push_back(std::move(out));
        }
    }
    next.geometry();

    std::vector<Real> volumes(mesh.cells.size());
    for (Index i = 0; i < next.cells.size(); ++i) volumes[old_index[i]] += next.cells[i].volume;
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        if (std::abs(volumes[i]-mesh.cells[i].volume) > 3e-5*mesh.cells[i].volume) {
            throw std::runtime_error("refinement failed parent volume conservation: " +
                std::to_string(std::abs(volumes[i]-mesh.cells[i].volume)/mesh.cells[i].volume));
        }
    }

    if (config.reorder) {
        std::unordered_map<std::uint64_t,Index> ancestry;
        ancestry.reserve(next.cells.size());
        for (Index i = 0; i < next.cells.size(); ++i) {
            ancestry.emplace(next.cells[i].id,old_index[i]);
        }
        next.reorder();
        for (Index i = 0; i < next.cells.size(); ++i) old_index[i] = ancestry.at(next.cells[i].id);
    }
    for (auto& field : state.fields) {
        std::vector<Real> values(next.cells.size());
        for (Index i = 0; i < values.size(); ++i) values[i] = field[old_index[i]];
        field.swap(values);
    }
    for (auto it = state.sections.begin(); it != state.sections.end();) {
        const auto section = it->first;
        const auto width = section == abi::average_velocity ? 3 : 1;
        if (section == abi::total_energy || section == abi::turbulent_viscosity ||
            section == abi::average_velocity || section == abi::time_weights) {
            auto& values = it->second;
            if (values.size() != width*mesh.cells.size()) {
                throw std::runtime_error("invalid cell section shape for refinement");
            }
            std::vector<Real> refined(width*next.cells.size());
            for (Index i = 0; i < next.cells.size(); ++i) {
                std::copy_n(values.begin()+width*old_index[i],width,refined.begin()+width*i);
            }
            values.swap(refined);
        } else if (section == abi::face_mass_flow || section == abi::face_pressure ||
                   section == abi::face_momentum || section == abi::face_energy_flow ||
                   section == abi::face_boundary_velocity) {
            it = state.sections.erase(it);
            continue;
        }
        ++it;
    }
    mesh = std::move(next);
    return true;
}
}
