#include "aero.hpp"
#include <charconv>
#include <fstream>
#include <iostream>
#include <omp.h>
#include <stdexcept>
#include <unordered_set>

namespace {

struct Options {
    std::filesystem::path mesh, config, out, restart;
    int threads{1}, steps{-1};
};

int integer(std::string_view input) {
    int n{};
    const auto [end,error] = std::from_chars(input.begin(),input.end(),n);
    if (error != std::errc{} || end != input.end()) throw std::runtime_error("expected integer");
    return n;
}

Options options(int argc, char** argv) {
    if ((argc-1)%2) throw std::runtime_error("expected an argument after every option");
    Options opt;
    std::unordered_set<std::string_view> used;
    for (int i = 1; i < argc; i += 2) {
        const std::string_view key = argv[i], value = argv[i+1];
        if (!used.insert(key).second) throw std::runtime_error("duplicate command-line option");
        if (key == "--mesh") opt.mesh = value;
        else if (key == "--config") opt.config = value;
        else if (key == "--out") opt.out = value;
        else if (key == "--restart") opt.restart = value;
        else if (key == "--threads") opt.threads = integer(value);
        else if (key == "--steps") {
            opt.steps = integer(value);
            if (opt.steps < 0 || opt.steps > 1'000'000) {
                throw std::runtime_error("invalid step override");
            }
        } else throw std::runtime_error("unknown option");
    }
    if (opt.mesh.empty() || opt.config.empty() || opt.out.empty() ||
        opt.threads < 1 || opt.threads > 64) {
        throw std::runtime_error("usage: aerocore --mesh M --config C --threads N --out F [--restart F]");
    }
    return opt;
}

void validate_restart(const aero::Mesh& base, const aero::Mesh& restart) {
    std::unordered_set<std::uint64_t> roots;
    for (const auto& cell : base.cells) roots.insert(cell.id);
    if (restart.points.size() < base.points.size()) throw std::runtime_error("restart mesh mismatch");
    for (std::size_t i = 0; i < base.points.size(); ++i) {
        if (aero::norm(base.points[i]-restart.points[i]) > 1e-13) {
            throw std::runtime_error("restart mesh coordinates do not match the supplied grid");
        }
    }
    for (const auto& cell : restart.cells) {
        const auto root = cell.parent ? cell.parent : cell.id;
        if (!roots.contains(root)) throw std::runtime_error("restart mesh lineage mismatch");
    }
}

}

int main(int argc, char** argv) {
    try {
        const auto start_time = std::chrono::steady_clock::now();
        if (argc == 2 && std::string_view(argv[1]) == "--version") {
            std::cout << "aerocore AERO3D_V1\n";
            return 0;
        }
        const auto opt = options(argc, argv);
        omp_set_dynamic(0);
        omp_set_num_threads(opt.threads);
        auto config = aero::Config::read(opt.config);
        // Leave time to write the last complete conservative state within
        // the public process deadline even on the most irregular grid.
        if (opt.steps < 0) {
            config.deadline = start_time + std::chrono::seconds(112);
        } else {
            config.steps = opt.steps;
        }
        std::ifstream input(opt.mesh, std::ios::binary);
        if (!input) throw std::runtime_error("unable to open mesh");
        auto mesh = aero::Mesh::read(input);
        if (input.peek() != std::char_traits<char>::eof()) throw std::runtime_error("trailing mesh bytes");
        aero::State state;
        if (opt.restart.empty()) {
            if (config.reorder) mesh.reorder();
            state = aero::State(mesh.cells.size(),config);
        } else {
            auto [checkpoint_mesh, checkpoint] = aero::State::read(opt.restart);
            validate_restart(mesh,checkpoint_mesh);
            mesh = std::move(checkpoint_mesh);
            state = std::move(checkpoint);
        }
        if (mesh.cells.size() > config.max_cells) throw std::runtime_error("mesh exceeds cell budget");
        const auto advance = config.compressible ? aero::compressible : aero::incompressible;
        int remaining = config.steps;
        while (remaining > 0 && config.iteration_time_left()) {
            const auto start = state.trace.size();
            const int interval = config.adapt_every > 0 ? config.adapt_every : remaining;
            const int work = std::min(remaining,interval);
            advance(mesh,config,state,work);
            const auto completed = state.trace.size()-start;
            remaining -= work;
            if (!config.iteration_time_left() || remaining <= 0 || !completed) break;
            // A topology change invalidates the face fluxes and pressure hierarchy.
            // Reserve time for rebuilding them and advancing on the refined mesh.
            const auto remaining_time = config.deadline-std::chrono::steady_clock::now();
            if (remaining_time < std::chrono::seconds(42)) break;
            const bool refined = config.adapt_every > 0 && aero::adapt(mesh,state,config);
            if (!refined && completed < static_cast<std::size_t>(work)) break;
        }
        state.write(opt.out,mesh);
        if (state.trace.empty()) {
            std::cout << "{\"cells\":" << mesh.cells.size() << ",\"steps\":0}\n";
        } else {
            std::cout << "{\"cells\":" << mesh.cells.size() << ",\"steps\":" << state.trace.size()
                      << ",\"steady_residual\":" << state.trace.back().flow_norm << "}\n";
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "aerocore: " << error.what() << '\n';
        return 2;
    }
}
