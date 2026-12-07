#include "aero.hpp"
#include <stdexcept>

namespace aero {
namespace {

constexpr auto ignore = std::numeric_limits<Real>::quiet_NaN();
using Gradients = std::array<std::vector<Vec>,3>;
using BoundaryFields = std::array<std::vector<Real>,3>;

bool pressure_patch(BoundaryType type) {
    return type == BoundaryType::outlet || type == BoundaryType::farfield;
}

bool solid_slip(BoundaryType type) {
    return type == BoundaryType::slip || type == BoundaryType::symmetry;
}

Vec extrapolate(const Gradients& gradients, Index cell, Vec delta) {
    return {dot(gradients[0][cell],delta),dot(gradients[1][cell],delta),
            dot(gradients[2][cell],delta)};
}

std::vector<std::vector<Index>> cell_colors(const Mesh& mesh) {
    std::vector<std::vector<Index>> groups;
    std::vector<Index> colors(mesh.cells.size(),outside);
    std::vector<Index> used;
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        used.assign(groups.size(),outside);
        for (Index fi : mesh.cells[i].faces) {
            const auto& f = mesh.faces[fi];
            const auto other = f.owner == i ? f.neighbor : f.owner;
            if (other < i) used[colors[other]] = i;
        }
        Index color = 0;
        while (color < used.size() && used[color] == i) ++color;
        if (color == groups.size()) groups.emplace_back();
        groups[color].push_back(i);
        colors[i] = color;
    }
    return groups;
}

struct Incompressible {
    const Mesh& mesh;
    const Config& config;
    State& state;
    Stencil velocity_stencil, pressure_stencil;
    std::vector<Vec> predictor, right, boundary_velocity, diffusion_correction, skew, tangent;
    std::vector<Real> beta, reference_diagonal, inv_diagonal, mass, conductance, diffusion, pressure_boundary;
    std::vector<Real> pface, equation_residual, correction;
    std::vector<Real> signed_mass_balance;
    std::vector<const Boundary*> boundaries;
    std::vector<Real> mesh_quality;
    std::vector<std::vector<Index>> colors;
    BoundaryFields velocity_boundary;
    Gradients velocity_gradients;
    std::vector<Vec> pressure_gradient;
    std::vector<Real> no_boundaries;
    std::vector<Vec> momentum_flux;
    const Real scale;

    Incompressible(const Mesh& m, const Config& c, State& s)
        : mesh(m), config(c), state(s), velocity_stencil(m), pressure_stencil(m,false),
          predictor(m.cells.size()), right(m.cells.size()), boundary_velocity(m.faces.size()),
          diffusion_correction(m.faces.size()), skew(m.faces.size()), tangent(m.faces.size()),
          beta(m.cells.size()), reference_diagonal(m.cells.size()), inv_diagonal(m.cells.size()), mass(m.faces.size()),
          conductance(m.faces.size()), diffusion(m.faces.size()), pressure_boundary(m.faces.size(),ignore),
          pface(m.faces.size()), equation_residual(m.cells.size()), correction(m.cells.size()),
          signed_mass_balance(m.cells.size()), boundaries(m.faces.size()), mesh_quality(m.faces.size(),1),
          colors(cell_colors(m)),
          no_boundaries(m.faces.size(),ignore), momentum_flux(m.faces.size()),
          scale(std::max(1e-6,norm(c.velocity))) {
        for (auto& component : velocity_boundary) component.assign(mesh.faces.size(),ignore);
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            tangent[i] = f.area-f.delta*(f.measure/f.distance);
            const bool refined = mesh.cells[f.owner].parent ||
                (f.neighbor != outside && mesh.cells[f.neighbor].parent);
            if (refined) {
                mesh_quality[i] = std::clamp(dot(f.delta,f.normal)/norm(f.delta),0.15,0.9);
                tangent[i] *= mesh_quality[i]*mesh_quality[i];
            }
            if (f.neighbor != outside) {
                skew[i] = f.center-face_interpolate(f,mesh.cells[f.owner].center,
                                                      mesh.cells[f.neighbor].center);
            } else {
                const auto& bc = config.boundary(f.patch);
                boundaries[i] = &bc;
                if (pressure_patch(bc.type)) pressure_boundary[i] = bc.pressure;
            }
            if (!boundaries[i] || boundaries[i]->type == BoundaryType::no_slip ||
                boundaries[i]->type == BoundaryType::inlet || solid_slip(boundaries[i]->type)) {
                diffusion[i] = config.viscosity*f.measure/f.distance;
            }
        }
        for (Index cidx = 0; cidx < mesh.cells.size(); ++cidx) {
            Real diagonal = 0;
            for (Index fi : mesh.cells[cidx].faces) {
                const auto& f = mesh.faces[fi];
                diagonal += diffusion[fi]+0.65*config.density*scale*f.measure;
            }
            reference_diagonal[cidx] = std::max(diagonal/config.relaxation,1e-25);
            beta[cidx] = mesh.cells[cidx].volume/reference_diagonal[cidx];
        }
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            if (f.neighbor != outside || pressure_patch(boundaries[i]->type)) {
                const auto value = f.neighbor == outside ? beta[f.owner] :
                                   face_interpolate(f,beta[f.owner],beta[f.neighbor]);
                conductance[i] = config.density*value*f.measure/f.distance;
            }
        }
        const auto old_mass = state.sections.find(abi::face_mass_flow);
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            if (old_mass != state.sections.end() && old_mass->second.size() == mass.size()) {
                mass[i] = old_mass->second[i];
            } else {
                const auto velocity = f.neighbor == outside ? boundary_state(i) :
                    face_interpolate(f,state.velocity(f.owner),state.velocity(f.neighbor));
                mass[i] = config.density*dot(velocity,f.area);
            }
        }
    }

    Vec boundary_state(Index i) const {
        const auto& f = mesh.faces[i];
        const auto& bc = *boundaries[i];
        if (bc.type == BoundaryType::no_slip || bc.type == BoundaryType::inlet) {
            return bc.imposed_velocity(f.center);
        }
        const auto u = state.velocity(f.owner);
        if (solid_slip(bc.type)) return u-f.normal*dot(u,f.normal);
        if (bc.type == BoundaryType::farfield && dot(config.velocity,f.normal) < 0) {
            return bc.imposed_velocity(f.center);
        }
        return u;
    }

    void gradients() {
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index f = 0; f < mesh.faces.size(); ++f) {
            if (!boundaries[f]) continue;
            const Vec v = boundary_state(f);
            boundary_velocity[f] = v;
            for (Index k = 0; k < 3; ++k) velocity_boundary[k][f] = v[k];
        }
        for (Index k = 0; k < 3; ++k) {
            velocity_gradients[k] = velocity_stencil.gradient(mesh,state.fields[k+1],velocity_boundary[k]);
        }
        pressure_gradient = pressure_stencil.gradient(mesh,state.fields[4],no_boundaries);
    }

    std::vector<Vec> pressure_force_gradient(std::span<const Real> values, bool homogeneous) const {
        std::vector<Vec> gradient(mesh.cells.size());
        #pragma omp parallel for schedule(static) if(mesh.cells.size() >= 4096)
        for (Index i = 0; i < mesh.cells.size(); ++i) {
            Vec result{};
            for (Index fi : mesh.cells[i].faces) {
                const auto& f = mesh.faces[fi];
                const bool owner = f.owner == i;
                Real pf = 0.;
                if (f.neighbor != outside) {
                    pf = face_interpolate(f,values[f.owner]-values[i],values[f.neighbor]-values[i]);
                } else if (std::isfinite(pressure_boundary[fi])) {
                    pf = (homogeneous ? 0. : pressure_boundary[fi])-values[i];
                }
                result += (owner ? pf : -pf)*f.area;
            }
            gradient[i] = result/mesh.cells[i].volume;
        }
        return gradient;
    }

    void face_terms() {
        const auto& pressure = state.fields[4];
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            const auto a = f.owner, b = f.neighbor;
            if (b == outside) {
                pface[i] = std::isfinite(pressure_boundary[i]) ? pressure_boundary[i] :
                    pressure[a]+dot(pressure_gradient[a],f.delta);
                diffusion_correction[i] = extrapolate(velocity_gradients,a,tangent[i]);
                continue;
            }
            pface[i] = face_interpolate(f,pressure[a],pressure[b]);
            if (config.pressure_correction) {
                pface[i] += dot(face_interpolate(f,pressure_gradient[a],pressure_gradient[b]),skew[i]);
            }
            diffusion_correction[i] = face_interpolate(f,
                extrapolate(velocity_gradients,a,tangent[i]),
                extrapolate(velocity_gradients,b,tangent[i]));
        }
    }

    void momentum_predict(std::span<const Vec> gradp) {
        std::array<std::vector<Vec>,3> limited = velocity_gradients;
        if (config.second_order) {
            for (Index k = 0; k < 3; ++k) {
                limit(mesh,state.fields[k+1],velocity_boundary[k],limited[k],0.75);
            }
        }
        // Deferred corrections leave the upwind/diffusion matrix monotone.
        #pragma omp parallel for schedule(static) if(mesh.cells.size() >= 4096)
        for (Index i = 0; i < mesh.cells.size(); ++i) {
            const auto old = state.velocity(i);
            Vec source = -mesh.cells[i].volume*gradp[i];
            Real diagonal = 0;
            for (Index fi : mesh.cells[i].faces) {
                const auto& f = mesh.faces[fi];
                const bool owner = f.owner == i;
                const Real sign = owner ? 1. : -1.;
                const auto j = owner ? f.neighbor : f.owner;
                const Real incoming = sign*mass[fi];
                if (config.pressure_correction) {
                    source += sign*config.viscosity*diffusion_correction[fi];
                }
                diagonal += diffusion[fi]+std::max(0.,incoming);
                if (j == outside) {
                    if (pressure_patch(boundaries[fi]->type) && incoming >= 0) continue;
                    source += (diffusion[fi]+std::max(0.,-incoming))*boundary_velocity[fi];
                    continue;
                }
                if (config.second_order) {
                    const auto up = incoming >= 0 ? i : j;
                    source -= mesh_quality[fi]*incoming*extrapolate(limited,up,f.center-mesh.cells[up].center);
                }
            }
            const auto relaxed = std::max(reference_diagonal[i],diagonal/config.relaxation);
            inv_diagonal[i] = 1/relaxed;
            right[i] = source+(relaxed-diagonal)*old;
            predictor[i] = old;
        }
        for (int sweep = 0; sweep < 2; ++sweep) {
            for (const auto& group : colors) {
                #pragma omp parallel for schedule(static) if(group.size() >= 2000)
                for (std::size_t k = 0; k < group.size(); ++k) {
                    const auto i = group[k];
                    Vec rhs = right[i];
                    for (Index fi : mesh.cells[i].faces) {
                        const auto& f = mesh.faces[fi];
                        const bool owner = f.owner == i;
                        const auto j = owner ? f.neighbor : f.owner;
                        if (j == outside) continue;
                        rhs += (diffusion[fi]+std::max(0.,owner ? -mass[fi] : mass[fi]))*predictor[j];
                    }
                    predictor[i] = inv_diagonal[i]*rhs;
                }
            }
        }
    }

    void provisional_flow(std::span<const Vec> consistent_gradient) {
        const auto& pressure = state.fields[4];
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            const auto a = f.owner, b = f.neighbor;
            if (b == outside) {
                if (pressure_patch(boundaries[i]->type)) {
                    mass[i] = config.density*dot(predictor[a],f.area);
                    if (config.pressure_correction) {
                        mass[i] += conductance[i]*(pressure[a]-pface[i]+dot(consistent_gradient[a],f.delta));
                    }
                } else {
                    mass[i] = config.density*dot(boundary_velocity[i],f.area);
                }
                continue;
            }
            mass[i] = config.density*dot(face_interpolate(f,predictor[a],predictor[b]),f.area);
            if (config.pressure_correction) {
                const Vec grad = face_interpolate(f,consistent_gradient[a],consistent_gradient[b]);
                mass[i] += conductance[i]*(pressure[a]-pressure[b]+mesh_quality[i]*dot(grad,f.delta));
            }
        }
        #pragma omp parallel for schedule(static) if(mesh.cells.size() >= 4096)
        for (Index i = 0; i < mesh.cells.size(); ++i) {
            Real divergence = 0;
            for (Index fi : mesh.cells[i].faces) {
                divergence += mesh.faces[fi].owner == i ? mass[fi] : -mass[fi];
            }
            signed_mass_balance[i] = -divergence;
        }
    }

    Trace step(PressureSolver& solver) {
        gradients();
        face_terms();
        const auto gradp = pressure_force_gradient(state.fields[4],false);
        momentum_predict(gradp);
        provisional_flow(gradp);
        std::fill(correction.begin(), correction.end(), 0.);
        const auto previous = state.trace.empty() ? 1. : state.trace.back().flow_norm;
        const Real target = std::clamp(previous*0.18,5e-4,3e-3);
        const auto work = solver.solve(signed_mass_balance,correction,target,config.linear_steps);
        const auto correction_gradient = pressure_force_gradient(correction,true);
        Real flow = 0, continuity = 0;
        #pragma omp parallel for schedule(static) reduction(+:flow) if(mesh.cells.size() >= 4096)
        for (Index i = 0; i < mesh.cells.size(); ++i) {
            const auto adjusted = predictor[i] - beta[i]*correction_gradient[i];
            const auto change = adjusted - state.velocity(i);
            flow += dot(change,change);
            state.set_velocity(i,adjusted);
            state.fields[4][i] += (mesh.cells[i].parent ? 0.12 : 0.24)*correction[i];
        }
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            mass[i] += conductance[i]*(correction[f.owner] -
                      (f.neighbor == outside ? 0. : correction[f.neighbor]));
        }
        #pragma omp parallel for schedule(static) reduction(+:continuity) if(mesh.cells.size() >= 4096)
        for (Index i = 0; i < mesh.cells.size(); ++i) {
            Real net = 0, through = 0;
            for (Index fi : mesh.cells[i].faces) {
                net += mesh.faces[fi].owner == i ? mass[fi] : -mass[fi];
                through += std::abs(mass[fi]);
            }
            continuity += (net*net)/std::max(1e-30,through*through);
        }
        const auto n = static_cast<Real>(mesh.cells.size());
        return {std::sqrt(flow/n)/scale,std::sqrt(continuity/n),
                work.final/std::max(1e-30,work.initial),static_cast<Index>(work.iterations)};
    }

    void output() {
        gradients();
        face_terms();
        auto& mass_flow = state.sections[abi::face_mass_flow];
        auto& face_pressure = state.sections[abi::face_pressure];
        auto& momentum = state.sections[abi::face_momentum];
        auto& surface_velocity = state.sections[abi::face_boundary_velocity];
        mass_flow = mass;
        face_pressure = pface;
        momentum.resize(3*mesh.faces.size());
        surface_velocity.resize(3*mesh.faces.size());
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            const auto a = f.owner, b = f.neighbor;
            const auto up = mass[i] >= 0 ? a : b;
            auto trace_velocity = up == outside ? boundary_velocity[i] : state.velocity(up);
            if (config.second_order && up != outside) {
                trace_velocity += extrapolate(velocity_gradients,up,f.center-mesh.cells[up].center);
            }
            const Vec face_value = b == outside ? boundary_velocity[i] : state.velocity(b);
            const Vec diffusive = diffusion[i]*(face_value-state.velocity(a))+
                                   config.viscosity*diffusion_correction[i];
            const Vec flux = mass[i]*trace_velocity+pface[i]*f.area-diffusive;
            for (Index k = 0; k < 3; ++k) {
                momentum[3*i+k] = flux[k];
                surface_velocity[3*i+k] = boundary_velocity[i][k];
            }
        }
    }
};
}

void incompressible(const Mesh& mesh, const Config& config, State& state, int steps) {
    Incompressible solver(mesh,config,state);
    PressureSolver pressure(LinearSystem(mesh,solver.conductance),config.multigrid);
    for (int i = 0; i < steps && config.iteration_time_left(); ++i) {
        const auto step = solver.step(pressure);
        if (!std::isfinite(step.flow_norm+step.mass_norm) || step.flow_norm > 1000) {
            throw std::runtime_error("incompressible iteration diverged after step " +
                std::to_string(state.trace.size()) + " (residual " + std::to_string(step.flow_norm) + ")");
        }
        state.trace.push_back(step);
        state.accumulate_average(config.average_after);
        if (i >= 3 && step.flow_norm < config.tolerance && step.mass_norm < 2e-5) break;
    }
    solver.output();
}
}
