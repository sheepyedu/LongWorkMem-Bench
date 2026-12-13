#pragma once
#include <array>
#include <cstdint>

namespace aero::abi {
inline constexpr std::array<char, 8> mesh_magic{'A','E','R','O','M','S','H','1'};
inline constexpr std::array<char, 12> field_magic{'A','E','R','O','3','D','_','V','1',0,0,0};
inline constexpr std::uint32_t exterior = 0xffffffffU;
inline constexpr std::uint64_t no_parent = 0;
enum Section : std::uint32_t {
    total_energy = 1,        // cell: energy per unit volume
    face_mass_flow = 2,      // face: outward mass flow from owner
    turbulent_viscosity = 3, // cell: dynamic viscosity
    average_velocity = 4,    // cell: three consecutive components
    face_pressure = 5,       // face: pressure at integration point
    face_momentum = 6,       // face: three consecutive integrated flux components
    face_energy_flow = 7,    // face: integrated energy flux
    time_weights = 8,        // cell: time-average sample weights
    face_boundary_velocity = 9, // face: three physical velocity components
    linear_work = 10,        // global: iteration count and initial/final norms
};
}
