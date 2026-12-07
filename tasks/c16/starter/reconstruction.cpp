#include "aero.hpp"

namespace aero {

Stencil::Stencil(const Mesh& mesh, bool use_boundary) : terms(mesh.cells.size()) {
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        for (Index fi : mesh.cells[i].faces) {
            const auto& face = mesh.faces[fi];
            const auto other = face.owner == i ? face.neighbor : face.owner;
            if (other == outside && !use_boundary) continue;
            const auto s = (face.owner == i ? 1 : -1)*face.area/mesh.cells[i].volume;
            terms[i].push_back({fi, s, face.center});
        }
    }
}

std::vector<Vec> Stencil::gradient(const Mesh& mesh, std::span<const Real> value,
                                   std::span<const Real> boundary) const {
    std::vector<Vec> result(terms.size());
    for (Index i = 0; i < terms.size(); ++i) {
        for (const auto& term : terms[i]) {
            const auto& face = mesh.faces[term.face];
            const auto other = face.owner == i ? face.neighbor : face.owner;
            const auto sample = other == outside ? boundary[term.face] :
                                (value[i]+value[other])/2;
            if (std::isfinite(sample)) result[i] += term.weight*(sample-value[i]);
        }
    }
    return result;
}

void limit(const Mesh&, std::span<const Real>, std::span<const Real>,
           std::span<Vec> gradients, Real, std::span<const Real>) {
    std::fill(gradients.begin(),gradients.end(),Vec{});
}
}
