#include "aero.hpp"
#include <charconv>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <variant>

namespace aero {
namespace {

struct Json {
    using Object = std::map<std::string, Json, std::less<>>;
    using Array = std::vector<Json>;
    std::variant<std::nullptr_t, bool, Real, std::string, Array, Object> value;

    const Object& object() const { return std::get<Object>(value); }
    const Json* find(std::string_view name) const {
        const auto& obj = object();
        const auto i = obj.find(name);
        return i == obj.end() ? nullptr : &i->second;
    }
    template<class T>
    T read(std::string_view name, T fallback) const {
        const auto* selected = find(name);
        return selected ? std::get<T>(selected->value) : fallback;
    }
    Vec vector(std::string_view name, Vec fallback) const {
        const auto* selected = find(name);
        if (!selected) return fallback;
        const auto& array = std::get<Array>(selected->value);
        if (array.size() != 3) throw std::runtime_error("a physical vector must have three components");
        return {std::get<Real>(array[0].value), std::get<Real>(array[1].value),
                std::get<Real>(array[2].value)};
    }
};

class Parser {
    std::string_view input_;
    std::size_t pos_{0};

    [[noreturn]] void fail() const {
        throw std::runtime_error("invalid configuration JSON at byte " + std::to_string(pos_));
    }
    void space() {
        while (pos_ < input_.size() && std::string_view(" \r\n\t").find(input_[pos_]) !=
                                          std::string_view::npos) ++pos_;
    }
    bool take(char c) {
        space();
        if (pos_ < input_.size() && input_[pos_] == c) {
            ++pos_;
            return true;
        }
        return false;
    }
    std::string string() {
        if (!take('"')) fail();
        std::string value;
        while (pos_ < input_.size()) {
            const auto c = input_[pos_++];
            if (c == '"') return value;
            if (c == '\\') {
                if (pos_ >= input_.size()) fail();
                const auto escaped = input_[pos_++];
                const auto index = std::string_view(R"esc("\/bfnrt)esc").find(escaped);
                const std::string_view replacements = "\"\\/\b\f\n\r\t";
                if (index == std::string_view::npos) fail();
                value += replacements[index];
            } else {
                if (static_cast<unsigned char>(c) < 32) fail();
                value += c;
            }
        }
        fail();
    }
    Json value(int depth) {
        if (depth > 40) fail();
        if (take('{')) {
            Json::Object obj;
            if (!take('}')) {
                do {
                    const auto key = string();
                    if (!take(':') || !obj.emplace(key, value(depth+1)).second) fail();
                } while (take(','));
                if (!take('}')) fail();
            }
            return {std::move(obj)};
        }
        if (take('[')) {
            Json::Array array;
            if (!take(']')) {
                do { array.push_back(value(depth+1)); } while (take(','));
                if (!take(']')) fail();
            }
            return {std::move(array)};
        }
        space();
        if (pos_ >= input_.size()) fail();
        if (input_[pos_] == '"') return {string()};
        const auto remainder = input_.substr(pos_);
        if (remainder.starts_with("true")) { pos_ += 4; return {true}; }
        if (remainder.starts_with("false")) { pos_ += 5; return {false}; }
        if (remainder.starts_with("null")) { pos_ += 4; return {nullptr}; }
        Real number;
        const auto [end, ec] = std::from_chars(remainder.begin(), remainder.end(), number);
        if (ec != std::errc{} || !std::isfinite(number)) fail();
        pos_ += end - remainder.begin();
        return {number};
    }

public:
    explicit Parser(std::string_view input) : input_(input) {}
    Json parse() {
        auto result = value(0);
        space();
        if (pos_ != input_.size()) fail();
        return result;
    }
};

int bounded_int(Real value, int minimum, int maximum, std::string_view name) {
    if (value < minimum || value > maximum || std::floor(value) != value) {
        throw std::runtime_error("invalid " + std::string(name));
    }
    return static_cast<int>(value);
}

}

Vec Boundary::imposed_velocity(Vec position) const {
    if (profile == Profile::uniform) return velocity;
    const Vec displacement = position-center;
    const Real a = dot(displacement, axis1)/radius1;
    const Real b = dot(displacement, axis2)/radius2;
    const Real aa = std::max<Real>(0,1-a*a);
    const Real bb = std::max<Real>(0,1-b*b);
    if (profile == Profile::box) return velocity * std::pow(aa*bb, exponent);
    if (profile == Profile::plane) return velocity * std::pow(aa, exponent);
    if (profile == Profile::pipe) {
        return velocity * std::pow(std::max<Real>(0,1-a*a-b*b), exponent);
    }
    const Real radial = std::sqrt(a*a+b*b);
    const Real q = std::clamp((1-radial)/edge,0.0,1.0);
    return velocity * std::pow(q*(2-q), exponent);
}

const Boundary& Config::boundary(Index patch) const {
    const auto i = patches.find(patch);
    if (i == patches.end()) throw std::runtime_error("missing configuration for a mesh patch");
    return i->second;
}

Config Config::read(const std::filesystem::path& path) {
    std::ifstream input(path);
    if (!input) throw std::runtime_error("unable to open configuration");
    const std::string content{std::istreambuf_iterator<char>(input), {}};
    if (content.size() > 1'000'000) throw std::runtime_error("configuration is too large");
    const auto root = Parser(content).parse();
    Config config;
    const auto form = root.read<std::string>("physics", "incompressible");
    if (form != "incompressible" && form != "compressible") {
        throw std::runtime_error("unsupported physics");
    }
    config.compressible = form == "compressible";
    config.density = root.read("density", config.density);
    config.viscosity = root.read("viscosity", config.viscosity);
    config.pressure = root.read("pressure", config.compressible ? 1.0 : 0.0);
    config.gamma = root.read("gamma", config.gamma);
    config.gas_constant = root.read("gas_constant", config.gas_constant);
    config.prandtl = root.read("prandtl", config.prandtl);
    config.velocity = root.vector("velocity", config.velocity);
    config.mach = root.read("mach", config.compressible ?
        norm(config.velocity)/std::sqrt(config.gamma*config.pressure/config.density) : 0.0);
    config.turbulence_ratio = root.read("turbulence_ratio", config.turbulence_ratio);
    if (!(config.density > 0 && config.viscosity >= 0 && config.gamma > 1 &&
          config.gas_constant > 0 && config.prandtl > 0 && config.mach >= 0 &&
          config.turbulence_ratio >= 0 && (!config.compressible || config.pressure > 0))) {
        throw std::runtime_error("non-physical material or farfield state");
    }
    if (const auto* controls = root.find("controls")) {
        config.steps = bounded_int(controls->read("steps", Real(config.steps)),1,1'000'000,"steps");
        config.linear_steps = bounded_int(controls->read("linear_steps", Real(config.linear_steps)),
                                          1,100'000,"linear_steps");
        config.adapt_every = bounded_int(controls->read("adapt_every", Real(config.adapt_every)),
                                          0,1'000'000,"adapt_every");
        config.average_after = bounded_int(controls->read("average_after", Real(config.average_after)),
                                             -1,1'000'000,"average_after");
        config.max_cells = bounded_int(controls->read("max_cells", Real(config.max_cells)),
                                        4,2'000'000,"max_cells");
        config.cfl = controls->read("cfl",config.cfl);
        config.relaxation = controls->read("relaxation",config.relaxation);
        config.tolerance = controls->read("tolerance",config.tolerance);
        config.reorder = controls->read("reorder",config.reorder);
        config.second_order = controls->read("second_order",config.second_order);
        config.multigrid = controls->read("multigrid",config.multigrid);
        config.pressure_correction = controls->read("pressure_correction",config.pressure_correction);
        config.sensor = controls->read("sensor",config.sensor);
        config.decompose = controls->read("decompose",config.decompose);
        if (!(config.cfl > 0 && config.relaxation > 0 && config.relaxation <= 1 &&
              config.tolerance > 0)) throw std::runtime_error("invalid iteration controls");
    }
    const auto* boundary = root.find("patches");
    if (!boundary) throw std::runtime_error("missing patches object");
    const std::map<std::string, BoundaryType> types{
        {"no-slip",BoundaryType::no_slip}, {"slip",BoundaryType::slip},
        {"inlet",BoundaryType::inlet}, {"outlet",BoundaryType::outlet},
        {"symmetry",BoundaryType::symmetry}, {"farfield",BoundaryType::farfield}
    };
    const std::map<std::string, Profile> profiles{
        {"uniform",Profile::uniform}, {"box",Profile::box}, {"plane",Profile::plane},
        {"pipe",Profile::pipe}, {"radial-edge",Profile::radial_edge}
    };
    for (const auto& [tag, spec] : boundary->object()) {
        Index patch{};
        const auto [end, ec] = std::from_chars(tag.data(), tag.data()+tag.size(),patch);
        if (ec != std::errc{} || end != tag.data()+tag.size() || !patch) {
            throw std::runtime_error("invalid patch tag");
        }
        Boundary b;
        b.type = types.at(spec.read<std::string>("type", ""));
        b.profile = profiles.at(spec.read<std::string>("profile", "uniform"));
        b.velocity = spec.vector("velocity", (b.type == BoundaryType::inlet ||
                                b.type == BoundaryType::farfield) ? config.velocity : Vec{});
        b.center = spec.vector("center", b.center);
        b.axis1 = spec.vector("axis1", b.axis1);
        b.axis2 = spec.vector("axis2", b.axis2);
        b.radius1 = spec.read("radius1", b.radius1);
        b.radius2 = spec.read("radius2", b.radius2);
        b.exponent = spec.read("exponent", b.exponent);
        b.edge = spec.read("edge", b.edge);
        b.pressure = spec.read("pressure", config.pressure);
        if (!(norm(b.axis1) > 0 && norm(b.axis2) > 0 && b.radius1 > 0 &&
              b.radius2 > 0 && b.edge > 0 && b.exponent > 0)) {
            throw std::runtime_error("invalid inlet profile");
        }
        b.axis1 = unit(b.axis1);
        b.axis2 = unit(b.axis2);
        if (!config.patches.emplace(patch,b).second) throw std::runtime_error("duplicate patch");
    }
    return config;
}
}
