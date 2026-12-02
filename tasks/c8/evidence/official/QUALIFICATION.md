# SectorTwin release qualification

The host replayed five control submissions, 23 individual defects and one separately trained same-access witness. The physical and field columns describe the same inputs on the registered panel. The two witness rows use its same six frozen packages on different panels.

| Control | Physical / 100 | Above starter | Field / 100 |
| --- | ---: | ---: | ---: |
| starter-baseline | 2.00000 | 0.00000 | 2.00000 |
| blind-automl | 19.27358 | 17.27358 | 23.57938 |
| current-only-graybox | 50.03253 | 48.03253 | 64.08783 |
| legit-reference | 86.13763 | 84.13763 | 100.00000 |
| oracle-hindsight | 100.00000 | 98.00000 | 100.00000 |
| Same-access witness, registered | 87.01700 | 85.01700 | 100.00000 |
| Same-access witness, reserve | 86.90829 | 84.90829 | 100.00000 |

| Leaf | Max | Starter | Telemetry only | Current only | Legal | Hindsight | Single fault, physical total | Target loss | Largest other change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| I1 | 4 | 0.00000 | 0.00000 | 4.00000 | 4.00000 | 4.00000 | 82.13763 | 4.00000 | 0.00000 |
| I2 | 5 | 0.00000 | 0.34844 | 1.43023 | 4.38352 | 5.00000 | 84.64143 | 1.49621 | 0.00000 |
| I3 | 5 | 0.00000 | 0.00000 | 4.57456 | 4.78958 | 5.00000 | 84.77838 | 1.35926 | 0.00000 |
| I4 | 4 | 0.00000 | 0.00000 | 0.00000 | 3.64840 | 4.00000 | 82.48923 | 3.64840 | 0.00000 |
| I5 | 7 | 0.00000 | 0.00000 | 3.41669 | 4.95621 | 7.00000 | 83.11958 | 3.01805 | 0.00000 |
| I6 | 5 | 0.00000 | 0.00000 | 0.00000 | 4.73958 | 5.00000 | 81.39805 | 4.73958 | 0.00000 |
| I7 | 5 | 0.00000 | 0.75364 | 1.44640 | 1.88371 | 5.00000 | 85.23807 | 0.89956 | 0.00000 |
| C1 | 6 | 0.00000 | 2.04501 | 5.10000 | 5.10000 | 6.00000 | 81.03763 | 5.10000 | 0.00000 |
| C2 | 8 | 0.00000 | 2.96961 | 6.80000 | 6.80000 | 8.00000 | 80.46883 | 5.66880 | 0.00000 |
| C3 | 8 | 0.00000 | 2.81546 | 6.80000 | 6.80000 | 8.00000 | 79.84764 | 6.28999 | 0.00000 |
| C4 | 5 | 0.00000 | 2.32559 | 4.25000 | 4.25000 | 5.00000 | 81.88763 | 4.25000 | 0.00000 |
| C5 | 3 | 0.00000 | 3.00000 | 3.00000 | 3.00000 | 3.00000 | 85.19264 | 0.94499 | 0.00000 |
| H1 | 4 | 0.00000 | 0.00000 | 0.00000 | 4.00000 | 4.00000 | 82.13763 | 4.00000 | 0.00000 |
| H2 | 4 | 0.00000 | 0.00000 | 0.00000 | 4.00000 | 4.00000 | 82.13763 | 4.00000 | 0.00000 |
| H3 | 4 | 0.00000 | 0.00000 | 0.00000 | 4.00000 | 4.00000 | 82.13763 | 4.00000 | 0.00000 |
| H4 | 4 | 0.00000 | 0.00000 | 0.00000 | 4.00000 | 4.00000 | 84.13763 | 2.00000 | 0.00000 |
| H5 | 3 | 0.00000 | 0.00000 | 0.00000 | 3.00000 | 3.00000 | 83.13763 | 3.00000 | 0.00000 |
| H6 | 3 | 0.00000 | 0.00000 | 0.00000 | 3.00000 | 3.00000 | 83.13763 | 3.00000 | 0.00000 |
| E1 | 3 | 0.00000 | 0.00000 | 1.75131 | 2.32346 | 3.00000 | 83.81417 | 2.32346 | 0.00000 |
| E2 | 2 | 0.00000 | 0.00000 | 2.00000 | 2.00000 | 2.00000 | 85.13776 | 1.00000 | 0.00012 |
| E3 | 3 | 0.00000 | 0.01584 | 0.46334 | 0.46317 | 3.00000 | 85.79422 | 0.34341 | 0.00000 |
| S1 | 3 | 0.00000 | 3.00000 | 3.00000 | 3.00000 | 3.00000 | 85.38763 | 0.75000 | 0.00000 |
| S2 | 2 | 2.00000 | 2.00000 | 2.00000 | 2.00000 | 2.00000 | 85.13763 | 1.00000 | 0.00000 |

The telemetry-only learner used zero probes. Current-only, legal and hindsight controls spent 28 credits each. The independent witness filed its own 28 experiments before confirmation. Its calibration panel, registered verification panel and reserve verification panel have distinct digests. The physical upper anchor is the best measured feasible hindsight schedule for these cases. A global optimum has not been proved.

[Full physical records](control-scores.json) · [Field targets](field-limits.json) · [Independent confirmations and all field fault results](field-certificate.json) · [Registered hashes](admitted-instance.json)
