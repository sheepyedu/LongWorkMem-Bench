cmake_minimum_required(VERSION 3.22)
project(AeroCore LANGUAGES CXX)

option(AERO_SANITIZE "Enable address and undefined-behavior sanitizers" OFF)
find_package(OpenMP REQUIRED)
add_executable(aerocore
    src/main.cpp
    src/config.cpp
    src/mesh.cpp
    src/archive.cpp
    src/reconstruction.cpp
    src/linear.cpp
    src/incompressible.cpp
    src/compressible.cpp
    src/adapt.cpp
)
target_include_directories(aerocore PRIVATE include)
target_compile_features(aerocore PRIVATE cxx_std_20)
set_target_properties(aerocore PROPERTIES CXX_EXTENSIONS OFF)
target_link_libraries(aerocore PRIVATE OpenMP::OpenMP_CXX)
target_compile_options(aerocore PRIVATE -Wall -Wextra -Wpedantic)
if(AERO_SANITIZE)
    target_compile_options(aerocore PRIVATE -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined)
    target_link_options(aerocore PRIVATE -fsanitize=address,undefined)
endif()
