#include "aero.hpp"

namespace aero {
namespace {

struct Symmetric {
    Real xx{}, xy{}, xz{}, yy{}, yz{}, zz{};
    void add(Vec a, Real w) {
        xx += a.x*a.x*w;
        xy += a.x*a.y*w;
        xz += a.x*a.z*w;
        yy += a.y*a.y*w;
        yz += a.y*a.z*w;
        zz += a.z*a.z*w;
    }
    Symmetric inverse() const {
        const Real reg = 1e-11 * (1+xx+yy+zz);
        const Real a = xx+reg, d = yy+reg, f = zz+reg;
        const Symmetric adj{d*f-yz*yz,xz*yz-xy*f,xy*yz-xz*d,
                            a*f-xz*xz,xy*xz-a*yz,a*d-xy*xy};
        const Real det = a*adj.xx+xy*adj.xy+xz*adj.xz;
        return {adj.xx/det,adj.xy/det,adj.xz/det,adj.yy/det,adj.yz/det,adj.zz/det};
    }
    Vec apply(Vec v) const {
        return {xx*v.x+xy*v.y+xz*v.z, xy*v.x+yy*v.y+yz*v.z, xz*v.x+yz*v.y+zz*v.z};
    }
};

}

Stencil::Stencil(const Mesh& mesh, bool use_boundary) : terms(mesh.cells.size()) {
    #pragma omp parallel for schedule(static) if(mesh.cells.size() >= 4096)
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        const auto& cell = mesh.cells[i];
        Symmetric moment;
        auto& row = terms[i];
        row.reserve(cell.faces.size());
        for (Index fi : cell.faces) {
            const auto& face = mesh.faces[fi];
            const auto other = face.owner == i ? face.neighbor : face.owner;
            if (other == outside && !use_boundary) continue;
            const Vec location = other == outside ? face.center : mesh.cells[other].center;
            const Vec dx = location-cell.center;
            const Real w = 1/std::max(1e-30, dot(dx,dx));
            row.push_back({fi, dx*w, location});
            moment.add(dx,w);
        }
        const auto inverse = moment.inverse();
        for (auto& term : row) term.weight = inverse.apply(term.weight);
    }
}

std::vector<Vec> Stencil::gradient(const Mesh& mesh, std::span<const Real> value,
                                   std::span<const Real> boundary) const {
    std::vector<Vec> result(terms.size());
    #pragma omp parallel for schedule(static) if(terms.size() >= 4096)
    for (Index i = 0; i < terms.size(); ++i) {
        Vec sum{};
        for (const auto& term : terms[i]) {
            const auto& f = mesh.faces[term.face];
            const auto other = f.owner == i ? f.neighbor : f.owner;
            const Real sample = other == outside ? boundary[term.face] : value[other];
            if (std::isfinite(sample)) sum += term.weight*(sample-value[i]);
        }
        result[i] = sum;
    }
    return result;
}

void limit(const Mesh& mesh, std::span<const Real> values, std::span<const Real> boundary,
           std::span<Vec> gradient, Real smoothing, std::span<const Real> sensor) {
    #pragma omp parallel for schedule(static) if(mesh.cells.size() >= 4096)
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        if (!sensor.empty() && sensor[i] < 1e-6) continue;
        const auto& cell = mesh.cells[i];
        const auto reference = values[i];
        Real lo = reference, hi = reference;
        for (Index fi : cell.faces) {
            const auto& f = mesh.faces[fi];
            const auto other = f.owner == i ? f.neighbor : f.owner;
            const Real value = other == outside ? boundary[fi] : values[other];
            if (!std::isfinite(value)) continue;
            lo = std::min(lo,value);
            hi = std::max(hi,value);
        }
        const Real span = std::max({std::abs(reference), std::abs(hi-lo), 1e-5});
        const Real soft = std::pow(smoothing*std::cbrt(cell.volume),3)*span*span + 1e-30;
        Real phi = 1;
        for (Index fi : cell.faces) {
            const auto& f = mesh.faces[fi];
            const Real shift = dot(gradient[i],f.center-cell.center);
            const Real bound = shift >= 0 ? hi-reference : reference-lo;
            const Real excursion = std::abs(shift);
            const Real ab = bound*excursion, a2 = bound*bound;
            const Real candidate = (a2+2*ab+soft)/(a2+ab+2*excursion*excursion+soft);
            phi = std::min(phi,candidate);
        }
        const Real activation = sensor.empty() ? 1 : std::clamp(sensor[i],0.0,1.0);
        gradient[i] *= 1-activation*(1-phi);
    }
}
}
