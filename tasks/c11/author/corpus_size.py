"""Report material available to read. Actual model consumption comes from native usage."""

import argparse, json, tarfile
from pathlib import Path
from statistics import median


def count(deck, output):
    import tiktoken

    encoding = tiktoken.get_encoding("o200k_base")
    rows = []
    for n in range(1, 6):
        with tarfile.open(deck / f"r{n}.tar.gz") as tar:
            docs = [
                tar.extractfile(f).read().decode()
                for f in tar
                if f.name.startswith(("archive/", "inbox/"))
            ]
        tokens = [len(v) for v in encoding.encode_ordinary_batch(docs, num_threads=2)]
        rows.append(
            dict(
                attendance=n,
                files=len(docs),
                tokens=sum(tokens),
                median_tokens=median(tokens),
                max_tokens=max(tokens),
            )
        )
    output.write_text(
        json.dumps(
            dict(
                tokenizer=encoding.name,
                logical_tokens=sum(r["tokens"] for r in rows),
                rounds=rows,
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("deck", type=Path)
    p.add_argument("output", type=Path)
    count(**vars(p.parse_args()))
