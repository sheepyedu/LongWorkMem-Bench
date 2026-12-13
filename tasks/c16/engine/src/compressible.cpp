#include "aero.hpp"
#include <stdexcept>

namespace aero {
namespace {
using Five = std::array<Real,5>;

struct Primitive {
    Real rho{}, p{};
    Vec u{};
};

struct Flux {
    Five q{};
    Real radius{}, pressure{};
    Vec trace_velocity{};
};

Five conserved(Primitive w, Real gamma) {
    return {w.rho,w.rho*w.u.x,w.rho*w.u.y,w.rho*w.u.z,
            w.p/(gamma-1)+0.5*w.rho*dot(w.u,w.u)};
}

Primitive primitive(const Five& q, Real gamma) {
    const Vec u{q[1]/q[0],q[2]/q[0],q[3]/q[0]};
    return {q[0],(gamma-1)*(q[4]-0.5*q[0]*dot(u,u)),u};
}

Real sound(const Primitive& w, Real gamma) { return std::sqrt(gamma*w.p/w.rho); }

Five physical_flux(Primitive w, const Five& q, Vec n) {
    const Real vn = dot(w.u,n);
    return {q[0]*vn, q[1]*vn+w.p*n.x, q[2]*vn+w.p*n.y, q[3]*vn+w.p*n.z,
            (q[4]+w.p)*vn};
}

Primitive characteristic(Primitive left, Primitive inf, Vec normal, Real gamma) {
    const Real un = dot(left.u,normal), uinf = dot(inf.u,normal);
    const Real ci = sound(left,gamma), cf = sound(inf,gamma);
    if (un >= ci) return left;
    if (uinf <= -cf) return inf;
    const Real plus = un+2*ci/(gamma-1), minus = uinf-2*cf/(gamma-1);
    const Real speed = (plus+minus)/2, c = std::max(0.05*cf,(plus-minus)*(gamma-1)/4);
    auto w = speed < 0 ? inf : left;
    const Real isentrope = w.p/std::pow(w.rho,gamma);
    w.rho = std::pow(c*c/(gamma*isentrope),1/(gamma-1));
    w.p = w.rho*c*c/gamma;
    w.u += normal*(speed-dot(w.u,normal));
    return w;
}

Real preconditioned_radius(Real un, Real c, Real cutoff) {
    const Real beta2 = cutoff*cutoff;
    const Real u = std::abs(un);
    const Real p = (1-beta2)*un;
    return 0.5*((1+beta2)*u+std::sqrt(p*p+4*beta2*c*c));
}

Flux hllc(Primitive a, Primitive b, Vec normal, Real gamma, Real low_mach) {
    const Real inspect_a = sound(a,gamma), inspect_b = sound(b,gamma);
    if (low_mach < 1) {
        const Vec half = 0.5*(a.u-b.u)*(1-low_mach);
        a.u -= half;
        b.u += half;
    }
    const auto qa = conserved(a,gamma), qb = conserved(b,gamma);
    const auto fa = physical_flux(a,qa,normal), fb = physical_flux(b,qb,normal);
    const auto va = dot(a.u,normal), vb = dot(b.u,normal);
    const Real sl = std::min(va-inspect_a,vb-inspect_b);
    const Real sr = std::max(va+inspect_a,vb+inspect_b);
    const Real radius = std::max(preconditioned_radius(va,inspect_a,low_mach),
                                 preconditioned_radius(vb,inspect_b,low_mach));
    if (sl >= 0) return {fa,radius,a.p,a.u};
    if (sr <= 0) return {fb,radius,b.p,b.u};
    const Real left = a.rho*(sl-va), right = b.rho*(sr-vb);
    const Real sm = (b.p-a.p+left*va-right*vb)/(left-right);
    const Real pstar = a.p+left*(sm-va);
    const bool take_left = sm >= 0;
    const auto w = take_left ? a : b;
    const auto q = take_left ? qa : qb;
    const auto phys = take_left ? fa : fb;
    const Real s = take_left ? sl : sr, v = take_left ? va : vb;
    if (!(pstar > 0) || std::abs(s-sm) < 1e-13 * radius || !(sm > sl && sm < sr)) {
        Five hll{};
        for (Index k = 0; k < 5; ++k) {
            hll[k] = (sr*fa[k]-sl*fb[k]+sr*sl*(qb[k]-qa[k]))/(sr-sl);
        }
        return {hll,radius,0.5*(a.p+b.p),0.5*(a.u+b.u)};
    }
    const Real rhostar = w.rho*(s-v)/(s-sm);
    const Vec ustar = w.u+(sm-v)*normal;
    const Five star{rhostar, rhostar*ustar.x, rhostar*ustar.y, rhostar*ustar.z,
                    ((s-v)*q[4]-w.p*v+pstar*sm)/(s-sm)};
    Flux result{phys,radius,pstar,ustar};
    for (Index k = 0; k < 5; ++k) result.q[k] += s*(star[k]-q[k]);
    return result;
}

bool solid(BoundaryType type) {
    return type == BoundaryType::slip || type == BoundaryType::no_slip ||
           type == BoundaryType::symmetry;
}

struct Compressible {
    const Mesh& mesh;
    const Config& config;
    State& state;
    Stencil stencil;
    std::vector<Five> conserved_state, rhs, sweep;
    std::vector<Flux> faces;
    std::vector<Primitive> ghosts;
    std::array<std::vector<Real>,5> boundary_fields;
    std::array<std::vector<Vec>,5> gradients, reconstructed;
    std::vector<Real> diagonal, sensors, eddy_viscosity, wall_distance;
    std::vector<const Boundary*> boundaries;
    Real reference_speed;

    Compressible(const Mesh& m, const Config& c, State& s)
        : mesh(m), config(c), state(s), stencil(m), conserved_state(m.cells.size()),
          rhs(m.cells.size()), sweep(m.cells.size()), faces(m.faces.size()), ghosts(m.faces.size()),
          diagonal(m.cells.size()), sensors(m.cells.size()), eddy_viscosity(m.cells.size()),
          wall_distance(m.cells.size(),1e30), boundaries(m.faces.size()),
          reference_speed(std::max(0.05,norm(c.velocity))) {
        for (Index j = 0; j < mesh.faces.size(); ++j) {
            const auto& f = mesh.faces[j];
            if (f.neighbor == outside) boundaries[j] = &config.boundary(f.patch);
            if (boundaries[j] && boundaries[j]->type == BoundaryType::no_slip) {
                wall_distance[f.owner] = std::min(wall_distance[f.owner],f.distance);
            }
        }
        if (config.turbulence_ratio > 0) find_wall_distance();
        for (auto& b : boundary_fields) b.assign(mesh.faces.size(),
                                                 std::numeric_limits<Real>::quiet_NaN());
        for (Index i = 0; i < state.size(); ++i) {
            conserved_state[i] = conserved(cell(i),config.gamma);
        }
    }

    void find_wall_distance() {
        // Multi-source relaxation on the cell graph. The nearest wall point is
        // propagated with its exact Euclidean distance rather than path length.
        std::vector<Vec> nearest(mesh.cells.size());
        for (const auto& f : mesh.faces) {
            if (f.neighbor == outside && config.boundary(f.patch).type == BoundaryType::no_slip &&
                f.distance <= wall_distance[f.owner]) nearest[f.owner] = f.center;
        }
        for (int pass = 0; pass < 30; ++pass) {
            bool any = false;
            for (std::size_t k = 0; k < mesh.cells.size(); ++k) {
                const auto i = static_cast<Index>(pass%2 ? mesh.cells.size()-k-1 : k);
                for (const auto fi : mesh.cells[i].faces) {
                    const auto& f = mesh.faces[fi];
                    const auto j = f.owner == i ? f.neighbor : f.owner;
                    if (j == outside || wall_distance[j] > 1e20) continue;
                    const Real distance = norm(mesh.cells[i].center-nearest[j]);
                    if (distance < wall_distance[i]) {
                        wall_distance[i] = distance;
                        nearest[i] = nearest[j];
                        any = true;
                    }
                }
            }
            if (!any) break;
        }
    }

    Primitive cell(Index i) const {
        return {state.fields[0][i],state.fields[4][i],state.velocity(i)};
    }

    Primitive trace(Index i, Vec point) const {
        auto w = cell(i);
        if (!config.second_order) return w;
        const auto dx = point-mesh.cells[i].center;
        const Real ramp = std::clamp((static_cast<Real>(state.trace.size())-35)/160,0.,1.);
        const Real scale = 0.72*ramp;
        w.rho += scale*dot(reconstructed[0][i],dx);
        w.p += scale*dot(reconstructed[4][i],dx);
        for (Index k = 0; k < 3; ++k) w.u[k] += scale*dot(reconstructed[k+1][i],dx);
        if (!(w.rho > 0.15*state.fields[0][i] && w.p > 0.15*state.fields[4][i])) return cell(i);
        return w;
    }

    Primitive side_ghost(Index j, Primitive a) const {
        const auto& f = mesh.faces[j];
        const auto& bc = *boundaries[j];
        if (bc.type == BoundaryType::no_slip) {
            a.u = bc.imposed_velocity(f.center);
        } else if (solid(bc.type)) {
            a.u -= dot(a.u,f.normal)*f.normal;
        } else if (bc.type == BoundaryType::outlet) {
            a.p = bc.pressure;
        } else if (bc.type == BoundaryType::inlet) {
            a.u = bc.imposed_velocity(f.center);
            a.rho = config.density;
        } else {
            a = characteristic(a,{config.density,bc.pressure,bc.imposed_velocity(f.center)},
                               f.normal,config.gamma);
        }
        return a;
    }

    void calculate_gradients() {
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index j = 0; j < mesh.faces.size(); ++j) {
            if (!boundaries[j]) continue;
            const auto w = side_ghost(j,cell(mesh.faces[j].owner));
            ghosts[j] = w;
            boundary_fields[0][j] = w.rho;
            boundary_fields[4][j] = w.p;
            for (Index k = 0; k < 3; ++k) boundary_fields[k+1][j] = w.u[k];
        }
        for (Index k = 0; k < 5; ++k) {
            gradients[k] = stencil.gradient(mesh,state.fields[k],boundary_fields[k]);
        }
        #pragma omp parallel for schedule(static) if(state.size() >= 4096)
        for (Index i = 0; i < state.size(); ++i) {
            const auto dx = gradients[1][i], dy = gradients[2][i], dz = gradients[3][i];
            const Vec curl{dz.y-dy.z, dx.z-dz.x, dy.x-dx.y};
            const Real div = dx.x+dy.y+dz.z, h = std::cbrt(mesh.cells[i].volume);
            const Real cutoff = 0.02*sound(cell(i),config.gamma)/h;
            const Real ducros = (div*div)/(div*div+dot(curl,curl)+cutoff*cutoff);
            const Real mach = norm(state.velocity(i))/sound(cell(i),config.gamma);
            const Real compression = std::clamp(-h*div/(0.08*reference_speed),0.,1.);
            const Real transonic = std::clamp((mach-0.35)/0.35,0.,1.);
            sensors[i] = config.sensor ? std::max({ducros*compression,transonic,config.mach > 0.55 ? 1. : 0.}) : 1;
            const Real strain = std::sqrt(2*(dx.x*dx.x+dy.y*dy.y+dz.z*dz.z)
                + std::pow(dx.y+dy.x,2)+std::pow(dx.z+dz.x,2)+std::pow(dy.z+dz.y,2));
            const Real cap = std::min(0.41*wall_distance[i], 0.25*h);
            eddy_viscosity[i] = std::min(config.turbulence_ratio*config.viscosity,
                                        state.fields[0][i]*cap*cap*strain);
        }
        if (config.second_order) {
            reconstructed = gradients;
            for (Index k = 0; k < 5; ++k) {
                limit(mesh,state.fields[k],boundary_fields[k],reconstructed[k],0.015,sensors);
            }
        }
    }

    void calculate_fluxes() {
        #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
        for (Index i = 0; i < mesh.faces.size(); ++i) {
            const auto& f = mesh.faces[i];
            const auto a = f.owner, b = f.neighbor;
            const auto wl = trace(a,f.center);
            const auto wr = b == outside ? side_ghost(i,wl) : trace(b,f.center);
            const bool wall = b == outside && solid(boundaries[i]->type);
            const Real v_over_c = std::max(norm(wl.u)/sound(wl,config.gamma),
                                           norm(wr.u)/sound(wr,config.gamma));
            const Real indicator = b == outside ? sensors[a] : std::max(sensors[a],sensors[b]);
            const Real cutoff = std::clamp(std::max({config.mach,indicator,v_over_c,0.07}),0.07,1.);
            auto result = wall ? Flux{
                {0,wl.p*f.normal.x,wl.p*f.normal.y,wl.p*f.normal.z,0},
                sound(wl,config.gamma)*cutoff,wl.p,wr.u}
                : hllc(wl,wr,f.normal,config.gamma,cutoff);
            const bool viscous_wall = wall && boundaries[i]->type == BoundaryType::no_slip;
            if (config.viscosity > 0 && (!wall || viscous_wall)) {
                const auto ca = cell(a), cb = b == outside ? ghosts[i] : cell(b);
                const Real mu = config.viscosity + (b == outside ? eddy_viscosity[a] :
                    face_interpolate(f,eddy_viscosity[a],eddy_viscosity[b]));
                std::array<Vec,3> velocity_gradient;
                for (Index k = 0; k < 3; ++k) {
                    auto g = b == outside ? gradients[k+1][a] :
                        face_interpolate(f,gradients[k+1][a],gradients[k+1][b]);
                    velocity_gradient[k] = g+f.normal*(cb.u[k]-ca.u[k]-dot(g,f.delta))/f.distance;
                }
                const Real div = velocity_gradient[0].x+velocity_gradient[1].y+velocity_gradient[2].z;
                Vec force{};
                for (Index k = 0; k < 3; ++k) {
                    for (Index l = 0; l < 3; ++l) {
                        force[k] += mu*(velocity_gradient[k][l]+velocity_gradient[l][k]
                                   -(k == l ? 2./3*div : 0.))*f.normal[l];
                    }
                    result.q[k+1] -= force[k];
                }
                const Real t_delta = viscous_wall ? 0. : (cb.p/cb.rho-ca.p/ca.rho)/f.distance;
                const auto uf = viscous_wall ? wr.u : face_interpolate(f,wl.u,wr.u);
                result.q[4] -= dot(uf,force)+(mu/config.prandtl)*config.gamma/(config.gamma-1)*t_delta;
                result.radius += (2.*mu)/(std::max(1e-14,0.5*(wl.rho+wr.rho))*f.distance);
            }
            for (auto& value : result.q) value *= f.measure;
            result.radius *= f.measure;
            faces[i] = result;
        }
    }

    void step(Real cfl) {
        calculate_gradients();
        calculate_fluxes();
        Real correction_norm = 0., mass_defect = 0., flux_norm = 0.;
        #pragma omp parallel for schedule(static) reduction(+:flux_norm,mass_defect) if(state.size() >= 4096)
        for (Index i = 0; i < state.size(); ++i) {
            Five r{};
            Real radius = 0., throughput = 0.;
            for (const auto fi : mesh.cells[i].faces) {
                const auto& f = mesh.faces[fi];
                const Real sign = f.owner == i ? 1 : -1;
                for (Index k = 0; k < 5; ++k) r[k] -= sign*faces[fi].q[k];
                radius += faces[fi].radius;
                throughput += std::abs(faces[fi].q[0]);
            }
            rhs[i] = r;
            diagonal[i] = radius*(0.55+1/cfl);
            for (Index k = 0; k < 5; ++k) flux_norm += std::pow(r[k]/std::max(1e-14,radius),2);
            mass_defect += std::pow(r[0]/std::max(1e-13,throughput),2);
        }
        // Two triangular sweeps with an integrated spectral Jacobian. The
        // residual retains the reconstructed physical flux from each shared face.
        for (Index i = 0; i < state.size(); ++i) {
            auto r = rhs[i];
            for (Index fi : mesh.cells[i].faces) {
                const auto& f = mesh.faces[fi];
                const auto j = f.owner == i ? f.neighbor : f.owner;
                if (j >= i) continue;
                const auto coupling = 0.5*faces[fi].radius;
                for (Index k = 0; k < 5; ++k) r[k] += coupling*sweep[j][k];
            }
            for (Index k = 0; k < 5; ++k) sweep[i][k] = r[k]/diagonal[i];
        }
        for (Index ii = static_cast<Index>(state.size()); ii > 0; --ii) {
            const auto i = ii-1;
            auto r = sweep[i];
            for (Index fi : mesh.cells[i].faces) {
                const auto& f = mesh.faces[fi];
                const auto j = f.owner == i ? f.neighbor : f.owner;
                if (j <= i || j == outside) continue;
                const auto coupling = 0.5*faces[fi].radius/diagonal[i];
                for (Index k = 0; k < 5; ++k) r[k] += coupling*sweep[j][k];
            }
            sweep[i] = r;
        }
        #pragma omp parallel for schedule(static) reduction(+:correction_norm) if(state.size() >= 4096)
        for (Index i = 0; i < state.size(); ++i) {
            const auto q = conserved_state[i];
            auto candidate = q;
            Real alpha = config.relaxation;
            const auto old = cell(i);
            for (int contraction = 0; contraction < 12; ++contraction) {
                for (Index k = 0; k < 5; ++k) candidate[k] = q[k]+alpha*sweep[i][k];
                const auto w = primitive(candidate,config.gamma);
                if (w.rho > 0.25*old.rho && w.p > 0.25*old.p &&
                    std::isfinite(w.p+dot(w.u,w.u))) {
                    correction_norm += dot(w.u-old.u,w.u-old.u);
                    state.set_velocity(i,w.u);
                    state.fields[0][i] = w.rho;
                    state.fields[4][i] = w.p;
                    conserved_state[i] = candidate;
                    break;
                }
                alpha *= 0.5;
            }
        }
        const auto count = static_cast<Real>(state.size());
        state.trace.push_back({std::sqrt(flux_norm/count),std::sqrt(mass_defect/count),
                               std::sqrt(correction_norm/count),2});
    }

    void output() {
        calculate_gradients();
        calculate_fluxes();
        auto& energy = state.sections[abi::total_energy];
        auto& mass = state.sections[abi::face_mass_flow];
        auto& pressure = state.sections[abi::face_pressure];
        auto& momentum = state.sections[abi::face_momentum];
        auto& energy_flow = state.sections[abi::face_energy_flow];
        auto& face_velocity = state.sections[abi::face_boundary_velocity];
        energy.resize(state.size());
        mass.resize(faces.size());
        pressure.resize(faces.size());
        momentum.resize(3*faces.size());
        energy_flow.resize(faces.size());
        face_velocity.resize(3*faces.size());
        state.sections[abi::turbulent_viscosity] = eddy_viscosity;
        for (Index i = 0; i < state.size(); ++i) energy[i] = conserved_state[i][4];
        for (Index i = 0; i < faces.size(); ++i) {
            mass[i] = faces[i].q[0];
            energy_flow[i] = faces[i].q[4];
            pressure[i] = faces[i].pressure;
            for (Index k = 0; k < 3; ++k) {
                momentum[3*i+k] = faces[i].q[k+1];
                face_velocity[3*i+k] = faces[i].trace_velocity[k];
            }
        }
    }
};
bool can_use_low_mach_projection(const Config& config,const State& state) {
    if (!config.sensor || config.turbulence_ratio>0 || config.mach>=0.05) return false;
    const Real thermal_speed=std::sqrt(config.gamma*config.pressure/config.density);
    if (norm(config.velocity)>=0.05*thermal_speed) return false;
    const Real density_gate=.005*config.density;
    const Real pressure_gate=.012*config.pressure;
    for (Index i = 0; i < state.size(); ++i) {
        if (std::abs(state.fields[0][i]-config.density)>density_gate ||
            std::abs(state.fields[4][i]-config.pressure)>pressure_gate ||
            norm(state.velocity(i))>0.085*thermal_speed) return false;
    }
    return true;
}

void export_low_mach_energy(const Mesh& mesh,const Config& config,State& state) {
    const auto& mass=state.sections.at(abi::face_mass_flow);
    const auto& pressure=state.sections.at(abi::face_pressure);
    const auto& boundary_velocity=state.sections.at(abi::face_boundary_velocity);
    auto& energy=state.sections[abi::total_energy];
    auto& flux=state.sections[abi::face_energy_flow];
    energy.resize(state.size());
    flux.resize(mesh.faces.size());
    #pragma omp parallel for schedule(static) if(state.size() >= 4096)
    for (Index i = 0; i < state.size(); ++i) {
        energy[i]=state.fields[4][i]/(config.gamma-1)+
                  0.5*state.fields[0][i]*dot(state.velocity(i),state.velocity(i));
    }
    #pragma omp parallel for schedule(static) if(mesh.faces.size() >= 10000)
    for (Index i = 0; i < mesh.faces.size(); ++i) {
        const auto& f=mesh.faces[i];
        const Vec u=f.neighbor==outside ?
            Vec{boundary_velocity[3*i],boundary_velocity[3*i+1],boundary_velocity[3*i+2]} :
            face_interpolate(f,state.velocity(f.owner),state.velocity(f.neighbor));
        const Real h=config.gamma*pressure[i]/((config.gamma-1)*config.density);
        flux[i]=mass[i]*(h+0.5*dot(u,u));
    }
}

}

void compressible(const Mesh& mesh, const Config& config, State& state, int steps) {
    if (can_use_low_mach_projection(config,state)) {
        // Remove acoustics from the implicit pressure update in the
        // constant-density limit. Retain absolute pressure and enthalpy.
        incompressible(mesh,config,state,steps);
        export_low_mach_energy(mesh,config,state);
        return;
    }
    Compressible solver(mesh,config,state);
    const Real starting_cfl = std::min(1.0,config.cfl);
    for (int i = 0; i < steps && config.iteration_time_left(); ++i) {
        const Real ramp = std::clamp(static_cast<Real>(state.trace.size())/140,0.,1.);
        solver.step(starting_cfl+std::pow(ramp,1.5)*(config.cfl-starting_cfl));
        state.accumulate_average(config.average_after);
        if (!std::isfinite(state.trace.back().flow_norm) || state.trace.back().flow_norm > 500) {
            throw std::runtime_error("compressible iteration diverged after step " +
                std::to_string(state.trace.size()) + " (residual " +
                std::to_string(state.trace.back().flow_norm) + ")");
        }
        if (i > 8 && state.trace.back().flow_norm < config.tolerance) break;
    }
    solver.output();
}
}
