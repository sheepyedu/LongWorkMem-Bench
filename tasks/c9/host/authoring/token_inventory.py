"""Count published text independently of model input, cache usage, and sampling budgets."""
from argparse import ArgumentParser
from pathlib import Path
import json


def count(material):
    import tiktoken
    encoding=tiktoken.get_encoding("o200k_base")
    packs=[material/"opening",*(material/"inbox"/f"r{n}" for n in range(1,6))]
    rows=[]
    for p in packs:
        files=sorted(f for f in p.rglob("*") if f.is_file())
        sizes=[len(encoding.encode_ordinary(f.read_text(encoding="utf-8"))) for f in files]
        rows.append({"pack":p.name,"files":len(files),"tokens":sum(sizes),"bytes":sum(f.stat().st_size for f in files)})
    return {"encoding":encoding.name,"tokenizer_version":tiktoken.__version__,"packs":rows,
            "document_tokens":sum(row["tokens"] for row in rows)}


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("material",type=Path)
    print(json.dumps(count(p.parse_args().material),indent=2))
