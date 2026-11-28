# C2 轨迹

| Claude Code + DeepSeek 4.1 Flash | 记录 |
|---|---|
| [八班账本割接](deepseek-v4.1-flash/cutover-17217-A/) | DeepSeek 冻结分 85.60，分离 stdout 后同轨迹 100/100。17,559,962 token，八个业务轮次、一次同会话技术续接。[业务与预算审计](../../docs/results/c2-cutover/) |
| [八班联保排班](deepseek-v4.1-flash/duty-17217-A/) | DeepSeek 98.036973/100；208 次模型请求、2 次压缩、2,804 项离线可复评。[得失与成本](../../docs/results/c2-duty/) |
| [八班分支合单](deepseek-v4.1-flash/lineage-17217-A/) | DeepSeek 99.33/100；一次压缩、九份实际投递、449/450 项通过。[分数与验收歧义](../../docs/results/c2-lineage/) |
| [双卷收件正式场](deepseek-v4.1-flash/spool-17217-A/) | DeepSeek 4.1 Flash，五轮 100/100；含半包、两份实际投递和冷备。[实测与额外故障诊断](../../docs/results/c2-spool/) |
| [五班清算正式场](deepseek-v4.1-flash/amendment-17217-A/) | DeepSeek 4.1 Flash，91/100；含 5 轮对话、实际签收、备份、可复评分包。[实测与末轮失分诊断](../../docs/results/c2-amendment/) |
| [在途签收归属版正式场](deepseek-v4.1-flash/routing-17217-A/) | DeepSeek 4.1 Flash，99.878125/100。十轮、配对归属反转与冷恢复。[审计与成本](../../docs/results/c2-routing/) |
| [双产品遗留版正式场](deepseek-v4.1-flash/inherited-17217-A/) | DeepSeek 4.1 Flash，十轮 100/100。含模型可见对话、工具往返、冻结工位、客户签收与 [评分分析](../../docs/results/c2-inherited-desk/)。 |
| [客户迁移版第二场](deepseek-v4.1-flash/cohorts-17217-A-repeat-2/) | 与原场相同的 atoms-1，DeepSeek 94.70/100。[两场逐轮比较](../../docs/results/c2-cohorts-repeat-20261129/) |
| [客户迁移版正式场](deepseek-v4.1-flash/cohorts-17217-A/) | 93.60/100；十轮、697 个细项、真实签收、公开轨迹与可复评分包。 |
| [十轮进阶版正式场](deepseek-v4.1-flash/evolution-17217-A/) | 367 个请求、403 次工具交互、十个冻结工位及四端真实签收。使用 tasks.c2.evolution.grade 复评。 |
| [修正接口后的正式场](deepseek-v4.1-flash/official/) | 八轮题面、模型可见回答和工具往返、逐请求用量、评分与冻结业务交付 |
| [保留的环境诊断场](deepseek-v4.1-flash/diagnostic/) | 含回执工具参数不一致及原始错误 |

GitHub 版省略供应商推理正文、宿主路径和账户遥测。实验机另存完整原始请求与响应、CLI 转录和工具日志。每场先校验 SHA256SUMS，再复制目录到临时位置解包 artifacts.tar.gz，即可使用 C2 评分器离线复核。复评运行环境见[题目说明](../../tasks/c2/)。
