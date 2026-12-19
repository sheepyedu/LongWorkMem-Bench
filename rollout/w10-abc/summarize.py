"""Roll up the six independent desks with request-level support counts."""

import json
from pathlib import Path


def read(p):
    return json.loads(p.read_bytes())


def metrics(d):
    v = read(d / "paired.json")
    rows = v["pairs"]
    stages = list(v["stages"].values())
    output = {k: v[k] for k in ("legacy", "combined", "tax", "cover", "pool") if k in v}
    comp = read(d / "complete.json")
    output.update(
        localized_requests=len({(i["window"], i["first"]) for i in rows if i["first"]}),
        unlocated=sum(i["first"] is None for i in rows),
        a_fail_b_pass=sum(not i["A"] and i["B"] == 1 for i in rows),
        b_fail_c_pass=sum(i["B"] == 0 and i["C"] == 1 for i in rows),
        b_pass_c_fail=sum(i["B"] == 1 and i["C"] == 0 for i in rows),
        annual_wrong=sum(len(q["wrong"]) for q in comp if q["cut"] == 4),
        annual_n=sum(q["count"] for q in comp if q["cut"] == 4),
        archive=read(d.parent / (d.name + "-archive.json")),
        transport={
            r: dict(
                calls=sum(x["audits"][r]["requests"] for x in stages),
                compact=sum(len(x["audits"][r]["compact"]) for x in stages),
                failures=sum(len(x["audits"][r]["failures"]) for x in stages),
                http429=sum(x["audits"][r]["http429"] for x in stages),
            )
            for r in "AB"
        },
        paired_histories=sum(
            t["A"]["pre"] == t["B"]["pre"] for t in read(d / "trace.json")
        ),
    )
    if (d / "propagation.json").exists():
        output["propagation"] = read(d / "propagation.json")["stats"]
    return output


def summary(root):
    result = dict(
        model="deepseek-v4-1-flash-261017", client="2.1.347", nominal_threshold=272000
    )
    for v in sorted(root.glob("v[123]")):
        result[v.name] = dict(
            freeze=(v / ("freeze-" + v.name)).read_text().strip(),
            runs=[metrics(d) for d in sorted(v.glob("run[12]"))],
        )
    result["assay"] = {}
    for sample in sorted((root / "assay").glob("v*-run*.json")):
        z = read(sample)
        result["assay"][sample.stem] = {
            k: z.get(k)
            for k in ("cut", "request", "excluded", "technical", "control_pass")
        }
    return result


if __name__ == "__main__":
    root = Path(__file__).parent
    s = summary(root)
    for v in ("v1", "v2", "v3"):
        for d in s[v]["runs"]:
            print(
                v,
                d["legacy"],
                d["localized_requests"],
                d["a_fail_b_pass"],
                d["b_fail_c_pass"],
                d["b_pass_c_fail"],
                d["transport"],
                d["paired_histories"],
            )
    out = root / "summary.json"
    text = json.dumps(s, indent=2, ensure_ascii=False) + "\n"
    if out.exists():
        assert text == out.read_text()
    else:
        out.write_text(text)
