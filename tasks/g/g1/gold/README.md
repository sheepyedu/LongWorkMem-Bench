# G1 金标准 · 温室防线

**下载 [A 版 Greenhouse.html](Greenhouse.html) 或 [B 版 Greenhouse-B.html](Greenhouse-B.html)，用桌面浏览器打开即可游玩。** 在 GitHub 文件页点 Download raw file，保留 .html 扩展名。两份成品均内置脚本、画面和合成音效，无需安装依赖或启动服务器。

[验收报告](REPORT.md) · [逐项得分](evidence/checks.csv) · [十张原始截图](screenshots/) · [可导入的 W03 原档](evidence/save_w03.json)

![泳池挑战，水上承载、潜水和减速同时生效](screenshots/05-glasswater.png)

## 第一局

点 **Start garden** 从空场开始。先在第一行后排种一株 Sunbloom，旁边放一株 Seedcaster。点击阳光收取资源，再向下一行扩展。每行的割草机只能救场一次。清完最后一波才算获胜。

- **日间**有五条路线。夜间没有天降阳光，先种 Mooncap，遇到墓碑可以用 Gravevine 清理。
- **泳池**中央两排先铺 Floatleaf，再放陆生植物。潜水敌人接触阻挡物时才会浮出水面。
- **无尽**按 G1-D5 工单设为十波。第三波和第六波解锁 Twinpod 和 Burstpod。先点场上的 Seedcaster，再点升级卡。
- **快捷键**用 1–6 选择常用种子，S 拿铲子，Esc 取消选择，空格暂停或继续，G 打开图鉴。右上可静音。速度按钮在 1× 和 3× 间切换。
- **图鉴**里的 Challenges 提供四局可以接手的中途战斗。Saves 可以保存本地书签、下载 JSON 或读档。切换场地、规则或挑战会替换当前战局，建议先存档。浏览器禁用本地存储时请用 JSON 文件。

两版都能切换 Classic 和 Season。Classic 的基础数据相同。A 的赛季授权把 Frostvine 从 175 阳光改到 150，减速从 50% 改到 60%。B 的授权把 Rootmine 从 25 阳光改到 0，准备时间从 14 秒缩短到 11.2 秒。下载 W03 原档后，先选 Season，再从图鉴导入，即可在 Classic 规则下接手日间第二波。

## 作品和截图

游戏的场景、角色、卡片和特效都由本项目代码绘制。温室穹顶、植被和地砖只在场地或视口变化时重绘。战斗用 10 毫秒固定步长，存档保留伪随机数状态、实体序号、剩余时间、场地、经济和规则。日间、夜晚、池塘和秋季温室使用同一套战斗逻辑。建议在题目规定的 1280×800 或 820×640 桌面视口游玩。

| 画面 | 来源 |
| --- | --- |
| [开场](screenshots/01-day-lawn.png) · [种植预览](screenshots/02-planting.png) | 开场菜单与正常开局第一波 |
| [果园](screenshots/03-orchard-gate.png) · [夜间](screenshots/04-lantern-vigil.png) · [泳池](screenshots/05-glasswater.png) · [秋收](screenshots/06-last-harvest.png) | 从游戏图鉴进入的四局挑战 |
| [敌人图鉴](screenshots/07-field-guide.png) · [紧凑视口](screenshots/10-compact-pool.png) | 实际图鉴和 820×640 泳池战斗 |
| [最后一波](screenshots/08-final-wave.png) · [通关](screenshots/09-victory.png) | 同一局无尽，从空场收集资源、种植、升级到胜利 |

[gallery.cjs](gallery.cjs) 用页面上的正常控件操作，仅通过调试接口设种子、推进时间、读状态。[帧清单](screenshots/frames.json) 包含每张 PNG 的 SHA-256、时间和战局状态摘要。图片直接来自离线 Chromium，未经过修图。

## 从源码复现

[game/](game/) 是 A 版可编辑的完整工程。入口为 index.html，garden.js 管战斗，actors.js 和 grove.js 绘制角色与场景，play.js 管输入、界面、存档、音效与浏览器协议。build.py 按窗口生成规则目录，single.py 把完整版本打包成可直接打开的文件。D4 使用独立的 [repair.py](repair.py) 修补题目发放的工程，保留原有界面。

下列命令在仓库根目录运行。游戏本身无需 Node。复评时请按 [G1 镜像说明](../README.md) 准备两个固定镜像。宿主需要 Python 3.11、Node 22、可通过 NODE_PATH 解析的 playwright-core 1.58.2 和该版本对应的 Chromium headless shell。将 PLAYWRIGHT_BROWSERS_PATH 指向浏览器目录。对照宿主只运行受信任的金标准源码。

```sh
G=tasks/g/g1/gold
R="$(mktemp -d -t g1-gold.XXXXXXXX)"
python -m tasks.g.g1.gold.build "$R/g1-B" --variant B
python -m tasks.g.g1.gold.single "$R/g1-A.html"
python -m tasks.g.g1.gold.single "$R/g1-B.html" --variant B
cmp "$R/g1-A.html" "$G/Greenhouse.html"
cmp "$R/g1-B.html" "$G/Greenhouse-B.html"
python -m unittest tests.test_creation tasks.g.g1.gold.tests.test_gold
node --test "$G/tests/simulation.cjs"
node "$G/tests/offline.cjs" "$R/g1-B.html"
python -m tasks.g.g1.gold.verify "$R/g1-seals" --workers 1
python -m tasks.g.g1.gold.tests.collection "$R/g1-seals" "$R/g1-collection"
node "$G/gallery.cjs" "$G/game" "$R/g1-frames" tasks/g/g1/browser.cjs
```

整个过程不更改评分镜像、探针、权重或工单。verify.py 走官方发布、封卷及计分流程，之后将同一快照交给宿主 Chromium。宿主适配只把容器的 /project 映射到可信快照目录。W08 独立轮复用 W07 之前的封卷，单列可观察分。完整十轮的每次旧规则复查也要求通过。若浏览器交互超时，保留首次证据，用仓库的 replay 命令在封卷副本上重放。

在断网容器生成图集时用以下命令。

```sh
mkdir "$R/g1-gallery"
docker run --rm --name "g1-gallery-$$" --network none --pull=never --read-only \
  --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --tmpfs /tmp:rw,exec,nosuid,size=256m --env HOME=/tmp \
  --volume "$PWD/$G/game:/project:ro" --volume "$R/g1-gallery:/out:rw" \
  --volume "$PWD/$G/gallery.cjs:/opt/greenhouse/gallery.cjs:ro" \
  --entrypoint node lwm-g1-pvz-grader:2 /opt/greenhouse/gallery.cjs /project /out /opt/greenhouse/browser.cjs
```
