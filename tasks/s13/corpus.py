"""Construct traceable *private* candidate records. Admission requires later masking and coverage checks."""

import argparse, hashlib, json, re
from collections import Counter
from datetime import datetime, time, timedelta
from pathlib import Path
import duckdb
from .sources import TICKERS, PEERS, ET


def records(root):
    from .macro_corpus import records as macro_records
    from .statement_facts import records as statement_records

    yield from macro_records(root)
    yield from statement_records(root)
    tickers = TICKERS[:16]
    related = tickers + [s for group in PEERS.values() for s in group]
    db = duckdb.connect()
    db.execute("SET TimeZone='UTC'")
    four = [str(f) for f in root.glob("regulatory/hf-z4/**/response")]
    rows = db.execute(
        """SELECT * FROM read_parquet(?) WHERE ticker in (select unnest(?))
      AND NOT knowledge_estimated AND knowledge_date is not null
      ORDER BY knowledge_date, transaction_id""",
        [four, related],
    )
    fields = [i[0] for i in rows.description]
    ciks = {}
    for v in rows.fetchall():
        r = dict(zip(fields, v))
        s = r["ticker"]
        ciks[r["issuer_cik"]] = s
        if s not in tickers:
            continue
        keys = [
            "insider_name",
            "is_director",
            "is_officer",
            "officer_title",
            "security_title",
            "transaction_code",
            "shares",
            "price",
            "shares_owned_after",
            "transaction_date",
            "plan_adoption_date",
            "footnote_text",
        ]
        body = "\n".join(
            k.replace("_", " ") + ": " + str(r[k]) for k in keys if r.get(k) is not None
        )
        yield (
            "sec_form4",
            s,
            int(r["knowledge_date"].timestamp()),
            r["transaction_id"],
            f"{s} ownership filing",
            body,
            r["ownership_xml_url"],
        )
    eight = [str(f) for f in root.glob("regulatory/hf-8k/data/items/**/response")]
    rows = db.execute(
        """SELECT cik,knowledge_date, filing_date, knowledge_estimated, accession_no, item_code, item_title, item_text,primary_document_url
       FROM read_parquet(?) WHERE cik in (select unnest(?)) AND knowledge_date is not null AND filing_date is not null
       AND length(trim(item_text))>=200 ORDER BY knowledge_date,accession_no,item_code""",
        [eight, list(ciks)],
    )
    known = {}
    for cik, stamp, filed, estimated, acc, code, title, body, url in rows.fetchall():
        if estimated:
            stamp = max(stamp, datetime.combine(filed + timedelta(days=1), time(), ET))
        ts = int(stamp.timestamp())
        known[acc] = ts
        yield ("sec_8k", ciks[cik], ts, acc + "#" + code, title, body, url)
    exhibits = [str(f) for f in root.glob("regulatory/hf-8k/data/exhibits/**/response")]
    if exhibits:
        query = db.execute(
            """SELECT accession_no,cik,knowledge_date,exhibit_id,description,text,url FROM read_parquet(?)
            WHERE cik IN (SELECT unnest(?)) AND text_status='read' AND length(trim(text))>=400
            ORDER BY knowledge_date,exhibit_id""",
            [exhibits, list(ciks)],
        )
        for acc, cik, stamp, ident, title, body, url in query.fetchall():
            if acc in known and url and stamp:
                released = max(known[acc], int(stamp.timestamp()))
                press = bool(
                    re.search(
                        r"press release|news release|for immediate release|business wire|globenewswire|prnewswire",
                        ((title or "") + " " + body[:1800]),
                        re.I,
                    )
                )
                wire = (
                    press
                    and datetime.fromtimestamp(released, ET).date().isoformat()
                    >= "2026-09-01"
                )
                yield (
                    "news_wire" if wire else "sec_8k",
                    ciks[cik],
                    max(known[acc], int(stamp.timestamp())),
                    ident,
                    (ciks[cik] + " issuer press release")
                    if wire
                    else (title or "Filed exhibit"),
                    body,
                    url,
                )
    for s in tickers:
        for f in sorted((root / "filings" / s).glob("*/sections.json")):
            x = json.loads(f.read_text())
            if x["asof"] is None:
                continue
            for i, body in enumerate(x["sections"]):
                yield (
                    "sec_10k_10q_sections",
                    s,
                    x["asof"],
                    f"{x['accession']}#{i}",
                    f"{s} {x['form']} report · section {i + 1}",
                    body,
                    "https://companiesmarketcap.com" + x["source"],
                )
        for f in sorted((root / "transcripts" / s).glob("*/parsed.json")):
            x = json.loads(f.read_text())
            src = json.loads((f.parent / "source.json").read_text())
            from .call_sections import segments

            for idx, body in segments(x["turns"]):
                yield (
                    "earnings_transcripts",
                    s,
                    x["available_utc"],
                    f"{s}/{f.parent.name}#{idx}",
                    f"{s} earnings call · management statements and Q&A",
                    body,
                    src["url"],
                )


def stage(root):
    dest = root / "candidate-disclosures.jsonl"
    market = json.loads((root / "market-stage.json").read_text())
    first = market["warmup_period"][0]
    end = market["simulated_period"][1]
    extra_calls = set()
    for sym in TICKERS[:16]:
        dated = []
        for file in (root / "transcripts" / sym).glob("*/parsed.json"):
            stamp = json.loads(file.read_text())["published_day"]
            if stamp <= "2025-11-26":
                dated.append((stamp, f"{sym}/{file.parent.name}"))
        extra_calls.update(key for _, key in sorted(dated, reverse=True)[:2])
    seen = set()
    counts = Counter()
    with dest.with_suffix(".building").open("w") as sink:
        for kind, s, ts, source_id, title, body, url in records(root):
            day = datetime.fromtimestamp(ts, ET).date().isoformat()
            fingerprint = hashlib.sha256((s + "\0" + body.strip()).encode()).hexdigest()
            opening = kind == "sec_10k_10q_sections" or (
                kind == "earnings_transcripts"
                and source_id.split("#")[0] in extra_calls
            )
            if day > end or (day < first and not opening) or fingerprint in seen:
                continue
            seen.add(fingerprint)
            counts[kind] += 1
            entry = dict(
                category=kind,
                symbol=s,
                published_utc=ts,
                source_id=source_id,
                title=title,
                body=body,
                url=url,
            )
            print(json.dumps(entry, ensure_ascii=False), file=sink)
    dest.with_suffix(".building").replace(dest)
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(json.dumps(stage(p.parse_args().root), indent=2))
