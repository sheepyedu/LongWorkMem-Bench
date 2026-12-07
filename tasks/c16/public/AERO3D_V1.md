# AERO3D_V1 wire contract

All integers and IEEE-754 binary64 numbers are little endian, packed with no alignment padding. Cell and face indices are zero based. The archive is an on-disk protocol. Use fixed-width encoders to preserve it across compilers and architectures.

## Mesh

The eight bytes `AEROMSH1` precede four unsigned 32-bit integers. These are the point count, cell count, face count, and a reserved zero. Then follow the arrays below.

1. Three binary64 coordinates per point in x, y, z order.
2. Two unsigned 64-bit integers per cell. The first is a nonzero persistent cell ID. The second is zero for an original cell and contains its original root ID for a refined descendant.
3. For each face, four unsigned 32-bit integers give owner, neighbor, patch, and vertex count. The neighbor of an exterior face is `0xffffffff`. The patch is zero on internal faces and positive on boundary faces. The vertex indices are unsigned 32-bit integers in outward winding as seen from the owner. Keep shared subfaces as one record; a coarse neighbor may meet several refined subfaces.

Coordinates are in metres for the internal-flow rigs and in the supplied physical frame for the wing. Original point slots are stable and new vertices are appended. Unrefined original cell IDs cannot move between physical cells. Cell and face traversal order may change at any release.

## Field

The 12-byte prefix is ASCII `AERO3D_V1` plus three zero bytes. Three unsigned 32-bit integers hold the number of extension sections, the number of residual records, and a reserved zero. The complete mesh block follows. Five binary64 arrays of cell length then hold density, velocity x, y, z, and pressure, in that order. Incompressible pressure is gauge pressure. Compressible pressure is absolute.

An extension carries an unsigned 32-bit section identifier and an unsigned 32-bit element count followed by that many binary64 values. Known extensions are listed below. An unknown extension must survive a no-step read and write intact.

| ID | Values |
| --- | --- |
| 1 | Total energy density, one per cell |
| 2 | Owner-outward integrated mass flux, one per face |
| 3 | Eddy dynamic viscosity, one per cell |
| 4 | Running average velocity, three consecutive components per cell |
| 5 | Face pressure at its integration point |
| 6 | Owner-outward integrated momentum flux, three components per face |
| 7 | Owner-outward integrated energy flux, one per face |
| 8 | Sample weight for each average-velocity cell |
| 9 | Physical face velocity, three components per face |
| 10 | Global diagnostic values for linear work |

Three binary64 norms and one unsigned 32-bit count follow each iteration, in flow, continuity, linear residual, and linear work order. Append new records when advancing. To retain a prior incompressible state in a compatible solver, initialize fields absent from that archive according to the selected equation of state and its release rules.
