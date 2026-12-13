#!/bin/sh
set -eu
dest=$1
mkdir -p "$dest"
g++ -std=c++20 -O2 -g1 -fno-omit-frame-pointer -I . src/solve.cpp -o "$dest/solve"
