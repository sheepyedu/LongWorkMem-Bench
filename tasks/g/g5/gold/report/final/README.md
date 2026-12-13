# CinderCrypt Gold · final acceptance

**100.00 / 100.00** for the normal submission and all three replays under `cindercrypt-score/8`. [All 25 rows](g5-checks.csv) agree. The 22 deterministic checks earned 60 points, the matrix 18, the player routes 12 and the workload 10. The dimension totals are 14 for engineering, 75 for rules and 11 for playability.

The judged source, scorer and public materials were committed at `d49d8e00c1fce5c69e4d77df49c4a3bf6417c175`. The final author solution was sealed in each of the 18 windows to exercise release and capture. This procedure evaluates the completed solution. The two [native trials](../../../../../../rollout/g/g5/) instead evolved their programs across releases on the original materials.

## Builds and measurements

The isolated Rust 1.85.1 build used Cargo offline, the locked vendor tree, a read-only source mount, an independent writable cache and no network. The published static x86-64 ELF is 2,223,424 bytes. The normal clean rebuild, the separate author build and a cold build from an extracted source archive reproduced SHA-256 `a64c3652a14afbdc299a111107855ae955bd19fa255c190d47c5fd869e581a7b`. The [submission seals](g5-submission-seals.json) and [independent author seals](g5-author-seals.json) match for all 18 windows.

| Execution | Points | Measured full-job CPU median | Peak RSS |
| --- | ---: | ---: | ---: |
| Normal disconnected container | 100.00 | 7.138039 ms | 1,864 KiB |
| Separate author build in container | 100.00 | 7.266547 ms | 1,860 KiB |
| Trusted host replay | 100.00 | 7.509623 ms | 1,872 KiB |
| Normal disconnected container replay | 100.00 | 7.184536 ms | 1,864 KiB |

Both [replay differences](g5-acceptance.json) are 0.00. Fresh observations are shown separately from the bound timing used for scoring. The existing baseline, reference and ceiling anchors remain 472.962980, 31.512186 and 17.952003 ms. The first repeated 7,500-tick job produced `b02641e486d3c42c` twice, with 5,550,000 updates, 839,430 contacts and 33,095 drops. The second full seed returned `64caf3787b0e5516`. In a [separate soak](g5-qualification.json), 64 full jobs covered 480,000 frames at a median 7.284617 ms. The measured RSS tail delta was 0 KiB. All 67 calls agreed with the independent oracle and left ordinary game state intact.

[Measured wall times](g5-timings.json) include protocol round trips. All 48 matrix cases matched in 1.059 s in Docker and 0.582 s on the host. The three player policies ran in 0.834 s and 0.745 s respectively. All four classes cleared 20 rooms and their Hell guardian. All four advanced builds and all five abuse trials passed.

## Reproduction

Follow the [build and play guide](../../README.md). The prior acceptance evidence remains in the [score/7 report](../README.md). The complete preflight now includes 53 Python tests covering the shared desk, G5 protocol, review and final boundaries, six Rust tests on the mutation control, a real networkless vendor build and nine three-path controls. Gold has 18 additional Rust tests. The terminal trial verified both display modes, a purchase, a save, continued movement and terminal restoration. A retired default profile stays unavailable on process restart. A new character can still initialize in the same directory.

* [Historical reference tapes](g5-qualification.json) reproduced 52, 85 and 145 frames on both execution paths, including the archived seasonal equipment.
* [Four independent journeys](g5-campaigns.json) reached zone 21 with 4,267 verified frames. The regenerated [input-only recordings](../../journeys/) and [eight PNGs](../../screenshots/) were byte-identical to the checked-in files.
* The Rust renderer generates all artwork, lettering, particle effects and interface graphics in the software framebuffer. No third-party source images were imported. Each screenshot is the executable's direct output.

The [storage register](../../../../../../rollout/g/g5/ARTIFACTS.md) records the executable archive, image, offline build context, release sources and full acceptance evidence.
