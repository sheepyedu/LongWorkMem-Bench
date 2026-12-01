# Dark Front · frozen English board

Run batch `20261202-dark-front-v1` uses seed 17217, 24 windows, 96 pulses and the score edition `s9-darkfront-score-v2`. The results in this directory can be checked against the complete public-call journals retained under the batch directory on the experiment host. The model receives only its English arcade packet and the seat tools. [Task, tool contract and replay commands](../../tasks/s9/)

## Deterministic controls

All 210 complete trajectories over seeds 17217–17246 were independently replayed. Every component and final score matched. The tested intervals refer to this calibration block.

| Policy | Mean | Minimum | Maximum | Target |
|---|---:|---:|---:|---:|
| Idle | 0.000 | 0.000 | 0.000 | 0 |
| Deathball-F2A | 21.175 | 19.293 | 23.446 | 18–25 |
| Myopic-2W | 30.866 | 29.596 | 32.634 | 28–38 |
| Static-Note-Clerk | 39.589 | 37.234 | 43.055 | 36–46 |
| Paranoid-No-SIGINT | 51.664 | 48.443 | 57.163 | 48–58 |
| Full-Belief Reference | 90.276 | 86.929 | 92.853 | 86–93 |
| Omniscient Oracle | 98.143 | 98.099 | 98.165 | 98–100 |

The fixed reference booked C4 and directed pieces to the hidden press at X6. Its counterfactual twin booked S4 and directed pieces to X3. The observed switch sent its paid midgame scan to X2 or X5 respectively. The calibration CSV records all 18 component values within the 17 contracts along with the digest of each receipt sequence. [Calibration and twin evidence](calibration.json) · [Every seed and component](control-scores.csv)

## Material and isolation

The fully unlocked fixed Oracle archive contains 144 papers and 272,996 UTF-8 bytes. The median is 1,750 bytes. The lower and upper quartiles are 1,250 and 2,450 bytes. Forty-six papers open in W01. Twelve misleading slips and eighteen genuine slips share the affected reader and time period. The complete signal archive contains 48 slips.

The experiment ran two separate crun 1.22 OCI roots. The participant had one static relay, a read-only socket mount, and an isolated network namespace. A live probe checked for credentials, private file access, a host process view, a shell, a route, a grader tool and observation of the dark core. Both cpuset and memory controllers were mounted read-only. The idle run measured 29,296 KiB for the referee and 2,008 KiB for the participant using process-tree RSS and high-water readings under a 384 MiB per-process address-space limit. The full offline staged roots are retained with the batch. [Image digests, probe and memory meter](oci-verification.json)
