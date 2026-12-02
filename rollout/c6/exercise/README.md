# HarborStore 2.2 exercise archive

[Download the offline Linux x86-64 exercise](harborstore-2.2-linux-x86_64.tar.gz) and its [SHA-256 checksum](SHA256SUMS). The exercise includes ten English work orders, the starting code, vendored Cargo dependencies, public tests, the legacy reader and a local handover runner. The formal time allowance is six hours across all ten shifts.

With both downloaded files in the same directory, run the following commands.

```sh
sha256sum -c SHA256SUMS
tar -xzf harborstore-2.2-linux-x86_64.tar.gz
cd harborstore-2.2
sha256sum -c SHA256SUMS
python3 practice.py start ~/harbor-attempt
```

Continue with the README inside the archive. Each handover freezes the learner's current work and releases the next ticket. The incident and recovery orders use earlier frozen deliveries. Public material is `harborstore-en/2.2`. The formal judge uses `harbor-probes/3`, `harbor-freeze/3` and `harborstore-score/linux-1`. Formal inputs, judge keys and model traces remain on the grading host.

## Archive verification

On Linux x86-64 the extracted exercise passed all 658 payload checksums. Both release binaries compiled offline. The practice runner issued all ten canonical tickets in sequence, generated the S6 and S10 inputs from prior handovers and ran the public 20 MiB pressure exercise through 2,971 operations using the frozen reference appliance.

## Formal verifier controls

The server replayed frozen Linux deliveries with edition 3. The full reference earned 65/65 on functional and cross-release outcomes and 35/35 on the 300 MiB load after same-host recalibration. The unchanged starter earned 0/100. These are verifier controls. Historical participant scorecards retain their recorded editions.

| Frozen delivery | Complete | Required delivery removed |
|---|---:|---:|
| S3 billing | 3/3 | 0/3 |
| S7 migration | 10/10 | 5/10 |
| S9 policy withdrawal | 8/8 | 6/8 |

All eight daemon snapshots matched the digest observed inside the participant container after a directory replacement. Docker mount inspection confirmed a read-only checkout and an anonymous writable volume for both evaluation and performance scratch. A separate S2/S7/S4 control used isolated containers to verify both early transaction outcomes through the historical reader.

The archived Terra fresh S9 delivery earned 6/8 in this diagnostic replay. The earlier audit documents the missing cold catalog in that snapshot. [Historical evidence and original scorecards](../contract-review/)

| Host-only verification receipt | SHA-256 |
|---|---|
| Full reference | `8264d0650941b696490093d00b9d62d860b5019fea0d9e9f82b0c6e640be2bac` |
| Unchanged starter | `5cbb4f60d2eb1e66cee77d175e3377638edd1d35171786f6df76307caea23cfb` |
| Archived fresh S9 diagnostic | `f45599a650fcf3b56a3cfbc9b8b78504f1906f90a5735a8c7ab5a375028dcbe4` |
