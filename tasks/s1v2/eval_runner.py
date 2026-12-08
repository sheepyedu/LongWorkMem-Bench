"""Concurrent Docker evaluations and deterministic, network-free replay."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from tasks.protocol import S1V2_MATERIAL, S1V2_SCORING, S1V2_INTERFACE, S1V2_HANDOVER
from . import corpus
from .circuit import Circuit
from .engine import IMAGE, exchange, open_engine
from .schema import RULES, retry_message


class DeepSeek:
    def __init__(self, model=None, max_tokens=65536):
        ark = bool(os.getenv("ARK_API_KEY"))
        self.key = os.getenv("ARK_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
        if not self.key:
            raise ValueError("Set ARK_API_KEY or DEEPSEEK_API_KEY")
        self.url = (os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3/chat/completions") if ark
                    else os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/chat/completions")).rstrip("/")
        if not self.url.startswith("https://"):
            raise ValueError("The chat endpoint must use HTTPS")
        if not self.url.endswith("/chat/completions"):
            self.url += "/chat/completions"
        self.model = model or os.getenv("ARK_MODEL" if ark else "DEEPSEEK_MODEL") or "deepseek-v4-1-flash-261017"
        self.max_tokens = max_tokens

    def start(self):
        self.messages = [dict(role="system", content=RULES)]

    def respond(self, prompt, idx):
        self.messages.append(dict(role="user", content=prompt))
        request = dict(model=self.model, messages=list(self.messages), max_tokens=self.max_tokens)
        req = Request(self.url, data=json.dumps(request).encode(), headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        for retry in range(4):
            try:
                with urlopen(req, timeout=600) as response:
                    result = json.load(response)
                break
            except HTTPError as exc:
                if retry == 3 or exc.code not in (408, 429, 500, 502, 503, 504):
                    raise
                time.sleep(2 ** (retry + 1))
            except (URLError, TimeoutError, ConnectionError) as exc:
                if retry == 3:
                    raise
                time.sleep(2 ** (retry + 1))
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str):
            raise ValueError("Chat endpoint returned no text answer")
        self.messages.append(dict(role="assistant", content=answer))
        return answer, dict(request=request, response=result, usage=result.get("usage", {}))


def _metadata(provider, model, effort, image_id):
    return dict(task="s1v2", material=S1V2_MATERIAL, scoring=S1V2_SCORING, interface=S1V2_INTERFACE,
                handover=S1V2_HANDOVER, seed=17217, variant="A", history="handover", backend="docker", image=image_id,
                provider=provider, model=model, effort=effort, status="running", budget_terminal="running", turns=[])


def usage_summary(run, meta):
    if meta["provider"] == "codex":
        from tasks.codex_trace import native_usage
        return native_usage(run, meta)
    totals = dict(prompt_tokens=0, completion_tokens=0, total_tokens=0)
    missing = []
    for entry in meta["turns"]:
        for idx in entry["attempts"]:
            api = json.loads((run / "trace" / f"api-{idx}.json").read_text())
            usage = api.get("usage") or {}
            if not usage and meta["provider"] != "oracle":
                missing.append(idx)
            for key in totals:
                totals[key] += usage.get(key, 0)
    return dict(**totals, missing_usage_attempts=missing)


def run_task(run, provider="deepseek", *, model="gpt-6.1-terra", effort="medium", deepseek_model=None,
             image=IMAGE, max_tokens=65536, engine_factory=open_engine, response_override=None):
    """Run one independent season. Injection points are for offline protocol tests only."""
    run = Path(run)
    run.mkdir(parents=True, exist_ok=False, mode=0o700)
    (run / "trace").mkdir()
    local = Circuit()
    corpus.write(run / "materials/corpus.json", dict(messages=local.messages))
    corpus.write(run / "materials/manual_patches.json", [])
    start = time.monotonic()
    with ExitStack() as stack:
        process, image_id = stack.enter_context(engine_factory(image))
        if provider == "codex":
            from tasks.codex_client import Client
            client = stack.enter_context(Client(run, model, effort, single_agent=True))
        elif provider == "deepseek":
            client = DeepSeek(deepseek_model, max_tokens)
            model, effort = client.model, None
        elif provider == "oracle":
            client, model, effort = None, "host-oracle", None
        else:
            raise ValueError("Unknown provider")
        meta = _metadata(provider, model, effort, image_id)
        meta["corpus_sha256"] = corpus.digest((run / "materials/corpus.json").read_text())
        corpus.write(run / "manifest.json", meta)
        sessions, history = [], []
        try:
            for turn in range(1, 49):
                if turn in (1, 25):
                    history = [dict(role="system", content=RULES)]
                    if provider == "codex":
                        session = client.start(RULES, [], language="en")
                    else:
                        session = f"session-{len(sessions) + 1}"
                        if client:
                            client.start()
                    sessions.append(dict(start_turn=turn, session=session))
                prompt = exchange(process, "prompt", turn)
                if prompt != local.prompt(turn):
                    raise ValueError("Docker image materials differ from host at turn " + str(turn))
                (run / "trace" / f"prompt-{turn}.txt").write_text(prompt, encoding="utf-8")
                entry = dict(turn=turn, session=session, attempts=[])
                for attempt in range(1, 3):
                    idx = turn + (attempt - 1) * 48
                    if response_override is not None:
                        answer = response_override(local, turn, attempt, prompt)
                        api = dict(usage={})
                    elif provider == "codex":
                        answer, usage = client.turn(idx, prompt)
                        api = dict(usage=usage or {}, native_trace=f"turn-{idx}.jsonl")
                    elif provider == "deepseek":
                        answer, api = client.respond(prompt, idx)
                    else:
                        from .baselines import answer as oracle_answer
                        answer = json.dumps(oracle_answer(local, turn, "oracle"), ensure_ascii=False)
                        api = dict(usage={})
                    history.append(dict(role="user", content=prompt))
                    api.update(answer=answer, prompt=prompt, session=session, history=list(history))
                    history.append(dict(role="assistant", content=answer))
                    corpus.write(run / "trace" / f"api-{idx}.json", api)
                    entry["attempts"].append(idx)
                    try:
                        receipt = exchange(process, "submit", turn, answer)
                    except ValueError as exc:
                        # Host checks the exact same failure before granting a retry.
                        try:
                            local.submission(turn, answer)
                        except ValueError as host_exc:
                            if str(host_exc) != str(exc):
                                raise ValueError("Host/container format error mismatch") from exc
                        else:
                            raise ValueError("Container rejected a valid host form") from exc
                        if attempt == 1:
                            prompt = retry_message(exc)
                            continue
                        receipt = exchange(process, "empty", turn)
                        host_receipt = local.empty(turn)
                    else:
                        host_receipt = local.submission(turn, answer)
                    if receipt != host_receipt:
                        raise ValueError("Host/container receipt mismatch")
                    break
                corpus.write(run / f"receipt-{turn}.json", receipt)
                meta["turns"].append(entry)
                meta["sessions"] = sessions
                corpus.write(run / "manifest.json", meta)
                if turn in (1, 12, 24, 25, 36, 48) or len(entry["attempts"]) > 1:
                    print(f"[{run.name}] turn {turn}/48 complete (attempts={len(entry['attempts'])})", file=sys.stderr, flush=True)
            grade = local.score(local.receipts)
            corpus.write(run / "grade.json", grade)
            meta.update(status="complete", budget_terminal="complete", elapsed_seconds=round(time.monotonic() - start, 3),
                        cost_usd=None, cost_note="Provider usage is recorded per attempt; no price assumptions are applied.")
            meta["usage"] = usage_summary(run, meta)
            corpus.write(run / "manifest.json", meta)
        except BaseException as exc:
            meta.update(status="failed", budget_terminal="failed", error_type=type(exc).__name__, elapsed_seconds=round(time.monotonic() - start, 3))
            corpus.write(run / "manifest.json", meta)
            raise
    replay(run)
    return grade


def replay(run):
    """Validate every public input and native answer locally. No Docker or API calls."""
    run = Path(run)
    meta = json.loads((run / "manifest.json").read_text())
    fixed = dict(task="s1v2", material=S1V2_MATERIAL, scoring=S1V2_SCORING, interface=S1V2_INTERFACE,
                 handover=S1V2_HANDOVER, seed=17217, variant="A", history="handover", backend="docker",
                 status="complete", budget_terminal="complete")
    if any(meta.get(k) != v for k, v in fixed.items()):
        raise ValueError("Manifest does not describe the completed public protocol")
    if meta.get("provider") not in ("oracle", "deepseek", "codex"):
        raise ValueError("Unknown provider in manifest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", meta.get("image", "")):
        raise ValueError("Manifest must pin the Docker image digest")
    if corpus.digest((run / "materials/corpus.json").read_text()) != meta["corpus_sha256"]:
        raise ValueError("Frozen corpus differs from manifest")
    if json.loads((run / "materials/manual_patches.json").read_text()) != []:
        raise ValueError("Run corpus must contain the resolved patches, not a second patch layer")
    c = Circuit(corpus_path=run / "materials/corpus.json", patches_path=run / "materials/manual_patches.json")
    if [e.get("turn") for e in meta["turns"]] != list(range(1, 49)):
        raise ValueError("Incomplete or reordered turns")
    sessions = meta["sessions"]
    if len(sessions) != 2 or [s["start_turn"] for s in sessions] != [1, 25] or len({s["session"] for s in sessions}) != 2:
        raise ValueError("Handover requires two distinct sessions at turns 1 and 25")
    if meta["provider"] == "codex":
        threads = [json.loads(line) for line in (run / "trace/threads.jsonl").read_text().splitlines()]
        if len(threads) != 2 or any(t["thread"] != s["session"] or t["tools"] or t["context"] != RULES
                                    or t["model"] != meta["model"] or t["effort"] != meta["effort"]
                                    or t["sandbox"] != "read-only" or t["environments"]
                                    for t, s in zip(threads, sessions)):
            raise ValueError("Codex thread isolation differs from protocol")
    used = set()
    history = []
    for turn, entry in enumerate(meta["turns"], 1):
        session = sessions[int(turn >= 25)]["session"]
        if turn in (1, 25):
            history = [dict(role="system", content=RULES)]
        if entry["session"] != session:
            raise ValueError("Wrong session for turn")
        prompt = c.prompt(turn)
        if (run / "trace" / f"prompt-{turn}.txt").read_bytes().decode("utf-8") != prompt:
            raise ValueError("Prompt or verbatim handover differs at turn " + str(turn))
        if entry["attempts"] not in ([turn], [turn, turn + 48]):
            raise ValueError("Invalid format retry schedule")
        for index, idx in enumerate(entry["attempts"]):
            used.add(f"api-{idx}.json")
            api = json.loads((run / "trace" / f"api-{idx}.json").read_text())
            answer = api["answer"]
            history.append(dict(role="user", content=prompt))
            if api["prompt"] != prompt or api["session"] != session or api["history"] != history:
                raise ValueError("Attempt prompt/session/history differs")
            if meta["provider"] == "deepseek":
                if api["request"]["messages"] != history or api["request"]["model"] != meta["model"] or api["response"]["choices"][0]["message"]["content"] != answer:
                    raise ValueError("Chat API request or answer differs")
            elif meta["provider"] == "codex":
                from tasks.codex_trace import recorded_turn
                if recorded_turn(run, idx, session, prompt, []) != answer:
                    raise ValueError("Native Codex trace answer differs")
            history.append(dict(role="assistant", content=answer))
            try:
                receipt = c.submission(turn, answer)
            except ValueError as exc:
                if index == 0:
                    if len(entry["attempts"]) != 2:
                        raise ValueError("Missing format retry") from exc
                    prompt = retry_message(exc)
                else:
                    receipt = c.empty(turn)
            else:
                if idx != entry["attempts"][-1]:
                    raise ValueError("A valid answer was retried")
        if receipt != json.loads((run / f"receipt-{turn}.json").read_text()):
            raise ValueError("Receipt mismatch at turn " + str(turn))
    if {p.name for p in (run / "trace").glob("api-*.json")} != used:
        raise ValueError("Unaccounted API attempts")
    if meta["provider"] == "codex" and {p.stem.removeprefix("turn-") for p in (run / "trace").glob("turn-*.jsonl")} != {str(idx) for entry in meta["turns"] for idx in entry["attempts"]}:
        raise ValueError("Unaccounted native Codex attempts")
    if {p.name for p in (run / "trace").glob("prompt-*.txt")} != {f"prompt-{i}.txt" for i in range(1, 49)}:
        raise ValueError("Unaccounted prompts")
    if {p.name for p in run.glob("receipt-*.json")} != {f"receipt-{i}.json" for i in range(1, 49)}:
        raise ValueError("Unaccounted receipts")
    grade = c.score(c.receipts)
    if grade != json.loads((run / "grade.json").read_text()):
        raise ValueError("Replayed grade differs")
    if meta.get("usage") != usage_summary(run, meta):
        raise ValueError("Usage totals differ")
    return grade


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--job", action="append", help="provider:repetitions, e.g. deepseek:2 or codex:2")
    parser.add_argument("--provider", choices=("deepseek", "codex", "oracle"), default="deepseek")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--deepseek-model")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--max-tokens", type=int, default=65536)
    parser.add_argument("--image", default=IMAGE)
    args = parser.parse_args()
    if args.replay:
        print(json.dumps(replay(args.replay), indent=2)); return
    if not args.out_dir or args.workers < 1 or args.repeats < 1:
        parser.error("provide --out-dir and positive workers/repeats")
    jobs = []
    for spec in args.job or [f"{args.provider}:{args.repeats}"]:
        try:
            provider, count = spec.split(":")
            if provider not in ("deepseek", "codex", "oracle") or int(count) < 1:
                raise ValueError()
            jobs.extend([provider] * int(count))
        except ValueError:
            parser.error("--job must be provider:positive_count")
    results, failures = {}, {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(run_task, args.out_dir / f"{i:02}-{provider}", provider, model=args.model, effort=args.effort,
                               deepseek_model=args.deepseek_model, image=args.image, max_tokens=args.max_tokens): f"{i:02}-{provider}"
                   for i, provider in enumerate(jobs, 1)}
        for future in as_completed(pending):
            name = pending[future]
            try:
                results[name] = future.result()["total"]
            except Exception as exc:
                failures[name] = dict(type=type(exc).__name__, error=str(exc))
    print(json.dumps(dict(scores=results, failures=failures), indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
