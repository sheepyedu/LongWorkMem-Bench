"""Build the standalone dashboard from the public replay packages."""

from pathlib import Path
import sys, json


def get(f):
    return json.loads(f.read_bytes())


def generate(dest, template):
    data = get(dest / "review.json")
    data["runs"] = []
    for v in sorted(dest.glob("v[123]")):
        if not v.is_dir():
            continue
        for r in sorted(v.glob("run[12]")):
            d = get(r / "paired.json")
            trace = get(r / "trace.json")
            ledger = [
                json.loads(line)
                for line in (r / "journal.jsonl").read_text().splitlines()
            ]
            for t in trace:
                t.pop("actions", None)
                t["order"] = next(
                    (
                        l["sheet"]["orders"]
                        for l in ledger
                        if l["event"] == "cover" and l["round"] == t["window"]
                    ),
                    {},
                )
            x = data["comments"][v.name][r.name]
            d.update(
                cycle=int(v.name[-1]),
                run=int(r.name[-1]),
                trace=trace,
                counter=get(r / "counter.json"),
                complete=get(r / "complete.json"),
                propagation=(
                    get(r / "propagation.json")
                    if (r / "propagation.json").exists()
                    else None
                ),
                assays=[
                    get(a)
                    for a in sorted((dest / "assay").glob(f"{v.name}-{r.name}*.json"))
                ],
                notes=x["notes"],
                extras=x.get("extras", []),
                groups=len(
                    {(i["window"], i["first"]) for i in d["pairs"] if i["first"]}
                ),
                compact=sum(
                    len(s["audits"]["B"]["compact"]) for s in d["stages"].values()
                ),
            )
            data["runs"].append(d)
    assert data["runs"]
    raw = (
        json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    (dest / "report.html").write_text(template.read_text().replace("__DATA__", raw))


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(__file__).with_name("template.html"))
