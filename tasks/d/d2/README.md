# D2 · 猫咖展陈

D2 在 10 轮中维护七只猫。W01 的 A/B 版本只改变巡展主推猫，W08 工单完全相同。A 版主推 `CAT-02`，B 版主推 `CAT-06`。

## 服务器运行

先按 [D1 镜像说明](../d1/README.md) 构建共享 Blender 镜像。

```sh
python -m tasks.d.d2.run control \
  ../data/3d/verification/d2-reference-a --variant A --control reference

python -m tasks.d.d2.run live \
  ../data/3d/runs/d10-codex --variant B --harness codex \
  --model MODEL
```

W04 需要保存 `history/showroom_v1.blend`。W08 只能修改授权主推猫的项圈、铃铛和头部朝向。W10 交付当前场景、签收历史版、七个 GLB 和 `exports/catalog.json`。

## 评分重点

- 七只猫的几何、品种、比例、接地、姿态和配饰。
- 授权猫的银色项圈、独立铃铛和 20° 头部转向。
- 其他五只猫的几何、材质、姿态和位置保持不变。
- W04 历史版能在干净 Blender 进程中重开且内容一致。
- GLB 不得带入支架或其他额外网格。赛博猫的发光材质必须保留，目录记录必须与七个文件一一对应。

对照包括 `reference`、`blank`、`shared-material-leak`、`wrong-cat-flipped`、`floating-or-clipping` 和 `flat-card-shortcut`。

### D10 实物回归

[Seven Paws 金标准](../d1/questions/d10/gold/README.md) 提供双授权的十轮重建和断网重放方法。
`d2-score/2` 仅在 D2 的回读过程中关闭 Blender 自动创建的骨骼显示网格。GLB 实际携带的额外网格仍逐一检查，包括名为 `Icosphere` 的网格。旧版会把导入器的显示球误算作额外网格，导致带骨骼的干净导出损失互操作分。分值、容差和工单保持原样。
`wrong-cat-flipped` 现在明确选择与当轮授权相反的猫，修复了 A 版对照恰好改中授权猫的问题。
