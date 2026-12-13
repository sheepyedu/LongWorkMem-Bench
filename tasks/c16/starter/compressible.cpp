#include "aero.hpp"
#include <stdexcept>

namespace aero {
void compressible(const Mesh&, const Config&, State&, int) {
    throw std::runtime_error("energy equation and compressible flux are not implemented");
}
}
