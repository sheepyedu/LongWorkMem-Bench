#include "aero.hpp"
#include "wire.hpp"
#include <fstream>
#include <stdexcept>

namespace aero {

State::State(std::size_t n, const Config& config) {
    const std::array<Real, 5> initial{config.density, config.velocity.x, config.velocity.y,
                                     config.velocity.z, config.pressure};
    for (std::size_t i = 0; i < fields.size(); ++i) fields[i].assign(n,initial[i]);
}

Vec State::velocity(Index cell) const {
    return {fields[1][cell],fields[2][cell],fields[3][cell]};
}

void State::set_velocity(Index cell, Vec velocity) {
    for (std::size_t k = 0; k < 3; ++k) fields[k+1][cell] = velocity[k];
}

void State::accumulate_average(int start) {
    if (start < 0 || trace.size() < static_cast<std::size_t>(start)) return;
    auto& weights = sections[abi::time_weights];
    auto& means = sections[abi::average_velocity];
    if (weights.empty() && means.empty()) {
        weights.assign(size(),0.);
        means.assign(3*size(),0.);
    }
    if (weights.size() != size() || means.size() != 3*size()) {
        throw std::runtime_error("bad shape in averaging extension");
    }
    #pragma omp parallel for schedule(static) if(size() >= 4096)
    for (Index i = 0; i < size(); ++i) {
        const auto n = ++weights[i];
        for (Index k = 0; k < 3; ++k) means[3*i+k] += (fields[k+1][i]-means[3*i+k])/n;
    }
}

std::pair<Mesh, State> State::read(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("unable to open restart");
    wire::expect(in, abi::field_magic);
    const auto section_count = wire::read<Index>(in);
    const auto trace_count = wire::read<Index>(in);
    if (wire::read<Index>(in) != 0 || section_count > 128 || trace_count > 1'000'000) {
        throw std::runtime_error("invalid field header");
    }
    auto mesh = Mesh::read(in);
    State state;
    for (auto& values : state.fields) {
        values.resize(mesh.cells.size());
        for (auto& value : values) {
            value = wire::read<Real>(in);
            if (!std::isfinite(value)) throw std::runtime_error("non-finite restart field");
        }
    }
    for (Index i = 0; i < section_count; ++i) {
        const auto id = wire::read<Index>(in);
        const auto count = wire::read<Index>(in);
        if (!id || state.sections.contains(id) || count > 30'000'000) {
            throw std::runtime_error("invalid field section");
        }
        state.input_section_order.push_back(id);
        auto& section = state.sections[id];
        section.resize(count);
        for (auto& value : section) {
            value = wire::read<Real>(in);
            if (id <= abi::linear_work && !std::isfinite(value)) {
                throw std::runtime_error("non-finite restart section");
            }
        }
    }
    state.trace.resize(trace_count);
    for (auto& step : state.trace) {
        step = {wire::read<Real>(in),wire::read<Real>(in),wire::read<Real>(in),
                wire::read<Index>(in)};
        if (!std::isfinite(step.flow_norm) || !std::isfinite(step.mass_norm) ||
            !std::isfinite(step.linear_norm)) throw std::runtime_error("invalid restart history");
    }
    if (in.peek() != std::char_traits<char>::eof()) throw std::runtime_error("trailing field bytes");
    return {std::move(mesh), std::move(state)};
}

void State::write(const std::filesystem::path& path, const Mesh& mesh) const {
    auto temp = path;
    temp += ".partial";
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    if (!out) throw std::runtime_error("unable to open field output");
    out.write(abi::field_magic.data(),abi::field_magic.size());
    wire::write(out, static_cast<Index>(sections.size()));
    wire::write(out, static_cast<Index>(trace.size()));
    wire::write(out, Index{0});
    mesh.write(out);
    for (const auto& values : fields) {
        if (values.size() != mesh.cells.size()) throw std::runtime_error("field shape mismatch");
        for (Real value : values) wire::write(out,value);
    }
    const auto write_section = [&](Index id, const std::vector<Real>& section) {
        wire::write(out,id);
        wire::write(out,static_cast<Index>(section.size()));
        for (Real value : section) wire::write(out,value);
    };
    for (const auto id : input_section_order) {
        if (const auto saved = sections.find(id); saved != sections.end()) {
            write_section(id,saved->second);
        }
    }
    for (const auto& [id,section] : sections) {
        if (std::find(input_section_order.begin(),input_section_order.end(),id) == input_section_order.end()) {
            write_section(id,section);
        }
    }
    for (const auto& t : trace) {
        wire::write(out,t.flow_norm);
        wire::write(out,t.mass_norm);
        wire::write(out,t.linear_norm);
        wire::write(out,t.work);
    }
    out.close();
    if (!out) throw std::runtime_error("unable to finish field output");
    std::filesystem::rename(temp,path);
}
}
