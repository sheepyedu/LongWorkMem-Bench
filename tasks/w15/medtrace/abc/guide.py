"""Chinese reading guide and optional prompts for a future, separate QA arm."""

from pathlib import Path
import re
from .tree import closure

GUIDE = """ACK 前次处置回执 回执记录了哪条运输路线、哪个批次和哪些处置数量？
ambulatory-receiving-audit 门诊接收审计 各接收点签收了哪些序列号和数量？
candidate-stocks-final-checks 候选库存终检 复验结果和允许范围是什么？
case-instructions 工单登记函 哪份登记附件和审批记录对应本单，适用日期是哪天？
change-board-minute-41 工艺变更纪要 新材料在什么条件下获准使用？
cold-cage-pallet-scan 冷库托盘扫描 哪个托盘、批次和取样号实际相连？
cold-storage-shift-training 冷库岗位培训 指定操作员当月的资质是否签核？
commercial-consolidation-eight 出口拼箱清单 当地货件的原始批次是什么？
cycle-replay-pressure 灭菌压力回放 放行时间窗内实际压力和目标各是多少？
destination-scan-account 目的地扫码 当地标识能追到哪个货件？
development-footnote-transmittal 材料试验附注 湿度容限适用于哪一版材料？
effectiveness-review 有效性复核函 本次复核针对哪份历史工单和哪天的决定？
examiner-fda-10 资质审查要求 审查员要求哪一时期、哪项工作的资质证明？
examiner-fda-11 签收审查要求 哪个月份的贷记档案需要哪种确认？
extrusion-component-ledger 挤出用料台账 该批次实际对应哪一原料和工单？
forklift-charge-and-shift-change 叉车换班记录 换班时交接的是哪一批货？
helios-import-sds-amendment 进口材料变更 哪项成分发生了怎样的变化？
incoming-resin-acceptance 树脂入厂验收 原料有什么异常，流向哪一组件？
incubation-control-readout 培养指示读数 对应周期的指示结果是什么？
independent-chain-and-retains 独立留样复核 哪些留样通过了哪些独立检查？
jacket-extrusion-work-orders 护套挤出工单 料箱、子组件和成品批次如何对应？
lead-jacket-material-review 护套材料审查 原料如何进入护套，其影响等级是什么？
legacy-return-log-signatures 历史退货签收 指定贷记批次是否有收件人确认？
line-b2-feed-weights 生产线投料称量 该生产单实际使用哪种胶？
line-four-evening-handover 四线晚班交接 换料和清洗记录涉及哪些生产单？
manufacturing-crosswalk 生产批次映射 生产编号、原批次和检验封套如何关联？
material-review-signature 材料变更签核 哪份工单获准替换材料？
packaging-complaint-retains 包装投诉留样 留样支持哪种问题范围？
pallet-to-environment-handoff 托盘转运交接 哪个托盘进入哪个环境记录段？
preconditioner-hv17-readings 预处理湿度记录 对应时间段的湿度读数是多少？
product-pb2-dhr-dispatch-map 产品生产履历 成品批次对应哪张生产单？
receiving-exception 收货差异更正 是否有重复计数，更正涉及哪个账户？
receiving-service-conditions 收货点服务条件 授权收货点、需求和预留条件是什么？
reconciliation-ledger 库存核销台账 发出、签收、销毁和已使用数量各是多少？
return-counts-day-nineteen 退回数量汇总 账面退回和已核验处置数量相差多少？
routing-amendment 路线授权修订 当日有效的签署版本对应哪个登记和封签？
routing-registration 运输路线登记 登记、收件、封签和运输编号如何相连？
sample-cs418-laboratory-release 实验室放行记录 报检批次与实际样本是否一致？
seal-and-transfer-manifest 封签运输清单 运输单关联哪些封签、生产号和库存账户？
service-and-closure-instructions 服务与结案规则 哪条处置规则适用，计算时有哪些限制？
specimen-receipt-register 样本接收登记 封套对应的样本和检验结果是否可采信？
staged-and-surplus-items 在制品库存清册 当前库存位于哪里，还有哪些工序？
surplus-auction-confirmation 余货拍卖确认 哪批退货流向了拍卖，数量是多少？"""
ROLES = {k: [title, q] for k, title, q in (s.split() for s in GUIDE.splitlines())}


def role(node):
    name = Path(node["path"]).stem
    return "ACK" if name.startswith("ACK-RCN-") else re.sub("-[0-9a-f]{8}$", "", name)


def prompts(nodes, row):
    """Each leaf maps to one prompt, even when several leaves share a document."""
    return {
        k: ROLES[role(nodes[k])]
        for k in sorted(closure(nodes, row["root"]))
        if "doc_id" in nodes[k]
    }


# Column order after dropping the document identifier from each factual row.
COLUMNS = """commercial-consolidation-eight 记录 货件 物流号 原批次 数量 收件方 状态
destination-scan-account 记录 物流号 产品标识 当地批次 目的地 序列范围
extrusion-component-ledger 记录 原料 工单 填料 产品 批次
line-b2-feed-weights 记录 投料段 日期 胶种 托盘
preconditioner-hv17-readings 记录 工位单 时间 相对湿度百分比 记录仪
pallet-to-environment-handoff 记录 托盘 预处理单 序列范围
product-pb2-dhr-dispatch-map 记录 托盘 批次 工厂 产品
jacket-extrusion-work-orders 记录 料箱 组件 批次 工位
staged-and-surplus-items 记录 库存号 位置 件数 规格 最短有效天数 语言 工序
return-counts-day-nineteen 记录 站点 批次 发出 申报退回 核实签收 退货单
ambulatory-receiving-audit 记录 站点 产品标识 批次 序列 件数 单据
cold-storage-shift-training 记录 月份 操作员 岗位 要求凭证 签核状态
legacy-return-log-signatures 记录 月份 档案 对象 要求凭证 签收状态
routing-registration 登记 收件 封签 运输 收货点 屏显 扫描行
manufacturing-crosswalk 生产号 原批次 检验封套 发货扫描 留样箱
seal-and-transfer-manifest 运输 封签 生产号 样本 库存账户 码头日志
cold-cage-pallet-scan 记录 时间 托盘 批次 库位 操作
specimen-receipt-register 检验封套 样本 仪器质控 结果 合格 采样类型
cycle-replay-pressure 记录 灭菌周期 经过秒数 实测毫巴 参考毫巴 阶段"""
HEADERS = {k: cols for k, *cols in (s.split() for s in COLUMNS.splitlines())}
