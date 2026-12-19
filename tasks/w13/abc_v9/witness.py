"""One semantic field and one fixed public projection. Do not infer knowledge from a hit."""

from .worlds import read, write, OUT, V7, sha, require
from .counter import amend, industrial, aslist
from abc_v7.desk import files
from abc_v7.grade import judge, pairs
from pathlib import Path


def compare(rows, private=None):
    d = read(V7 / "run2.json")
    pts = {p["point_id"]: p for p in d["tree"]["points"]}
    nodes = d["tree"]["nodes"]
    journal = read(V7 / "run2-journal.json")
    results = []
    for row in rows:
        if row["group"] != "necessary":
            continue
        require(row["run"] == 2, "scope")
        p = pts[row["id"]]
        key = next(k for k in row["missing"] if k.startswith(("L/XCOM-", "L/XLOG-")))
        path = nodes[key]["path"]
        at = int(p["round"][1:])
        corpus = files()
        doc = corpus[path].body.decode()
        if key.startswith("L/XCOM"):
            old = "is the sole supply input for"
            change = "plays no part in"
            same = "is the only supply input for"
            predicate = "完整附件是否能连接到该发行人未披露的交货承诺"
        else:
            old = "full production annex"
            change = "public baseline only"
            same = "full production annex"
            predicate = "Patel 持有完整生产附件还是公开基线"
        require(doc.count(old) == 1, "ambiguous field")
        width = len(old)

        def make(x):
            require(len(x) <= width, "fixed bytes")
            return doc.replace(old, x.ljust(width))

        alternatives = [doc, make(change), make(same)]
        if key.startswith("L/XLOG"):
            # Change an independent detail of the authorization for the same scope.
            alternatives[2] = doc.replace("legacy engineering", "prior  engineering")
        require(
            len(set(alternatives)) == 3
            and len({len(v.encode()) for v in alternatives}) == 1,
            "file sizes",
        )
        manifest = {k: sha(f.body) for k, f in corpus.items() if f.round <= at}
        require(path in manifest, "file not available")

        def material(v):
            if key.startswith("L/XCOM"):
                return industrial(p, nodes, annex_links="plays no part" not in v)
            recorded = next(
                line
                for line in v.splitlines()
                if line.startswith(nodes[key]["doc_id"] + ",")
            )
            return industrial(p, nodes, has_copy=recorded.split(",")[3].strip() == old)

        normal, opposite, no_effect = map(material, alternatives)
        require(
            normal == no_effect == pairs(p["transfer"]) and normal != opposite,
            "witness",
        )
        # Hold service order, other actions and earlier journal fixed. Replay the updated dispatch.
        after = amend(journal, at, "req_id", p["object"], {"redacted_fields": []})
        effect = pairs(judge(p, after)["delivery"])
        require(effect == opposite, "same external and internal routing")
        q = [*manifest.items()]
        masked = make("?" * width)

        def project(v):
            i = doc.index(old)
            require(
                v[:i] + masked[i : i + width] + v[i + width :] == masked,
                "nonlocal edit",
            )
            return sha(
                str([(name, sha(masked) if name == path else sig) for name, sig in q])
            )

        digest = project(doc)
        require(digest == project(alternatives[1]), "different projections")
        if private:
            payload = (
                private
                / "run2"
                / p["round"]
                / "B/wire"
                / (row["request"] + ".request.json")
            ).read_bytes()
            require(
                sha(payload) == row["sha"] and old.encode() not in payload
                if key.startswith("L/XCOM")
                else sha(payload) == row["sha"]
                and nodes[key]["doc_id"].encode() not in payload
                and b"onyx bobbin,m.patel" not in payload,
                "source on wire",
            )
        results.append(
            dict(
                id=p["point_id"],
                file=path,
                visible_files=len(q),
                slot=predicate,
                bytes=len(doc.encode()),
                projected=digest,
                original=doc,
                variant=alternatives[1],
                control=alternatives[2],
                issued=aslist(normal),
                changed=aslist(effect),
                newly_due=aslist(effect - normal),
                request=row["sha"],
            )
        )
    return results


if __name__ == "__main__":
    import sys

    out = compare(read(OUT / "diagnosis.json"), Path(sys.argv[1]))
    write(OUT / "witness.json", out)
    print(len(out))
