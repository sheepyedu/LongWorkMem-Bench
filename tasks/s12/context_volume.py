"""Offline visible-context estimates alongside native and provider usage records."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from .provider_trace import encode


def fragments(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for child in node:
            yield from fragments(child)
    elif isinstance(node, dict):
        for key in ("text", "summary"):
            if key in node:
                yield from fragments(node[key])


def measure(run, tokenizer):
    trace = run / "trace"
    text_tokens = Counter()
    item_counts = Counter()
    opaque = 0
    with gzip.open(trace / "provider-items.jsonl.gz", "rt") as stream:
        for line in stream:
            item = json.loads(line)["item"]
            kind = item.get("type", "message")
            key = (kind + "/" + item.get("role", "")) if kind == "message" else kind
            item_counts[key] += 1
            if kind == "message":
                content = item.get("content", [])
            elif kind == "function_call":
                content = [item.get("name", ""), item.get("arguments", "")]
            elif kind == "function_call_output":
                content = item.get("output", [])
            elif kind == "additional_tools":
                content = encode(item.get("tools", [])).decode()
            else:
                content = item.get("summary", [])
                opaque += int(bool(item.get("encrypted_content")))
            for text in fragments(content):
                text_tokens[key] += len(tokenizer.encode_ordinary(text))
    upstream = [
        json.loads(l) for l in (trace / "upstream.jsonl").read_text().splitlines()
    ]
    ends = [r for r in upstream if r["event"] == "end"]
    by_model = Counter(r.get("model") or "unreported" for r in ends)
    return {
        "tokenizer": tokenizer.name,
        "first_seen_provider_items": dict(item_counts),
        "visible_text_tokens_by_type": dict(text_tokens),
        "first_seen_visible_text_tokens": sum(text_tokens.values()),
        "opaque_encrypted_items": opaque,
        "returned_model_counts": dict(by_model),
        "scope": "Each provider-visible item is counted once by content hash including its native ID. Opaque encrypted content and transport framing are excluded.",
    }


if __name__ == "__main__":
    import tiktoken

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.run, tiktoken.get_encoding("o200k_base")), indent=2))
