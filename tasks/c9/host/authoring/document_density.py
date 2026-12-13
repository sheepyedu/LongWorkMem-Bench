"""Describe the original packet and a reversible-in-principle short-identifier reading view."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import re

DIGEST=re.compile(r"(?<![a-zA-Z0-9])[0-9a-fA-F]{32,128}(?![a-zA-Z0-9])")
RULER=re.compile(r"^[|:\s-]+$")


def summarize(material):
    import tiktoken
    codec=tiktoken.get_encoding("o200k_base")
    names={}
    table_rows=Counter()
    file_summaries=[]
    def compact(match):
        # Stable within the entire corpus, including repeats in a different shift.
        value=match.group(0)
        if value not in names:names[value]=f"ref{len(names)+1}"
        return names[value]
    for folder in (material/"opening",*(material/"inbox"/f"r{i}" for i in range(1,6))):
        group={"pack":folder.name,"files":0,"original_tokens":0,"short_identifier_tokens":0,"identifier_occurrences":0}
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            raw=path.read_text()
            short,found=DIGEST.subn(compact,raw)
            group["files"]+=1
            group["original_tokens"]+=len(codec.encode_ordinary(raw))
            group["short_identifier_tokens"]+=len(codec.encode_ordinary(short))
            group["identifier_occurrences"]+=found
            lines=raw.splitlines()
            for idx,line in enumerate(lines):
                if not line.startswith("|") or RULER.fullmatch(line):
                    continue
                if idx+1<len(lines) and RULER.fullmatch(lines[idx+1]) and "|" in lines[idx+1]:
                    continue
                table_rows[line]+=1
        file_summaries.append(group)
    original=sum(g["original_tokens"] for g in file_summaries)
    compacted=sum(g["short_identifier_tokens"] for g in file_summaries)
    return {"encoding":codec.name,"encoding_version":tiktoken.__version__,"packs":file_summaries,
            "original_tokens":original,"tokens_with_consistent_short_ids":compacted,
            "change_if_long_hex_shortened":original-compacted,"unique_long_hex_identifiers":len(names),
            "markdown_table_data_rows":sum(table_rows.values()),"unique_exact_data_rows":len(table_rows),
            "noninitial_occurrences_of_exact_data_rows":sum(table_rows.values())-len(table_rows)}


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("material",type=Path)
    print(json.dumps(summarize(ap.parse_args().material),indent=2))
