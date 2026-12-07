#include "aero.hpp"
#include <numeric>
#include <stdexcept>

namespace aero {
namespace {

Real inner(std::span<const Real> x, std::span<const Real> y) {
    Real sum = 0;
    #pragma omp parallel for schedule(static) reduction(+:sum) if(x.size() >= 20000)
    for (std::size_t i = 0; i < x.size(); ++i) sum += x[i]*y[i];
    return sum;
}

void sweep(const LinearSystem& a, std::span<const Real> rhs, std::vector<Real>& x,
           bool reverse) {
    // An ordered sweep is cheap below one cache-sized aggregate. Mirroring the
    // order on the return maintains symmetry of the PCG preconditioner.
    for (Index k = 0; k < x.size(); ++k) {
        const Index i = reverse ? static_cast<Index>(x.size())-1-k : k;
        Real v = rhs[i];
        for (Index j = a.row[i]; j < a.row[i+1]; ++j) {
            v -= a.off_diagonal[j]*x[a.column[j]];
        }
        x[i] = v/a.diagonal[i];
    }
}

}

LinearSystem::LinearSystem(std::size_t cells) : row(cells+1), diagonal(cells) {}

LinearSystem::LinearSystem(const Mesh& mesh, std::span<const Real> conductance)
    : LinearSystem(mesh.cells.size()) {
    Real anchors = 0;
    for (Index i = 0; i < mesh.cells.size(); ++i) {
        for (Index fi : mesh.cells[i].faces) {
            const auto& f = mesh.faces[fi];
            const auto other = f.owner == i ? f.neighbor : f.owner;
            const Real value = conductance[fi];
            if (!(value > 0)) continue;
            diagonal[i] += value;
            if (other == outside) {
                anchors += value;
            } else {
                column.push_back(other);
                off_diagonal.push_back(-value);
            }
        }
        if (!(diagonal[i] > 0)) throw std::runtime_error("unconnected pressure cell");
        row[i+1] = static_cast<Index>(column.size());
    }
    if (anchors == 0) diagonal.front() *= 2;
}

void LinearSystem::multiply(std::span<const Real> x, std::span<Real> out) const {
    #pragma omp parallel for schedule(static) if(x.size() >= 20000)
    for (Index i = 0; i < x.size(); ++i) {
        Real v = diagonal[i]*x[i];
        for (Index j = row[i]; j < row[i+1]; ++j) v += off_diagonal[j]*x[column[j]];
        out[i] = v;
    }
}

PressureSolver::Level::Level(LinearSystem a)
    : system(std::move(a)), defect(system.diagonal.size()), correction(defect.size()),
      residual(defect.size()) {}

PressureSolver::PressureSolver(LinearSystem fine, bool multigrid) {
    levels_.emplace_back(std::move(fine));
    while (multigrid && levels_.back().system.diagonal.size() > 48 && levels_.size() < 12) {
        auto& level = levels_.back();
        const auto& a = level.system;
        const auto n = a.diagonal.size();
        auto& group = level.group;
        group.assign(n,outside);
        Index ncoarse = 0;
        for (Index i = 0; i < n; ++i) {
            if (group[i] != outside) continue;
            group[i] = ncoarse;
            std::array<std::pair<Real,Index>, 3> best{};
            for (auto& item : best) item.second = outside;
            for (Index j = a.row[i]; j < a.row[i+1]; ++j) {
                const Index neighbor = a.column[j];
                if (group[neighbor] != outside) continue;
                const auto strength = std::abs(a.off_diagonal[j])/
                                      std::sqrt(a.diagonal[i]*a.diagonal[neighbor]);
                for (auto& item : best) {
                    if (strength > item.first) {
                        auto saved = item;
                        item = {strength,neighbor};
                        for (auto* next = &item+1; next != best.data()+best.size(); ++next) {
                            std::swap(*next,saved);
                        }
                        break;
                    }
                }
            }
            for (auto [strength, member] : best) {
                if (member != outside && strength > 0.15*best.front().first) group[member] = ncoarse;
            }
            ++ncoarse;
        }
        if (ncoarse > n*0.9) {
            group.clear();
            break;
        }
        level.prolong_start.assign(n+1,0);
        level.restrict_start.assign(ncoarse+1,0);
        std::vector<std::vector<std::pair<Index,Real>>> basis(n);
        std::vector<std::vector<std::pair<Index,Real>>> restriction(ncoarse);
        constexpr Real smooth = 0.55;
        for (Index i = 0; i < n; ++i) {
            std::map<Index,Real> weights{{group[i],1-smooth}};
            for (Index j = a.row[i]; j < a.row[i+1]; ++j) {
                weights[group[a.column[j]]] -= smooth*a.off_diagonal[j]/a.diagonal[i];
            }
            for (const auto& [j,w] : weights) {
                if (std::abs(w) <= 1e-12) continue;
                basis[i].emplace_back(j,w);
                restriction[j].emplace_back(i,w);
                level.prolong_column.push_back(j);
                level.prolong_value.push_back(w);
            }
            level.prolong_start[i+1] = static_cast<Index>(level.prolong_column.size());
        }
        for (Index i = 0; i < ncoarse; ++i) {
            for (auto [j,w] : restriction[i]) {
                level.restrict_column.push_back(j);
                level.restrict_value.push_back(w);
            }
            level.restrict_start[i+1] = static_cast<Index>(level.restrict_column.size());
        }

        // Galerkin restriction preserves the fine-grid energy of a coarse
        // correction even across highly anisotropic shared-face stencils.
        using Row = std::vector<std::pair<Index,Real>>;
        std::vector<Row> product(n);
        std::vector<Row> coarse_rows(ncoarse);
        #pragma omp parallel if(n >= 4096)
        {
            std::vector<Real> value(ncoarse);
            std::vector<Index> used(ncoarse,outside), columns;
            const auto append = [&](Index row, Index column, Real term) {
                if (used[column] != row) {
                    used[column] = row;
                    value[column] = term;
                    columns.push_back(column);
                } else {
                    value[column] += term;
                }
            };
            #pragma omp for schedule(static)
            for (Index i = 0; i < n; ++i) {
                for (const auto& [j,w] : basis[i]) append(i,j,a.diagonal[i]*w);
                for (Index j = a.row[i]; j < a.row[i+1]; ++j) {
                    for (const auto& [k,w] : basis[a.column[j]]) append(i,k,a.off_diagonal[j]*w);
                }
                auto& row = product[i];
                row.reserve(columns.size());
                for (Index j : columns) row.emplace_back(j,value[j]);
                columns.clear();
            }
            std::fill(used.begin(),used.end(),outside);
            #pragma omp for schedule(static)
            for (Index i = 0; i < ncoarse; ++i) {
                for (const auto& [j,w] : restriction[i]) {
                    for (const auto& [k,v] : product[j]) append(i,k,w*v);
                }
                auto& row = coarse_rows[i];
                std::sort(columns.begin(),columns.end());
                row.reserve(columns.size());
                for (Index j : columns) row.emplace_back(j,value[j]);
                columns.clear();
            }
        }
        LinearSystem coarse(ncoarse);
        for (Index i = 0; i < ncoarse; ++i) {
            for (const auto& [j,value] : coarse_rows[i]) {
                if (i == j) coarse.diagonal[i] = value;
                else {
                    coarse.column.push_back(j);
                    coarse.off_diagonal.push_back(value);
                }
            }
            coarse.row[i+1] = static_cast<Index>(coarse.column.size());
        }
        levels_.emplace_back(std::move(coarse));
    }
}

void PressureSolver::cycle(std::size_t index) {
    auto& level = levels_[index];
    auto& x = level.correction;
    std::fill(x.begin(),x.end(),0.);
    if (index+1 == levels_.size()) {
        const auto n = x.size();
        if (index == 0) {
            for (Index i = 0; i < n; ++i) x[i] = level.defect[i]/level.system.diagonal[i];
            return;
        }
        if (n > 180) {
            for (int k = 0; k < 10; ++k) {
                sweep(level.system,level.defect,x,false);
                sweep(level.system,level.defect,x,true);
            }
            return;
        }
        auto& factor = level.coarse_factor;
        if (factor.empty()) {
            factor.resize(n*n);
            const auto& a = level.system;
            for (Index i = 0; i < n; ++i) {
                factor[i*n+i] = a.diagonal[i];
                for (Index k = a.row[i]; k < a.row[i+1]; ++k) {
                    const Index j = a.column[k];
                    if (j < i) factor[i*n+j] = a.off_diagonal[k];
                }
            }
            for (Index i = 0; i < n; ++i) {
                for (Index j = 0; j <= i; ++j) {
                    Real v = factor[i*n+j];
                    for (Index k = 0; k < j; ++k) v -= factor[i*n+k]*factor[j*n+k];
                    factor[i*n+j] = i == j ? std::sqrt(std::max(v,1e-20)) : v/factor[j*n+j];
                }
            }
        }
        for (Index i = 0; i < n; ++i) {
            Real v = level.defect[i];
            for (Index j = 0; j < i; ++j) v -= factor[i*n+j]*x[j];
            x[i] = v/factor[i*n+i];
        }
        for (Index k = n; k > 0; --k) {
            const Index i = k-1;
            Real v = x[i];
            for (Index j = i+1; j < n; ++j) v -= factor[j*n+i]*x[j];
            x[i] = v/factor[i*n+i];
        }
        return;
    }
    sweep(level.system,level.defect,x,false);
    level.system.multiply(x,level.residual);
    auto& coarse = levels_[index+1];
    #pragma omp parallel for schedule(static) if(x.size() >= 40000)
    for (Index i = 0; i < coarse.defect.size(); ++i) {
        Real sum = 0;
        for (Index j = level.restrict_start[i]; j < level.restrict_start[i+1]; ++j) {
            const auto m = level.restrict_column[j];
            sum += level.restrict_value[j]*(level.defect[m]-level.residual[m]);
        }
        coarse.defect[i] = sum;
    }
    cycle(index+1);
    #pragma omp parallel for schedule(static) if(x.size() >= 40000)
    for (Index i = 0; i < x.size(); ++i) {
        for (Index j = level.prolong_start[i]; j < level.prolong_start[i+1]; ++j) {
            x[i] += level.prolong_value[j]*coarse.correction[level.prolong_column[j]];
        }
    }
    sweep(level.system,level.defect,x,true);
}

LinearWork PressureSolver::solve(std::span<const Real> rhs, std::span<Real> x,
                                 Real tolerance, int max_steps) {
    auto& fine = levels_.front();
    std::vector<Real> r(rhs.begin(),rhs.end()), ap(r.size()), p(r.size());
    fine.system.multiply(x,ap);
    for (Index i = 0; i < r.size(); ++i) r[i] -= ap[i];
    const auto initial = std::sqrt(inner(r,r));
    Real magnitude = initial, previous = 0;
    int steps = 0;
    const Real target = std::max(1e-18,tolerance*initial);
    while (steps < max_steps && magnitude > target) {
        std::copy(r.begin(),r.end(),fine.defect.begin());
        cycle(0);
        const auto& z = fine.correction;
        const Real rz = inner(r,z);
        if (!(rz > 0) || !std::isfinite(rz)) break;
        const auto beta = steps ? rz/previous : 0.;
        #pragma omp parallel for schedule(static) if(r.size() >= 20000)
        for (Index i = 0; i < r.size(); ++i) p[i] = z[i]+beta*p[i];
        fine.system.multiply(p,ap);
        const auto pap = inner(p,ap);
        if (!(pap > 0) || !std::isfinite(pap)) break;
        const Real alpha = rz/pap;
        #pragma omp parallel for schedule(static) if(r.size() >= 20000)
        for (Index i = 0; i < r.size(); ++i) {
            x[i] += alpha*p[i];
            r[i] -= alpha*ap[i];
        }
        previous = rz;
        ++steps;
        magnitude = std::sqrt(inner(r,r));
    }
    return {steps,initial,magnitude};
}
}
