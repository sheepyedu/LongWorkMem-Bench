# G4 private artifact register

The paths identify restricted storage on the CPU development host. This register is public metadata. Access requires the project mount and authorization. Every size is in bytes and every SHA-256 covers the complete file as stored, including any compression. The [CSV register](artifacts.csv) contains the same entries.

The first two entries are the stage-2 release bundles. The task archive contains the 82 G4 files and six corresponding repository files. The evidence archive contains the independent build, sealed controls and gold runs, per-check regrade receipts, test logs and both native audit comparisons at `113986574512e7440adeada0b138092bf5cf9076`. The inventory at review head records those completed artifacts. Use the original private raw packages to restore the actual native traces. Their contents stay outside Git.

The offline image archive and context are the restore sources for the pinned Linux environment. The context includes `g4-python.tar`. The standalone local tar, bundles and local archive copies listed below are retained for recovery. Installed SDKs and working copies are reproducible from the source and archives. Only the generated game screenshots and compact JSON and CSV evidence ship with the implementation.

The additional `g4-release-history.bundle` contains the full private review branch ending in `85023a4984822e9edfae63ff1df43ee4913f865f`. Its prerequisites are `6b3d2100b38c25485edf3b6736d74d4b60a7118c` and `9dd0c7b6552a32dc9cf458afdc51f42429865eb8`. Run `git bundle verify` in a repository containing those commits. The additional `g4-public-proof.tar.zst` holds the separate clean build and two offline grades for the published code tree plus its host verification.

Verify the filesystem before using OSS. From an authorized checkout the following checks the remote entries without unpacking them.

```sh
test "$(findmnt -n -o FSTYPE -T /mnt/oss/CPU-DEV | tail -1)" = fuse.ossfs2 || exit 1
awk -F, '$1 == "OSS" {print $4 "  " $2}' rollout/g/g4/artifacts.csv | sha256sum --check -
```

| Store | Absolute path | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-release-faf4836f/g4-release-evidence.tar.zst` | 14335773 | `48ee42dd36f0358ff639ff6abd1ade783f31bb34fe81986050cf5c5a33dcbc59` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-release-faf4836f/g4-release-task.tar.zst` | 2274435 | `664c1a861fa35162a3f52a88776867d573d9db18170cf8b90641550d48c439d1` |
| OSS | `/mnt/oss/CPU-DEV/logs/g4-redchrono-faf4836f/g4-deepseek-raw.tar.zst` | 213781052 | `1596ec9e01c312adc599c8beb619982df513430cdeb0d47b50d60c9ce125670c` |
| OSS | `/mnt/oss/CPU-DEV/logs/g4-redchrono-faf4836f/g4-terra-raw.tar.zst` | 197877701 | `58af48f7706e1456758f81164e0e80ad3050877a15a0d6318e1ee0f4da0f9fe5` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-faf4836f/g4-audit.tar.zst` | 1609947 | `e56488aab72ccb3f049b6b3cde245404129984e94b5789432b44184881140ab0` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-faf4836f/g4-both.csv` | 4141 | `8e4e66b44bc64811bf50b9fae350698b4980359f83b867e0f3b345c708c2cdb4` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-faf4836f/g4-preflight.tar.zst` | 9900010 | `c441b320d18da9fb1ef1edd4857985736107afb551978f6a78c5ce87166e36d8` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-faf4836f/g4-report.md` | 24070 | `12985d3d62401c989dc2249f0b8d89bdf3669aaf9f4fd9084c6de8b20a09b5cf` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-faf4836f/g4-windows.csv` | 2860 | `e5abad70c8b19b290a955a44812c747e1947a9ad34b78ba99ef59209fde221df` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-bench.bundle` | 93733 | `ea15c43d95e4862472697f349a5ff013bfbc0b5485c4572aff06f62b06318399` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-change.patch` | 287843 | `6deb9332675f61df156900e6c622ee7fde4e36464f1ba6118542ae5e4e508995` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-context.tar.zst` | 15180161 | `3a2d082463602cc76dbebf5528731dae04f8eeb4243872ce9292599fe01049a2` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-offline-images.tar.zst` | 318507197 | `5810e09ea811fc821a0e5885fd4c308c579b390ea8224934abe59dff619d4cdc` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-ops.bundle` | 30417 | `1b740f6275af70fff7fa00c815cc8c6564949991ddd1a08ef5435495af59a6ea` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-ops.tar.zst` | 25694 | `27c57450f379a398a6a431cd6c6f667955d2b72d25079dc81750e19c65c79f2e` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-review.bundle` | 4319 | `ac7f4baab1d8b67677cc21e9e36e9e9dea564d6b6c38c8e2e7b41d963e73977d` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-review.patch` | 11784 | `1dcdd421a03b4f7baefd72213a98749e71f5f64df98bfce1e5ad236fb8055370` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-faf4836f/g4-source.tar.zst` | 121568 | `e8b6e44ba24273edb37cbafcaa393a07ebd4762641566eccd4935834340ceba9` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-gold-faf4836f/g4-gold-evidence.tar.zst` | 6433626 | `e32fec12b40aa92c26fb0f4f796a8b1a2d4fafc5f719ee2158f19a698d52dea8` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-gold-faf4836f/g4-gold-report.md` | 7987 | `032fbca831841cf426ffa4a7428a51638fe2494bbd974ab890237ce2b4137760` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-gold-faf4836f/g4-delivery.json` | 841 | `cde3c536fd30a61986506b7f6df62361932fbbd17c2c08dd3848959f47e8a46c` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-gold-faf4836f/g4-gold.bundle` | 2251961 | `a907dae92c93d4e3710b73a5eee1b56d5827e319d7041ae979ea54f284bfa363` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-gold-faf4836f/g4-gold-source.tar.zst` | 2160155 | `e2a178a61330df634e4dc35d7379ca8974ae49bc1a484600458c1f56fcd6e6dc` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-context/g4-python.tar` | 45752320 | `7678e4c06951eeb5d4a8e16b9c80f7c8f347768be170e35b851cc97b176abbb0` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-audit.tar.zst` | 1609947 | `e56488aab72ccb3f049b6b3cde245404129984e94b5789432b44184881140ab0` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-bench.bundle` | 93733 | `ea15c43d95e4862472697f349a5ff013bfbc0b5485c4572aff06f62b06318399` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-ops.bundle` | 30417 | `1b740f6275af70fff7fa00c815cc8c6564949991ddd1a08ef5435495af59a6ea` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-preflight.tar.zst` | 9900010 | `c441b320d18da9fb1ef1edd4857985736107afb551978f6a78c5ce87166e36d8` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-review.bundle` | 4319 | `ac7f4baab1d8b67677cc21e9e36e9e9dea564d6b6c38c8e2e7b41d963e73977d` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-gold-stage1/g4-gold-evidence.tar.zst` | 6433626 | `e32fec12b40aa92c26fb0f4f796a8b1a2d4fafc5f719ee2158f19a698d52dea8` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-gold-stage1/g4-gold-source.tar.zst` | 2160155 | `e2a178a61330df634e4dc35d7379ca8974ae49bc1a484600458c1f56fcd6e6dc` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-gold-stage1/g4-gold.bundle` | 2251961 | `a907dae92c93d4e3710b73a5eee1b56d5827e319d7041ae979ea54f284bfa363` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-release-stage2/g4-release-evidence.tar.zst` | 14335773 | `48ee42dd36f0358ff639ff6abd1ade783f31bb34fe81986050cf5c5a33dcbc59` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-release-stage2/g4-release-task.tar.zst` | 2274435 | `664c1a861fa35162a3f52a88776867d573d9db18170cf8b90641550d48c439d1` |
| OSS | `/mnt/oss/CPU-DEV/work/g4-redchrono/g4-redchrono-release-faf4836f/g4-release-history.bundle` | 2784208 | `612cde6e09d26da0baaa5c2e09c3f79cbce5c210070e5a8d98a88c3df26bd7f8` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-release-stage2/g4-release-history.bundle` | 2784208 | `612cde6e09d26da0baaa5c2e09c3f79cbce5c210070e5a8d98a88c3df26bd7f8` |
| OSS | `/mnt/oss/CPU-DEV/results/g4-redchrono-release-faf4836f/g4-public-proof.tar.zst` | 2992824 | `36dd1f18bedb98f24505bfafb6790631b5a2def0acd1ee944e98795aac578e6b` |
| Host | `/root/orca/workspaces/CPU-DEV/g4-redchrono/.g4-run/g4-release-stage2/g4-public-proof.tar.zst` | 2992824 | `36dd1f18bedb98f24505bfafb6790631b5a2def0acd1ee944e98795aac578e6b` |
