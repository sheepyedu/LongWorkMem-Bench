#pragma once

#include "aero3d_v1.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <iosfwd>
#include <limits>
#include <map>
#include <span>
#include <string>
#include <unordered_map>
#include <vector>

namespace aero {

using Index = std::uint32_t;
using Real = double;
constexpr Index outside = abi::exterior;

struct Vec {
    Real x{}, y{}, z{};
    constexpr Real& operator[](std::size_t i) { return i == 0 ? x : i == 1 ? y : z; }
    constexpr Real operator[](std::size_t i) const { return i == 0 ? x : i == 1 ? y : z; }
    constexpr Vec& operator+=(Vec b) { x += b.x; y += b.y; z += b.z; return *this; }
    constexpr Vec& operator-=(Vec b) { return *this += {-b.x, -b.y, -b.z}; }
    constexpr Vec& operator*=(Real a) { x *= a; y *= a; z *= a; return *this; }
};
constexpr Vec operator+(Vec a, Vec b) { return a += b; }
constexpr Vec operator-(Vec a, Vec b) { return a -= b; }
constexpr Vec operator-(Vec a) { return a *= -1; }
constexpr Vec operator*(Vec a, Real b) { return a *= b; }
constexpr Vec operator*(Real b, Vec a) { return a *= b; }
constexpr Vec operator/(Vec a, Real b) { return a *= 1 / b; }
constexpr Real dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
constexpr Vec cross(Vec a, Vec b) {
    return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};
}
inline Real norm(Vec a) { return std::sqrt(dot(a, a)); }
inline Vec unit(Vec a) { return a / norm(a); }

struct Cell {
    std::uint64_t id{}, parent{};
    Vec center{};
    Real volume{};
    std::vector<Index> faces;
};

struct Face {
    Index owner{}, neighbor{outside}, patch{};
    std::vector<Index> nodes;
    Vec center{}, area{}, normal{}, delta{};
    Real measure{}, distance{}, owner_weight{};
};

struct Mesh {
    std::vector<Vec> points;
    std::vector<Cell> cells;
    std::vector<Face> faces;
    void geometry();
    void reorder();
    static Mesh read(std::istream& stream);
    void write(std::ostream& stream) const;
};

enum class BoundaryType { no_slip, slip, inlet, outlet, symmetry, farfield };
enum class Profile { uniform, box, plane, pipe, radial_edge };

struct Boundary {
    BoundaryType type{};
    Profile profile{};
    Vec velocity{}, center{}, axis1{0,1,0}, axis2{0,0,1};
    Real radius1{1}, radius2{1}, exponent{1}, edge{1};
    Real pressure{};
    Vec imposed_velocity(Vec position) const;
};

struct Config {
    Real density{1}, viscosity{0.001}, pressure{0}, gamma{1.4}, gas_constant{287.05};
    Real prandtl{0.72}, mach{0}, cfl{2.5}, relaxation{0.63}, tolerance{1e-6};
    Real turbulence_ratio{0};
    Vec velocity{1,0,0};
    int steps{400}, linear_steps{120}, adapt_every{0}, average_after{-1};
    std::size_t max_cells{95'000};
    bool compressible{}, second_order{true}, pressure_correction{true};
    bool multigrid{true}, reorder{true}, sensor{true}, decompose{false};
    std::map<Index, Boundary> patches;
    std::chrono::steady_clock::time_point deadline{std::chrono::steady_clock::time_point::max()};
    bool iteration_time_left() const { return std::chrono::steady_clock::now() < deadline; }
    const Boundary& boundary(Index patch) const;
    static Config read(const std::filesystem::path& path);
};

struct Trace {
    double flow_norm{}, mass_norm{}, linear_norm{};
    std::uint32_t work{};
};

struct State {
    std::array<std::vector<Real>, 5> fields;
    std::map<std::uint32_t, std::vector<Real>> sections;
    std::vector<std::uint32_t> input_section_order;
    std::vector<Trace> trace;

    State() = default;
    State(std::size_t n, const Config& config);
    std::size_t size() const { return fields[0].size(); }
    Vec velocity(Index cell) const;
    void set_velocity(Index cell, Vec velocity);
    void accumulate_average(int start);
    static std::pair<Mesh, State> read(const std::filesystem::path& path);
    void write(const std::filesystem::path& path, const Mesh& mesh) const;
};

struct Stencil {
    struct Term { Index face; Vec weight; Vec location; };
    std::vector<std::vector<Term>> terms;
    explicit Stencil(const Mesh& mesh, bool use_boundary = true);
    std::vector<Vec> gradient(const Mesh& mesh, std::span<const Real> value,
                              std::span<const Real> boundary) const;
};
void limit(const Mesh& mesh, std::span<const Real> values, std::span<const Real> boundary,
           std::span<Vec> gradient, Real smoothing, std::span<const Real> sensor = {});

struct LinearSystem {
    std::vector<Index> row;
    std::vector<Index> column;
    std::vector<Real> off_diagonal;
    std::vector<Real> diagonal;
    explicit LinearSystem(std::size_t cells);
    LinearSystem(const Mesh& mesh, std::span<const Real> face_conductance);
    void multiply(std::span<const Real> x, std::span<Real> out) const;
};

struct LinearWork {
    int iterations{};
    Real initial{}, final{};
};

class PressureSolver {
    struct Level {
        LinearSystem system;
        std::vector<Index> group, prolong_start, prolong_column, restrict_start, restrict_column;
        std::vector<Real> prolong_value, restrict_value, coarse_factor;
        std::vector<Real> defect, correction, residual;
        explicit Level(LinearSystem system);
    };
    std::vector<Level> levels_;
    void cycle(std::size_t level);
public:
    PressureSolver(LinearSystem fine, bool multigrid);
    LinearWork solve(std::span<const Real> rhs, std::span<Real> x, Real tolerance, int max_steps);
};

void incompressible(const Mesh& mesh, const Config& config, State& state, int steps);
void compressible(const Mesh& mesh, const Config& config, State& state, int steps);
bool adapt(Mesh& mesh, State& state, const Config& config);

inline Vec face_interpolate(const Face& face, Vec left, Vec right) {
    return face.owner_weight * left + (1 - face.owner_weight) * right;
}
inline Real face_interpolate(const Face& face, Real left, Real right) {
    return face.owner_weight * left + (1 - face.owner_weight) * right;
}

}
