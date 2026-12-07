#include "aero.hpp"
#include "wire.hpp"
#include <functional>
#include <numeric>
#include <queue>
#include <stdexcept>
#include <unordered_set>

namespace aero {

void Mesh::geometry() {
    for (auto& c : cells) {
        c.faces.clear();
        c.center = {};
        c.volume = 0;
    }
    std::vector<Vec> bases(cells.size());
    std::vector<std::uint32_t> counts(cells.size());
    for (Index i = 0; i < faces.size(); ++i) {
        auto& f = faces[i];
        if (f.owner >= cells.size() || (f.neighbor != outside && f.neighbor >= cells.size())
            || f.owner == f.neighbor || (f.neighbor == outside) != (f.patch != 0)
            || f.nodes.size() < 3 || f.nodes.size() > 32) {
            throw std::runtime_error("invalid face incidence");
        }
        Vec center{};
        for (Index node : f.nodes) {
            if (node >= points.size()) throw std::runtime_error("invalid face vertex");
            center += points[node];
        }
        center = center / static_cast<Real>(f.nodes.size());
        cells[f.owner].faces.push_back(i);
        bases[f.owner] += center;
        ++counts[f.owner];
        if (f.neighbor != outside) {
            cells[f.neighbor].faces.push_back(i);
            bases[f.neighbor] += center;
            ++counts[f.neighbor];
        }
    }
    for (Index i = 0; i < cells.size(); ++i) {
        if (counts[i] < 4) throw std::runtime_error("cell has fewer than four faces");
        bases[i] = bases[i] / counts[i];
    }
    for (auto& f : faces) {
        Vec base{};
        for (Index node : f.nodes) base += points[node];
        base = base / static_cast<Real>(f.nodes.size());
        Real magnitude = 0;
        f.area = {};
        f.center = {};
        for (std::size_t i = 0; i < f.nodes.size(); ++i) {
            const Vec a = points[f.nodes[i]];
            const Vec b = points[f.nodes[(i+1)%f.nodes.size()]];
            const Vec av = 0.5 * cross(a-base, b-base);
            const Real w = norm(av);
            f.center += (a+b+base) * (w/3);
            magnitude += w;
            f.area += av;
        }
        f.measure = norm(f.area);
        if (!(f.measure > 0) || !std::isfinite(f.measure)) {
            throw std::runtime_error("degenerate mesh face");
        }
        f.center = f.center / magnitude;
        f.normal = f.area / f.measure;
        const auto accumulate_cell = [&](Index index, Real sign) {
            auto& c = cells[index];
            const Vec r = bases[index];
            for (std::size_t i = 0; i < f.nodes.size(); ++i) {
                const Vec a = points[f.nodes[i]] - r;
                const Vec b = points[f.nodes[(i+1)%f.nodes.size()]] - r;
                const Vec d = base-r;
                const Real v = sign * dot(d, cross(a,b)) / 6;
                c.volume += v;
                c.center += (d+a+b) * (v/4);
            }
        };
        accumulate_cell(f.owner, 1);
        if (f.neighbor != outside) accumulate_cell(f.neighbor, -1);
    }
    for (Index i = 0; i < cells.size(); ++i) {
        auto& c = cells[i];
        if (!(c.volume > 0) || !std::isfinite(c.volume)) {
            throw std::runtime_error("mesh cell has non-positive volume");
        }
        c.center = bases[i] + c.center/c.volume;
    }
    for (auto& f : faces) {
        const auto a = cells[f.owner].center;
        if (f.neighbor == outside) {
            f.owner_weight = 1;
            f.delta = f.center - a;
        } else {
            const auto b = cells[f.neighbor].center;
            f.delta = b-a;
            const auto left = std::abs(dot(f.center-a,f.normal));
            const auto right = std::abs(dot(b-f.center,f.normal));
            f.owner_weight = right / std::max(1e-30, left+right);
        }
        f.distance = std::max(0.10 * norm(f.delta), dot(f.delta, f.normal));
        if (!(f.distance > 0)) throw std::runtime_error("coincident centers");
    }
}

Mesh Mesh::read(std::istream& stream) {
    wire::expect(stream, abi::mesh_magic);
    const auto np = wire::read<Index>(stream);
    const auto nc = wire::read<Index>(stream);
    const auto nf = wire::read<Index>(stream);
    if (wire::read<Index>(stream) != 0 || np < 4 || np > 4'000'000 ||
        nc < 1 || nc > 2'000'000 || nf < 4 || nf > 10'000'000) {
        throw std::runtime_error("invalid mesh header");
    }
    Mesh mesh;
    mesh.points.resize(np);
    mesh.cells.resize(nc);
    mesh.faces.resize(nf);
    for (auto& p : mesh.points) {
        p = {wire::read<Real>(stream), wire::read<Real>(stream), wire::read<Real>(stream)};
        if (!std::isfinite(norm(p))) throw std::runtime_error("non-finite mesh vertex");
    }
    std::unordered_set<std::uint64_t> ids;
    for (auto& c : mesh.cells) {
        c.id = wire::read<std::uint64_t>(stream);
        c.parent = wire::read<std::uint64_t>(stream);
        if (!c.id || c.id == c.parent || !ids.insert(c.id).second) {
            throw std::runtime_error("invalid persistent cell ID");
        }
    }
    for (auto& f : mesh.faces) {
        f.owner = wire::read<Index>(stream);
        f.neighbor = wire::read<Index>(stream);
        f.patch = wire::read<Index>(stream);
        const auto n = wire::read<Index>(stream);
        if (n < 3 || n > 32) throw std::runtime_error("invalid face size");
        f.nodes.resize(n);
        for (auto& node : f.nodes) node = wire::read<Index>(stream);
    }
    mesh.geometry();
    return mesh;
}

void Mesh::write(std::ostream& stream) const {
    stream.write(abi::mesh_magic.data(), abi::mesh_magic.size());
    wire::write(stream, static_cast<Index>(points.size()));
    wire::write(stream, static_cast<Index>(cells.size()));
    wire::write(stream, static_cast<Index>(faces.size()));
    wire::write(stream, Index{0});
    for (const auto p : points) {
        wire::write(stream, p.x);
        wire::write(stream, p.y);
        wire::write(stream, p.z);
    }
    for (const auto& c : cells) {
        wire::write(stream, c.id);
        wire::write(stream, c.parent);
    }
    for (const auto& f : faces) {
        wire::write(stream, f.owner);
        wire::write(stream, f.neighbor);
        wire::write(stream, f.patch);
        wire::write(stream, static_cast<Index>(f.nodes.size()));
        for (auto node : f.nodes) wire::write(stream, node);
    }
}

void Mesh::reorder() {
    std::vector<Index> order;
    order.reserve(cells.size());
    std::vector<Index> seeds(cells.size());
    std::iota(seeds.begin(), seeds.end(), 0);
    const auto less_degree = [&](Index a, Index b) {
        return cells[a].faces.size() < cells[b].faces.size();
    };
    std::stable_sort(seeds.begin(),seeds.end(),less_degree);
    std::vector<bool> seen(cells.size());
    std::vector<Index> adjacent;
    for (Index seed : seeds) {
        if (seen[seed]) continue;
        std::size_t next = order.size();
        order.push_back(seed);
        seen[seed] = true;
        while (next < order.size()) {
            const Index a = order[next++];
            adjacent.clear();
            for (Index j : cells[a].faces) {
                const auto& f = faces[j];
                const auto b = f.owner == a ? f.neighbor : f.owner;
                if (b == outside || seen[b]) continue;
                seen[b] = true;
                adjacent.push_back(b);
            }
            std::stable_sort(adjacent.begin(),adjacent.end(),less_degree);
            order.insert(order.end(),adjacent.begin(),adjacent.end());
        }
    }
    std::reverse(order.begin(),order.end());
    std::vector<Index> inverse(order.size());
    std::vector<Cell> next;
    next.reserve(order.size());
    for (Index j = 0; j < order.size(); ++j) {
        inverse[order[j]] = j;
        next.push_back(std::move(cells[order[j]]));
        next.back().faces.clear();
    }
    for (Face& f : faces) {
        f.owner = inverse[f.owner];
        if (f.neighbor != outside) f.neighbor = inverse[f.neighbor];
    }
    std::stable_sort(faces.begin(), faces.end(), [](const Face& a, const Face& b) {
        return std::min(a.owner,a.neighbor) < std::min(b.owner,b.neighbor);
    });
    cells = std::move(next);
    for (Index j = 0; j < faces.size(); ++j) {
        const auto& f = faces[j];
        cells[f.owner].faces.push_back(j);
        if (f.neighbor != outside) cells[f.neighbor].faces.push_back(j);
    }
}
}
