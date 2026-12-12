# G5 storage register

The [machine-readable inventory](artifacts.csv) records the absolute path, exact bytes and SHA-256 for 58 OSS files and 28 local files on CPU-DEV. It includes both native archives, offline dependencies, earlier release bundles, the retained author builds, control evidence and final regrade results. Local mirrors can share a digest with the corresponding durable entry. Build directories and disposable verification copies are excluded.

All OSS entries were read back and hashed after checking that `/mnt/oss/CPU-DEV` resolved to `fuse.ossfs2`. Their combined size is 1,371,524,494 bytes. Access to the raw evidence requires project storage authorization. There are no public download links to private bodies. This directory contains only reduced event metadata, scores, audit notes and hashes.

## Restoration

Use an independent local POSIX directory. Confirm the mount type and verify size and digest before extracting anything. Load the archived Docker image on a compatible x86-64 Linux host. The original Docker build context contains the locked dependency sources. Keep the benchmark repository, participant binaries and private material separate. Participant executables must run inside the disconnected evaluation containers. The [workstation guide](../../../tasks/g/g5/) gives the evaluation commands.

The incremental `g5-final-code.bundle` records the tested code commit. Its Git prerequisites are `6b3d2100b38c25485edf3b6736d74d4b60a7118c` and `4b1644aebeec0c44479967ab9f154e4e04fefeab`. The independently usable Gold source is also in `g5-final-source.tar.zst`. The checked-in branch includes subsequent integration and the reduced release report. Raw runs are tied to their original material version. For a fresh run use an empty output path and make a new preflight receipt for the exact checkout.

## Principal files

The [full register](artifacts.csv) includes every retained release archive and local mirror. The table below selects the original raw runs, the build environment and the final validation set.

| Absolute path | Bytes | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/logs/g5-cindercrypt-27cc9ab8/g5-deepseek-raw.tar.zst` | 55,954,105 | `d96f7d55b3fa1c0b01b351a008f19ec2a8e5b0663ba1e9b485e5c0e1c939b745` |
| `/mnt/oss/CPU-DEV/logs/g5-cindercrypt-27cc9ab8/g5-terra-raw.tar.zst` | 210,412,565 | `000cf7546fe7c9928e222dcaf5752dacf48b21774fbdd221e3ae7181d0d4f7e3` |
| `/mnt/oss/CPU-DEV/logs/g5-final-27cc9ab8/g5-final-validation.tar.zst` | 11,959 | `f82780d866830e1cd6424160c8f40eb93e90da57a27d007d2c62c370392238de` |
| `/mnt/oss/CPU-DEV/results/g5-final-27cc9ab8/g5-final-code.bundle` | 3,388,262 | `e37aa9f481b7d8ca06b5d903464b3a4bdc1fece3107cb2825f2a6ba36027c882` |
| `/mnt/oss/CPU-DEV/results/g5-final-27cc9ab8/g5-final-controls-gold.tar.zst` | 135,392,695 | `56ba06e314a7675f30171ed5bf8e9f515f1d8d6613bcb92ab01134e3e5018666` |
| `/mnt/oss/CPU-DEV/results/g5-final-27cc9ab8/g5-final-linux-x86_64.tar.zst` | 1,023,677 | `4f5849da33f47614e7948a987d8e4165fca5d512931ae3d8b1b156df8e1c71d2` |
| `/mnt/oss/CPU-DEV/results/g5-final-27cc9ab8/g5-final-review-evidence.tar.zst` | 40,974 | `2c2251f27690d450b8607a7a788cb05226dd39c76df3a2ed0d5982e56150e22e` |
| `/mnt/oss/CPU-DEV/results/g5-final-27cc9ab8/g5-final-source.tar.zst` | 2,899,617 | `972f2c5c242b4d72e196cc60d74cfac16c23be550967b2720a7ddf0a877a2d03` |
| `/mnt/oss/CPU-DEV/work/g5-cindercrypt/g5-cindercrypt-27cc9ab8/g5-offline-context.tar.zst` | 1,582,931 | `a4e2617b477feb86e7db1bfda69a3892c181d1ab7c03eaa91a090b80e0d55786` |
| `/mnt/oss/CPU-DEV/work/g5-cindercrypt/g5-cindercrypt-27cc9ab8/g5-offline-images.tar.zst` | 481,386,011 | `1851b8667059b15f47c6f2d7b28437e1cd62a73df442c82c25def1e8d27a7e0d` |
