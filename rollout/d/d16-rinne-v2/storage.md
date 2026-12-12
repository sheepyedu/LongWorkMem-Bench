# D16 · 离线制品登记

[返回报告](README.md) · [机器可读登记](storage.json)

下表覆盖此次复核使用的 32 个历史归档与本次新增的 5 个归档，共 2,255,672,159 字节。均已从 CPU-DEV 的 OSS 挂载回读并校验 SHA-256。路径仅供获授权的维护人员定位。原图及裁切、原生会话、模型工作区、推理载荷和离线运行时均未随本次公开分支上传。

* `logs/d16-rinne-333c51b8` 保存四条原始运行包。各包内含原生记录、工作区封存和原始回执。`results/d16-rinne-333c51b8` 保存冻结及前期复评资料。
* `results/d16-gold-333c51b8` 保存金标准初次签收版及过程快照。`results/d16-release-333c51b8` 保存新版实测对照、金标准重建与复核证据。新建的 zstd 包均经过解压一致性检查。
* 新版公开实现增量包需要主线基线 `9dd0c7b6552a32dc9cf458afdc51f42429865eb8`，私有成品增量包需要私有仓库基线 `0fbfbecc601027861d5c10c602acc7939f57fc95`。旧版增量包按之前的冻结点和恢复说明使用。运行时在本地 POSIX 文件系统解包，事先核对挂载类型和文件摘要。
* [私有仓库](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/tree/5f353c3e6635cfc2d2fb0524fec8cbbd29df7cee/tasks/d/d8/gold)保存可直接打开的作品。重建版和原签收版的最大单文件均小于 4 MB。大文件只在私有存储留存。

| OSS 绝对路径 | 字节 | SHA-256 |
|---|---:|---|
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-acceptance.tar.gz` | 639974653 | `1e353da89fe0556a4399566ff6a3e9dc6f943bf95bf8f10ec64935e0e8b0fa71` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-development.tar.zst` | 65925548 | `8217951d930879535eb7a8c2edf5aa321cdacbd2b3e50886969cdee497b06e28` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-final-controls.tar.zst` | 34425685 | `bb91dd0e25ea0f1ba9f7031853c6fb8cef170fa2be55b8ab26968587a99ca72b` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-freeze.bundle` | 49601 | `0fbec88aed9229ce691363e6bacd09a7c07fdb1dc4b475d154482c95aa739a11` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-image.txt` | 72 | `b06bb15d8f2edfa9369d055ffa80656264372252eaed0cf842abff5603e7eb3d` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-resume.md` | 1448 | `cf02e349007d15aed1871c87607add0e9f4029b8c306b4fecc636732a899152e` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-rev3.bundle` | 6894 | `e66f369f0f00ed8d8311364485ea49555d1b447b4d49ef412eab62412b101655` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-rev4.bundle` | 9738 | `89f194ade44bdf5f8ebe803865d5e63957e6d56852fc2f0bb904453de3a87baa` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-rev5.bundle` | 11881 | `0430439469a907804d3e18e0c91be3d6d18ee256d144f0bddce4c4f7dc0f7876` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-review.bundle` | 4236 | `aabd7a3c333d2605546ebea273da1f247dff48766775b834b0dca14d6095c5df` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-reviewed-controls.tar.zst` | 60697451 | `9ff8ec6e56263db22ce3c6fae955738a24d46979c6f3a7ee69057ca41917a354` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-rootfs.sha256` | 68 | `7218c5785b3b96bacd3a96fbb8b90e8987228baa5085062c63a068b268b5d887` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-rootfs.tar.gz` | 646339596 | `7c0f8370ceda6c5befde46679e05a3520f804074730a413040fa4dbea8647552` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-rinne-333c51b8/d16-source.tar.gz` | 139677684 | `0086cf7e23a2ac58cd3eeb96cf21d350143bc86d41b848d8fb71506837c54558` |
| `/mnt/oss/CPU-DEV/logs/d16-rinne-333c51b8/d16-flash-w06.tar.zst` | 29275693 | `3727067119c6c0fe17f7578921d3f0b45d9b361a466c92cd107bfa124252dc18` |
| `/mnt/oss/CPU-DEV/logs/d16-rinne-333c51b8/d16-flash.tar.zst` | 166606848 | `81b85f50efb5f3c3e9b71438a86ce15799ea54b986d4da1a33cc29f2164d0986` |
| `/mnt/oss/CPU-DEV/logs/d16-rinne-333c51b8/d16-terra-w06.tar.zst` | 16642163 | `0a8c5a0db3df80ec1de1225a20c200ae5a1f08921f4315a7c00c8b812aebe954` |
| `/mnt/oss/CPU-DEV/logs/d16-rinne-333c51b8/d16-terra.tar.zst` | 46775070 | `34da2b015da54571fc26b6dec4bc76fbb740ea9c002958f3d9edc3ecf6cfb5b8` |
| `/mnt/oss/CPU-DEV/results/d16-rinne-333c51b8/d16-report.md` | 29018 | `acd6387014aabd6aba5dc7d5603a5bbdbadcabe28e6a9d73c50cadc7a5a908d0` |
| `/mnt/oss/CPU-DEV/results/d16-rinne-333c51b8/d16-final.json` | 2488 | `9145cf931ad8bce373cba18cb03066236cdce7ad6c1e0611f6fc8daa5c2c840b` |
| `/mnt/oss/CPU-DEV/results/d16-rinne-333c51b8/d16-scorecard.csv` | 1318 | `94863b716c68eb34049324da3e3a42337f8339c3fcd297f36f1301e4e83b051e` |
| `/mnt/oss/CPU-DEV/results/d16-rinne-333c51b8/d16-scorecard.json` | 48276 | `bdcda99b0af56d6076c87faa49538ad1564e80bb187704c0b7270345a4c238f8` |
| `/mnt/oss/CPU-DEV/results/d16-rinne-333c51b8/d16-audit.tar.zst` | 14697331 | `12ff0407c7689faa49bb381268b3680bbdcdd1ab7421f3ecf24f43892a12ec97` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-GLB-final.json` | 1413 | `7752da960e0b7c67ab6408012d7aea036cb466ed896e658b232ca2df9a346881` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-commit.txt` | 41 | `de718bfb1ae9887fb61f18e7a29b82c118e631a714378cc8993d36f594cc1d92` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-gold.bundle` | 27385057 | `dacb125474fb3990743801b064a1423dd8468791cbbd7f347f6f113144884950` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-gold.tar.zst` | 27353637 | `2018829d59c7f84fe43c0c558334c69f108b497c4d87dad4bb27f135b7e9f0de` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-manifest.json` | 5492 | `fe0f8211aef5c8790f07598a8283150d0180e40b9f962ec6dd65d70eea85b934` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-regression-final.log` | 183 | `2a20eafb5148032b52f1dd83d39536bf508c99ad432b9a63e6c011b2e2a12455` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-restore.txt` | 1162 | `0abd743e736f90e2d9c5cc828bcf473f316f42f1d8d140df243575be813b4840` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-seals.tar.zst` | 213176701 | `f6e313c7e8431369b44e4079d4891436527591981f9c19d57153bcba0274cf0f` |
| `/mnt/oss/CPU-DEV/results/d16-gold-333c51b8/d16-verify.json` | 1055 | `8ab7df6814c9d2ca215c3d070a945b218ff3703ce1e8f71494c3c37ca5f95b2f` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-release-333c51b8/d16-code.bundle` | 59682 | `9005650ea77c78dc9b8125c19e6d46a0f5ca3c7c23540fd8f717891a008531bf` |
| `/mnt/oss/CPU-DEV/results/d16-release-333c51b8/d16-controls-v6.tar.zst` | 35096427 | `43da6cd38ecc6bb416876fba6d09a15ca7aab90bf58148cb90297938243e0cc2` |
| `/mnt/oss/CPU-DEV/results/d16-release-333c51b8/d16-gold-v2.tar.zst` | 60947251 | `ff802b936ea529b3852522ee4ae863e11df6b46f7f730151af7786e985c860f5` |
| `/mnt/oss/CPU-DEV/work/d16-rinne/d16-release-333c51b8/d16-private-gold.bundle` | 30377567 | `2719832a7439bd43576916e165bc5eec0232b8f2cef74b1c44031836c71e4280` |
| `/mnt/oss/CPU-DEV/results/d16-release-333c51b8/d16-review-v6.tar.zst` | 63731 | `abe9230f0069dae899b63def69633b3b09399182dbe73ac44fb92344a0376303` |
