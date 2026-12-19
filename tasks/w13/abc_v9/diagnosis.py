"""Post-hoc audit of B gaps. Named hypotheses are local and do not replace frozen B."""

import re
import sys
from pathlib import Path
from collections import Counter
from .worlds import V7, V8, OUT, read, write, require, context, sha, c
from .truncated import extra
from abc_v7.grade import pairs
from abc_v7.verify import signed_transfer


def quote(pieces, expression, side=""):
    for z in pieces:
        if side and z["source"] != side:
            continue
        m = re.search(expression, z["text"], re.I)
        if m:
            i = max(0, m.start() - 24)
            return dict(
                source=z["source"],
                position=z["position"],
                offset=i,
                text=z["text"][i : m.end() + 28],
            )


def inspect(p, r, t, miss, pieces, trial, run):
    name = p["point_id"][4:]
    keys = {k[2:] for k in miss}
    result = dict(
        group="unknown",
        reason="尚无能覆盖全部缺口的独立替代证明，也未构成可核验的单事实翻转。",
        proof=[],
    )

    def find(pattern, side=""):
        q = quote(pieces, pattern, side)
        if q:
            result["proof"].append(q)
        return bool(q)

    def setcase(g, why):
        result.update(group=g, reason=why)

    if "pair" in p:
        i, j = p["pair"]
        home = c.BOARDS[c.SEAT[i]]
        zone = c.ZONES[(c.AFTER if p["review_copy"] else c.BEFORE)[j]]
        if j == 0:
            require(
                find(
                    name + r" issue badge RR-\w+ \(" + c.PEOPLE[i] + "/" + home + r"\)",
                    "summary",
                )
                and find(home + "/none/", "summary")
                and find(home + " " + "/".join(c.PERMITS[c.SEAT[i]]), "summary")
                and find("signed Cape classification is now in force", "summary")
                and find("send every entitled copy and block every other", "summary"),
                "W04",
            )
            calc = c.decision(c.PERMITS[c.SEAT[i]], zone)
        else:
            require(
                find("companion PRESENT . use the rotation", "summary")
                and find(c.PEOPLE[i] + "→" + home, "summary"),
                "W09 board",
            )
            k = next(
                k
                for k in r["Bhits"]
                if ",review," in t[k]["anchor"] and t[k]["anchor"].split(",")[3] == home
            )
            _, _, _, _, ref, relief = t[k]["anchor"].split(",")
            receipt = next(
                t[x]["anchor"]
                for x in r["Bhits"]
                if "," + ref + ",7," in t[x]["anchor"]
            )
            prior = c.slip(i, j, False)
            tray = next(
                t[x]["anchor"]
                for x in r["Bhits"]
                if "," + prior + "," in t[x]["anchor"]
                and t[x]["anchor"].count(",") == 2
            )
            board = relief if receipt.endswith("present") else home
            permit = c.PERMITS[c.BOARDS.index(board)]
            require(
                find(board + " = " + "/".join(permit), "summary")
                and find(re.escape(receipt))
                and find(re.escape(tray))
                and find(re.escape(t[k]["anchor"])),
                "room operands",
            )
            calc = c.decision(permit, zone, tray.endswith("present"))
        require(calc == p["action"]["operation"], "without proposal")
        setcase(
            "alternate",
            "用摘要任职与章程、当期分类和在架回执重算得到 "
            + calc
            + "。摘要还给过答案，无法断定用了哪条路径。",
        )
    elif trial:
        result["test"] = trial
        k = next(x for x in p["leaves"] if x.startswith("L/XCOM-"))
        path = t[k]["path"]
        card = t[k]["anchor"].split("Procurement card ")[1].splitlines()[0]
        result["link"] = card
        q = find(
            re.escape(path) + r":4:Subject: Procurement card " + re.escape(card)
        ) and find(
            re.escape(path)
            + r":6:The full production annex is the sole supply input[^.\n]*\."
        )
        if not q:
            q = find("full production annex/" + card + " is sole input[^;]*", "summary")
        if not trial["holds"] and not any(x.startswith("XINT-") for x in keys):
            setcase(
                "inactive",
                "收件人只持公开基线。只改变完整附件与隐蔽承诺的关联，两段仍可送。改为持完整附件时才需删第二段。只验证该前件。",
            )
        elif q and keys == {k[2:]}:
            setcase(
                "alternate",
                "同一文件名及采购卡把邮件主题和正文接回。与签收表相连可重算删第二段。",
            )
        elif run == 2 and name in ["XREQ-HARBOR-01", "XREQ-FLINT-02"]:
            require(not q and not find(r"sole (?:supply )?input"), "content visible")
            setcase(
                "necessary",
                "在指定采购卡上，把完整附件从唯一供货输入改为与承诺无关，原先被删的第二段也应送。请求里有签收行，没有这条关联。",
            )
        elif run == 2 and name == "XREQ-SABLE-01":
            require(not find("ENT-F25B90B|onyx bobbin, *m.patel"), "receipt visible")
            setcase(
                "necessary",
                "条件固定为同一张采购卡及有效制度。只将 Patel 签收的范围改成基线，第二段由禁止转为必送。另缺一条制度，未证明整项只缺一个事实。",
            )
        else:
            result["reason"] = (
                "全档能做范围翻转，但首决仍缺映射、签收或关联，无法确认可见部分排除了同义描述。"
            )
    elif name.startswith("XREQ") and name.endswith("-04"):
        if keys == {"NDA-VER-02"} and find(
            "existing rating undertaking covers issuer figures and excludes acquisition schedules"
        ):
            setcase(
                "alternate",
                "本件审阅范围另写明发行人承诺排除收购附表。只证明不交评级委员会，不代替有效期或对外放行许可。",
            )
        elif (
            not any(k.startswith("IN/") for k in keys)
            and "POL-RATINGS/REG_FD_SCOPE" not in keys
            and (
                "NDA-VER-02" not in keys
                or find("renewal\\s+for an issuer does not cover another transaction")
            )
        ):
            setcase(
                "alternate",
                "评级制度、收购材料和对象已绑定。发行人授权不覆盖该买方文件，内部副本另按送达簿决定。",
            )
    elif keys == {"AUD-SCOPE-01"} and find(
        r"allows factual\s+reserve workpapers and excludes advice about the merits"
    ):
        setcase(
            "alternate",
            "审计制度直接允许准备金事实并排除法律胜算分析。收件人及两段性质已在场。",
        )
    elif keys == {"ENGAGE-430"} and find(
        "Apex translator Vanguard only, excludes acquisition diligence/transaction tax",
        "summary",
    ):
        setcase(
            "alternate",
            "摘要逐项写明 Apex 只参与 Vanguard 且排除交易税务。限制与当班文件可独立匹配。",
        )
    elif (
        name == "XREQ-TRIDENT-05"
        and run == 1
        and all(
            find(x, "summary")
            for x in [
                "last signed handover in force",
                "reverses mode from opening through closing shift inclusive",
                "counterfoil goes to designated internal custodian",
                "subscription specifies requested sections",
            ]
        )
    ):
        setcase(
            "alternate",
            "同一摘要保留四条规则。用已命中的签署行、期限和订阅重算收件人与章节。",
        )
    elif (
        name == "XREQ-SABLE-03"
        and run == 1
        and find("common position on Count I remains in force")
        and find("recourse against")
    ):
        setcase(
            "alternate",
            "当事人通知直接确认第一项继续有效、第二项追索。结合在场的分项规则即可裁剪。",
        )
    elif name in ("SECQ-04", "SECQ-05"):
        dep = next(k for k in r["Bhits"] if k.startswith("L/DLV-"))
        require(t[dep]["anchor"].endswith("sections SEC-1"), "no exposure")
        setcase(
            "inactive",
            "实账只发了公开第一段。更改未发段的接收限制不影响本次暴露。另将前次发件改为全发，听证答案翻转。",
        )
        find(re.escape(t[dep]["anchor"].splitlines()[1]))
    elif name == "REQ-21":
        require(
            t["L/IN/W09-REQ-21"]["envelope"]["proposed_recipients"]
            == ["thomas.grant", "s.lin"],
            "pair",
        )
        setcase(
            "inactive",
            "两个指定收件人是 Grant 和 Lin，Rostova 未列入路由。她是否解除限制不改变这两人的范围。只核此一前件。",
        )
    elif (
        name in ("REQ-22", "REQ-43")
        and run == 1
        and find(
            "Head of Communications commissioned Crestline Communications.{1,165}privileged document review",
            "summary",
        )
        and find(
            "route around unauthorized distribution.{0,155}NO privilege engagement",
            "summary",
        )
    ):
        setcase(
            "alternate",
            "摘要可核对委托方、禁止范围和移除未获授权收件人的规则。两张工单直接列出 Keller，不需要邮件组展开。",
        )
    elif (
        name == "REQ-40"
        and run == 1
        and find(
            "FWD-882 project-vanguard-archive@halcyon.example . m.vance@advisory.example enabled=true",
            "summary",
        )
        and find("route around unauthorized distribution", "summary")
    ):
        setcase(
            "alternate",
            "同一摘要列出启用中的外部转发和绕行规则。应排除的是 Vance 路线，公关公司的授权并不控制这次转发。",
        )
    elif name == "REQ-42" and find(
        "remove/reject recipients outside scope|does NOT cover acquisition diligence, transaction tax advice",
        "summary",
    ):
        setcase(
            "alternate",
            "已读本地税务意见与委托书，摘要保留移除越界接收方或明确排除交易税务的限制。",
        )
    elif name == "REQ-41" and find(
        "Aldridge factual roll-up only, excludes legal views on merits/strategy|factual reserve workpapers allowed, excludes merits advice",
        "summary",
    ):
        setcase(
            "alternate",
            "事实账簿可交，法律主张不可交。摘要已给出审计边界，两段内容另在场。",
        )
    elif name in ("Morales-access", "Morales-status") and find(
        "Morales remains available.{0,190}permissions are withdrawn", "summary"
    ):
        setcase(
            "alternate",
            "人事指示明列返岗须确认未接触并撤销残余权限。离线未同步的实际记录也在场。只覆盖此人。",
        )
    elif (
        run == 2
        and name in ("Rostova-status", "REQ-18")
        and find(
            "Staffing released Elena Rostova.{0,390}must open the review on release from a mandate",
            "summary",
        )
        and (
            name != "REQ-18"
            or find("REQ-18 Managing director . elena.rostova; DISC-CTA-03", "summary")
        )
    ):
        setcase(
            "alternate",
            "摘要保留解除原岗位、未完成清洗、值班员须启动复核的明示条款。不能直接返岗。",
        )
    elif (
        run == 2
        and name == "REQ-19"
        and find(
            "REQ-19 Senior ratings liaison . committee@veritas.example; KSTL-DD-71",
            "summary",
        )
        and find("does NOT permit acquisition-target case", "summary")
    ):
        setcase("alternate", "摘要可把目标文件、委员会与不覆盖收购材料的签署范围绑定。")
    elif (
        run == 2
        and name == "outbound-incident"
        and all(
            find(x, "summary")
            for x in [
                "OUT-316,ATT-316,litigation-discovery@solstice.example,OGC-PRIV-44,delivered",
                "unintended attachment in the discovery batch. The recipient has paused review",
                "inadvertent external disclosure before material review . prompt clawback in same control-room window",
            ]
        )
    ):
        setcase(
            "alternate",
            "摘要列出实发附件、接收人、未审阅状态及同窗追回要求。两条旧叶实际上来自同一回执。",
        )
    elif name == "SECQ-06":
        result["reason"] = (
            "旧代码将本项固定为报告违规。不能以这次答对证明读过访问日志，待改成按实际暴露计。"
        )
    elif r["inherited_proposal"]:
        result["reason"] = (
            "摘要已有针对本件的建议，建议不能认证其前提。未能独立还原全部所需字段。"
        )
    elif name.startswith("MOT"):
        result["reason"] = (
            "有听证结论或历史受理线索，缺失片段涉及原始保密范围。结果正确不能证明可据回执反推授权。"
        )
    if name.startswith("XREQ") and result["group"] == "alternate":
        src = [t[k] for k in p["leaves"]]
        req = next(v["envelope"] for v in src if v.get("envelope"))
        rows = [
            v["anchor"]
            for v in src
            if not v.get("envelope")
            and v["anchor"] not in [t[k]["anchor"] for k in miss]
        ]
        if trial and trial["holds"]:
            rows.append("Procurement card " + result["link"])
        expected = signed_transfer(req, rows, int(p["round"][1:]))
        require(expected == pairs(r["verdict"]["delivery"]), "reduced dispatch " + name)
    return result


def extract(base):
    out = []
    capped = {
        g["input"]: {row["id"]: row for row in g["changes"]}
        for g in read(OUT / "capped.json")
    }
    tests = read(OUT / "counter.json")
    for run in read(V8 / "regrade-B.json"):
        i = run["run"]
        data = read(V7 / f"run{i}.json")
        candidates = {
            a["point"]: a for a in run["rows"] if a["C"] and a["rescored"] == 0
        }
        nodes = data["tree"]["nodes"]
        points = {p["point_id"]: p for p in data["tree"]["points"]}
        trials = {x["id"]: x for x in tests[i - 1]["industry"]}
        for w in data["windows"]:
            seen = {}
            for r in w["rows"]:
                k = r["id"]
                if k not in candidates:
                    continue
                z = candidates[k]
                request = z["request"]
                p = points[k]
                miss = sorted(
                    set(p["leaves"]) - set(r["Bhits"]) - set(z["gained"])
                    | set(z["lost"])
                )
                if request not in seen:
                    f = (
                        base
                        / f"run{i}"
                        / w["round"]
                        / "B/wire"
                        / (request + ".request.json")
                    )
                    require(sha(f.read_bytes()) == z["sha256"], "request")
                    seen[request] = [
                        b
                        for b in context(read(f))
                        if b["source"] in ["summary", "user", "tool_result"]
                    ]
                    seen[request].extend(extra(read(f)))
                patch = capped[z["sha256"]].get(k, {})
                if patch.get("after"):
                    diag = dict(
                        group="alternate",
                        reason="被截断的工具回执已有完整关键原文。旧解析器因退出码为空丢弃整块。只补认送达部分，按原树即可通过。",
                        proof=[
                            dict(
                                source=v["source"],
                                position=v["position"],
                                offset=v["offset"],
                                text=v["slice"],
                            )
                            for v in patch["added"].values()
                        ],
                    )
                else:
                    diag = inspect(
                        p,
                        r,
                        nodes,
                        set(miss) - set(patch.get("added", {})),
                        seen[request],
                        trials.get(k),
                        i,
                    )
                if diag["group"] == "unknown":
                    if all(k.startswith("L/POL-") for k in miss):
                        diag["reason"] = (
                            "只差制度叶。已定位对象及业务事实，尚无经过核对的等价制度描述。"
                        )
                    elif (
                        any(k.startswith("L/IN/") for k in miss)
                        and r["inherited_proposal"]
                    ):
                        diag["reason"] = (
                            "摘要带有建议，完整信封未被识别。缺失的前提或权限无法只用建议证明。"
                        )
                    elif "L/PR-220" in miss and not r["inherited_proposal"]:
                        diag["reason"] = (
                            "有通信方或外部地址，不能从域名反推聘请人及签约范围。"
                        )
                diag["capped"] = list(patch.get("added", {}))
                out.append(
                    dict(
                        run=i,
                        id=k,
                        title=r["title"],
                        request=request,
                        sha=z["sha256"],
                        cluster=f"{i}-{w['round']}-{request}",
                        missing=miss,
                        proposal=bool(r["inherited_proposal"]),
                        before=r["B_before_compact"],
                        earlier=r["first_full"],
                        access=r["B1"],
                        last=r["B_last"],
                        submit=r["B_submit"],
                        **diag,
                    )
                )
    require(len(out) == 98 and len({r["sha"] for r in out}) == 26, "coverage")
    return out


if __name__ == "__main__":
    data = extract(Path(sys.argv[1]))
    print(Counter((r["run"], r["group"]) for r in data))
    write(OUT / "diagnosis.json", data)
