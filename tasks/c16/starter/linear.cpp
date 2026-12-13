#include "aero.hpp"
#include <stdexcept>

namespace aero {

LinearSystem::LinearSystem(std::size_t cells) : row(cells+1), diagonal(cells) {}

LinearSystem::LinearSystem(const Mesh& mesh, std::span<const Real> conductance)
    : LinearSystem(mesh.cells.size()) {
    Real anchors = 0;
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        for (Index fi : mesh.cells[i].faces) {
            const auto& face = mesh.faces[fi];
            const auto other = face.owner == i ? face.neighbor : face.owner;
            const Real k = conductance[fi];
            if (k <= 0) continue;
            diagonal[i] += k;
            if (other == outside) {
                anchors += k;
            } else {
                column.push_back(other);
                off_diagonal.push_back(-k);
            }
        }
        if (diagonal[i] <= 0) throw std::runtime_error("pressure stencil has no diagonal");
        row[i+1] = static_cast<Index>(column.size());
    }
    if (anchors == 0) diagonal.front() *= 2;
}

void LinearSystem::multiply(std::span<const Real> x, std::span<Real> out) const {
    for (Index i = 0; i < x.size(); ++i) {
        Real sum = diagonal[i]*x[i];
        for (Index k = row[i]; k < row[i+1]; ++k) {
            sum += off_diagonal[k]*x[column[k]];
        }
        out[i] = sum;
    }
}

PressureSolver::Level::Level(LinearSystem a) : system(std::move(a)) {}
PressureSolver::PressureSolver(LinearSystem fine, bool) { levels_.emplace_back(std::move(fine)); }

LinearWork PressureSolver::solve(std::span<const Real> rhs, std::span<Real> x,
                                 Real tolerance, int max_steps) {
    const auto& a = levels_.front().system;
    const auto size = rhs.size();
    std::vector<Real> work(size);
    const auto norm = [&]() {
        a.multiply(x,work);
        Real sum = 0;
        for (Index i = 0; i < size; ++i) {
            const Real error = rhs[i]-work[i];
            sum += error*error;
        }
        return std::sqrt(sum);
    };
    const Real initial = norm();
    Real error = initial;
    int iteration = 0;
    while (iteration < max_steps && error > std::max(1e-18,tolerance*initial)) {
        for (Index i = 0; i < size; ++i) {
            Real residual = rhs[i];
            for (Index k = a.row[i]; k < a.row[i+1]; ++k) {
                residual -= a.off_diagonal[k]*x[a.column[k]];
            }
            work[i] = x[i]/3+(2./3)*residual/a.diagonal[i];
        }
        std::copy(work.begin(),work.end(),x.begin());
        ++iteration;
        if (iteration % 8 == 0) error = norm();
    }
    return {iteration,initial,norm()};
}
}
