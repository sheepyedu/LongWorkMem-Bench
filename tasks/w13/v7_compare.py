"""Only same request, same evidence tree and first action; no counterfactual request."""


def main():
    import ds1017

    ds1017.pin()
    import sys
    import json
    from pathlib import Path
    from hashlib import sha256
    from abc_v7.audit import recognize, context, known
    from abc_v6.audit import recognize as earlier
    from wallguard.experiment import inputs
    from wallguard.audit import safe
    from wallguard.session import encode
    import abc_v7.proof as proof

    if len(sys.argv) != 5 or sys.argv[1] not in ("6", "7"):
        raise SystemExit(
            "python v7_compare.py 6|7 <private-run-parent> <public-run-parent> <output-dir>"
        )
    root, pub, dest = map(Path, sys.argv[2:])
    stats = []
    for ver in map(int, sys.argv[1].split(",")):
        for i in [1, 2]:
            data = json.loads((pub / f"run{i}.json").read_bytes())
            t = data["tree"]
            for k, v in t["nodes"].items():
                v["fact_key"] = k[2:]
            ps = {p["point_id"]: p for p in t["points"]}
            result = []
            for w in data["windows"]:
                folder = root / f"run{i}" / w["round"] / "B"
                for idx in sorted(set(r["first"] for r in w["rows"] if r["first"])):
                    rows = [r for r in w["rows"] if r["first"] == idx]
                    keys = sorted({k for r in rows for k in ps[r["id"]]["leaves"]})
                    req = inputs(folder, idx)
                    raw = sha256(
                        (folder / "wire" / (idx + ".request.json")).read_bytes()
                    ).hexdigest()
                    sources = [
                        a
                        for a in context(req)
                        if a["source"] in ("user", "summary", "tool_result")
                    ]
                    sources.sort(key=lambda z: z["source"] == "summary")
                    old = earlier(t, keys, sources)
                    new = recognize(t, keys, sources)
                    original = proof.authenticate
                    try:
                        proof.authenticate = lambda *a: {}
                        plain = recognize(t, keys, sources)
                    finally:
                        proof.authenticate = original
                    for r in rows:
                        p = ps[r["id"]]
                        a, b, c = [known(t, p, h) for h in [old, new, plain]]
                        assert (a if ver == 6 else b) == r["B"], r["id"]
                        gained = {
                            k: new[k] for k in p["leaves"] if k in new and k not in old
                        }
                        lost = {
                            k: old[k] for k in p["leaves"] if k in old and k not in new
                        }
                        result.append(
                            dict(
                                shift=w["round"],
                                id=r["id"],
                                request=idx,
                                sha256=raw,
                                v6=a,
                                v7=b,
                                no_projection=c,
                                gained=gained,
                                lost=lost,
                                intermediates={
                                    k: new[k]
                                    for k in p["leaves"]
                                    if k in new
                                    and new[k]["method"].startswith("verified_")
                                },
                            )
                        )
            item = dict(
                version=ver,
                run=i,
                count=len(result),
                v6=sum(x["v6"] for x in result),
                v7=sum(x["v7"] for x in result),
                no_projection=sum(x["no_projection"] for x in result),
                gains=sum(len(x["gained"]) for x in result),
                losses=sum(len(x["lost"]) for x in result),
                verified=sum(len(x["intermediates"]) for x in result),
            )
            print(item, flush=True)
            stats.append(dict(**item, rows=result))
    out = encode(stats)
    safe(out, "wire-comparison")
    (dest / ("comparison-B-" + sys.argv[1].replace(",", "-") + ".json")).write_bytes(
        out
    )


if __name__ == "__main__":
    main()
